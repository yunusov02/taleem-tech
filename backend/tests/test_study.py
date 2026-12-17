"""Grades, homework, exams, materials, progress and certificates."""

from datetime import timedelta
from decimal import Decimal

import pytest
from sqlmodel import select

from apps.study import scores
from apps.study.models import ExamResult
from apps.types import ExamKind, RoleCode
from tests.conftest import TODAY
from tests.test_documents import words_of
from tests.test_money import Office
from tests.test_telegram import (  # noqa: F401
    bot,
    contact,
    family,
    message,
    open_app,
    tell,
)

MONDAY = TODAY - timedelta(days=2)
IELTS = {"listening": 6.5, "reading": 6.5, "writing": 5, "speaking": 7}


class School(Office):
    async def study(self, lesson: str) -> dict:
        return await self.call("GET", f"/lessons/{lesson}/study")

    async def give(self, lesson: str, text="5-mashq", **kwargs) -> dict:
        path = f"/lessons/{lesson}/homework"
        return await self.call("PUT", path, {"text": text}, **kwargs)

    async def check(self, lesson: str, status, student=None, **kwargs) -> dict:
        marks = [{"student_id": student or self.student, "status": status}]
        path = f"/lessons/{lesson}/homework-check"
        return await self.call("PUT", path, {"marks": marks}, **kwargs)

    async def exam(self, **values) -> dict:
        body = {
            "group_id": self.group,
            "name": "Sinov",
            "kind": "ielts",
            "held_on": str(TODAY),
            **values,
        }
        return await self.call("POST", "/exams", body)

    async def result(self, exam: str, parts, student=None, **kwargs) -> dict:
        rows = [{"student_id": student or self.student, "parts": parts}]
        path = f"/exams/{exam}/results"
        return await self.call("PUT", path, {"results": rows}, **kwargs)

    async def grade(self, lesson: str, grade, status="present", **kwargs) -> dict:
        mark = {"student_id": self.student, "status": status, "grade": grade}
        path = f"/lessons/{lesson}/attendance"
        return await self.call("PUT", path, {"marks": [mark]}, **kwargs)

    async def progress(self, query="") -> dict:
        return await self.call("GET", f"/students/{self.student}/progress{query}")


@pytest.fixture
async def office(ceo, own) -> School:
    return School(ceo, own)


@pytest.fixture
async def teacher(own, log_in) -> School:
    return School(await log_in(own, RoleCode.TEACHER), own)


# --- how exams are counted ------------------------------------------------


@pytest.mark.parametrize(
    ("bands", "overall"),
    [
        ((6.5, 6.5, 5, 7), "6.5"),  # 6.25: a quarter goes up
        ((4, 3.5, 4, 4), "4"),  # 3.875
        ((6.5, 6.5, 5.5, 6), "6"),  # 6.125
        ((6.5, 6.5, 7, 7), "7"),  # 6.75
        ((9, 9, 9, 9), "9"),
        ((0, 0, 0, 0), "0"),
    ],
)
def test_ielts_is_rounded_to_half_a_band(bands, overall):
    parts = {n: Decimal(str(b)) for n, b in zip(scores.SKILLS, bands, strict=True)}
    assert scores.fits(ExamKind.IELTS, None, parts)
    assert scores.count(ExamKind.IELTS, None, parts) == (Decimal(overall), None)


@pytest.mark.parametrize(
    ("parts", "average", "level"),
    [
        ((60, 55, 50, 52), "54.25", "B2"),
        ((65, 65, 65, 65), "65", "C1"),
        ((51, 51, 51, 50), "50.75", "B1"),
        ((38, 38, 38, 38), "38", "B1"),
        ((38, 38, 38, 37), "37.75", None),
    ],
)
def test_cefr_has_levels(parts, average, level):
    parts = dict(zip(scores.SKILLS, map(Decimal, parts), strict=True))
    assert scores.count(ExamKind.CEFR, None, parts) == (Decimal(average), level)


def test_dtm_counts_right_answers():
    names = ("language", "maths", "history", "first", "second")
    everything = dict(zip(names, map(Decimal, (10, 10, 10, 30, 30)), strict=True))
    assert scores.count(ExamKind.DTM, None, everything)[0] == 189
    some = {**everything, "history": Decimal(0), "second": Decimal(1)}
    assert scores.count(ExamKind.DTM, None, some)[0] == Decimal("117.1")
    assert not scores.fits(ExamKind.DTM, None, {**some, "maths": Decimal("2.5")})
    assert not scores.fits(ExamKind.DTM, None, {**some, "maths": Decimal(11)})


# --- grades and the topic -------------------------------------------------


async def test_grade_is_seen_everywhere(office):
    lesson = await office.lesson(MONDAY)
    detail = await office.grade(lesson, 5)
    assert detail["roster"][0]["grade"] == 5
    journal = await office.call("GET", f"/groups/{office.group}/journal")
    marks = [mark for row in journal["lessons"] for mark in row["attendance"]]
    assert [mark["grade"] for mark in marks] == [5]
    path = f"/students/{office.student}/attendance"
    assert (await office.call("GET", path))["items"][0]["grade"] == 5
    detail = await office.grade(lesson, None)  # taken back
    assert detail["roster"][0]["grade"] is None


@pytest.mark.parametrize(
    ("grade", "status"), [(0, "present"), (6, "present"), (4, "absent")]
)
async def test_impossible_grades(office, grade, status):
    lesson = await office.lesson(MONDAY)
    await office.grade(lesson, grade, status, expected=422)


async def test_teacher_says_what_the_lesson_was_about(office, teacher, own):
    topics = await office.call(
        "PUT",
        f"/courses/{own.ids['course_id']}/topics",
        {"topics": [{"name": "Alphabet"}, {"name": "Numbers"}, {"name": "Colours"}]},
    )
    first, second, third = (topic["id"] for topic in topics)
    before, now = await office.lesson(MONDAY), await office.lesson(TODAY)
    assert (await teacher.study(before))["next_topic_id"] == first

    path = f"/lessons/{before}/topic"
    detail = await teacher.call("PUT", path, {"topic_id": second})
    assert detail["topic"]["name"] == "Numbers"
    study = await teacher.study(now)
    assert study["next_topic_id"] == third and len(study["topics"]) == 3
    await teacher.call("PATCH", f"/lessons/{now}", {"topic_id": second}, 403)

    course = await office.call("POST", "/courses", {"name": "Maths"})
    path = f"/courses/{course['id']}/topics"
    other = await office.call("PUT", path, {"topics": [{"name": "Sums"}]})
    body = {"topic_id": other[0]["id"]}
    answer = await teacher.call("PUT", f"/lessons/{now}/topic", body, 400)
    assert answer["code"] == "topic_of_another_course"


# --- homework -------------------------------------------------------------


async def test_homework_is_checked_at_the_next_lesson(office, teacher):
    given, now = await office.lesson(MONDAY), await office.lesson(TODAY)
    study = await teacher.give(given)
    assert study["homework"]["text"] == "5-mashq"
    await teacher.give(given, "6-mashq")  # corrected

    check = (await teacher.study(now))["check"]
    assert check["text"] == "6-mashq"
    assert [row["status"] for row in check["rows"]] == [None]
    study = await teacher.check(now, "partly")
    assert study["check"]["rows"][0]["status"] == "partly"
    study = await teacher.check(now, "done")
    assert study["check"]["rows"][0]["status"] == "done"
    study = await teacher.check(now, None)
    assert study["check"]["rows"][0]["status"] is None


async def test_homework_can_be_taken_back(office):
    given, now = await office.lesson(MONDAY), await office.lesson(TODAY)
    await office.give(given)
    study = await office.call("DELETE", f"/lessons/{given}/homework")
    assert study["homework"] is None
    # What was given before that is checked instead (tests/factories.py).
    assert (await office.study(now))["check"]["text"] == "12-mashq"
    await office.give(given, "7-mashq")
    assert (await office.study(now))["check"]["text"] == "7-mashq"


async def test_homework_of_a_cancelled_lesson_is_not_checked(office):
    given, now = await office.lesson(MONDAY), await office.lesson(TODAY)
    await office.give(given)
    await office.call("POST", f"/lessons/{given}/cancel", {"reason": "Kasal"})
    assert (await office.study(now))["check"]["text"] == "12-mashq"
    await office.give(given, expected=409)


async def test_nothing_to_check_at_the_first_lesson(office, own):
    first = own.ids["lesson_id"]
    assert (await office.study(first))["check"] is None
    answer = await office.check(first, "done", expected=409)
    assert answer["code"] == "no_homework"
    now = await office.lesson(TODAY)
    await office.check(now, "done", own.free_student, expected=400)


async def test_links_are_links(office):
    lesson = await office.lesson(TODAY)
    path = f"/lessons/{lesson}/homework"
    for link in ("javascript:alert(1)", "kitob.pdf", "https://a b"):
        await office.call("PUT", path, {"text": "Kitob", "link": link}, 422)
    body = {"text": "Kitob", "link": "https://youtu.be/1"}
    assert (await office.call("PUT", path, body))["homework"]["link"] == body["link"]


# --- exams ----------------------------------------------------------------


async def test_exam_counts_itself(office, teacher, own):
    exam = await teacher.exam()
    assert [row["student"]["id"] for row in exam["rows"]] == [office.student]
    assert [part["name"] for part in exam["parts"]] == list(scores.SKILLS)
    assert exam["rows"][0]["score"] is None and exam["average"] is None

    exam = await teacher.result(exam["id"], IELTS)
    row = exam["rows"][0]
    assert (row["score"], row["level"]) == ("6.5", None)
    assert row["parts"] == {
        "listening": "6.5",
        "reading": "6.5",
        "writing": "5",
        "speaking": "7",
    }
    listed = await office.call("GET", f"/exams?group_id={office.group}")
    newest = listed["items"][0]
    assert (newest["results_count"], newest["average"]) == (1, "6.5")
    assert newest["highest"] == "9" and listed["total"] == 2

    exam = await teacher.result(exam["id"], None)  # did not take part after all
    assert exam["rows"][0]["score"] is None and exam["results_count"] == 0


async def test_scores_must_fit_the_exam(office):
    ielts = (await office.exam())["id"]
    for parts in (
        {**IELTS, "reading": 9.5},
        {**IELTS, "reading": 6.3},
        {"listening": 6},
        {**IELTS, "grammar": 6},
    ):
        answer = await office.result(ielts, parts, expected=400)
        assert answer["code"] == "wrong_score"
    own_exam = await office.exam(kind="points", max_score=40)
    await office.result(own_exam["id"], {"score": 41}, expected=400)
    exam = await office.result(own_exam["id"], {"score": 38.5})
    assert exam["rows"][0]["score"] == "38.5"


async def test_exam_needs_the_right_scale(office):
    body = {"group_id": office.group, "name": "Sinov", "held_on": str(TODAY)}
    await office.call("POST", "/exams", {**body, "kind": "points"}, 422)
    await office.call("POST", "/exams", {**body, "kind": "dtm", "max_score": 5}, 422)


async def test_exam_is_taken_by_those_who_were_there(office, own):
    exam = (await office.exam(held_on="2026-08-01"))["id"]  # before the course
    assert (await office.call("GET", f"/exams/{exam}"))["rows"] == []
    await office.result(exam, IELTS, expected=400)
    await office.call("PATCH", f"/exams/{exam}", {"held_on": str(TODAY)})
    await office.result(exam, IELTS)
    await office.result(exam, IELTS, own.free_student, expected=400)


async def test_deleted_exam_is_gone(office, session):
    exam = (await office.exam())["id"]
    await office.result(exam, IELTS)
    await office.call("DELETE", f"/exams/{exam}")
    await office.call("GET", f"/exams/{exam}", expected=404)
    assert len((await office.progress())["exams"]) == 1  # the one of the factory
    rows = (await session.exec(select(ExamResult))).all()
    assert len(rows) == 2  # but nothing is lost


# --- materials ------------------------------------------------------------


async def test_materials_of_a_course_and_of_a_group(office, teacher, own):
    course = {"name": "Audio", "link": "https://t.me/audio"}
    body = {**course, "course_id": own.ids["course_id"]}
    await teacher.call("POST", "/materials", body, 403)  # it is for every group
    shared = await office.call("POST", "/materials", body)
    mine = await teacher.call(
        "POST", "/materials", {**course, "name": "Test", "group_id": office.group}
    )
    of_course = await office.call("GET", f"/materials?course_id={body['course_id']}")
    assert [row["name"] for row in of_course] == ["Audio"]
    of_group = await teacher.call("GET", f"/materials?group_id={office.group}")
    # Those without a topic come first, then in the order of the plan.
    assert [row["name"] for row in of_group] == ["Audio", "Test", "Kitob"]

    path = f"/materials/{shared['id']}"
    await teacher.call("PATCH", path, {"name": "Meniki"}, 403)
    await teacher.call("DELETE", path, expected=403)
    path = f"/materials/{mine['id']}"
    changed = await teacher.call("PATCH", path, {"for_students": False})
    assert changed["for_students"] is False
    await teacher.call("DELETE", path)
    await office.call("GET", "/materials", expected=400)


async def test_materials_of_other_groups_stay_hidden(office, teacher, own):
    group = own.ids["group_id"]
    await office.new_group()  # not this teacher's
    body = {"group_id": office.group, "name": "Sir", "link": "https://a.uz"}
    hidden = await office.call("POST", "/materials", body)
    await teacher.call("GET", f"/materials?group_id={office.group}", expected=404)
    await teacher.call("DELETE", f"/materials/{hidden['id']}", expected=404)
    rows = await teacher.call("GET", f"/materials?group_id={group}")
    assert "Sir" not in [row["name"] for row in rows]


# --- progress -------------------------------------------------------------


async def test_progress_adds_everything_up(office, own):
    topic = (await office.call("GET", f"/courses/{own.ids['course_id']}/topics"))[0]
    days = [TODAY - timedelta(days=n) for n in (7, 5, 2, 0)]
    lessons = [await office.lesson(day) for day in days]
    await office.grade(lessons[0], 5)
    await office.grade(lessons[1], 4, "late")
    await office.grade(lessons[2], None, "absent")
    path = f"/lessons/{lessons[0]}/topic"
    await office.call("PUT", path, {"topic_id": topic["id"]})
    await office.give(lessons[0])
    await office.check(lessons[1], "done")
    await office.give(lessons[1])
    await office.check(lessons[2], "missed")

    progress = await office.progress()
    (row,) = progress["groups"]
    assert (row["lessons"], row["present"], row["late"], row["absent"]) == (3, 1, 1, 1)
    assert row["grade"] == "4.5" and row["topics"] == ["Alphabet"]
    assert row["homework"] == {"done": 1, "partly": 0, "missed": 1}
    assert [mark["grade"] for mark in progress["grades"]] == [4, 5]
    assert [exam["score"] for exam in progress["exams"]] == ["80"]

    query = f"?day_from={TODAY}&day_to={TODAY}"
    empty = await office.progress(query)
    assert empty["groups"] == empty["exams"] == []


async def test_parts_keep_their_order(office):
    parts = dict.fromkeys(("second", "first", "history", "maths", "language"), 5)
    await office.result((await office.exam(kind="dtm"))["id"], parts)
    (exam, _) = (await office.progress())["exams"]
    assert list(exam["parts"]) == ["language", "maths", "history", "first", "second"]


async def test_teacher_sees_the_progress_in_their_own_groups(office, teacher):
    student = office.student
    await office.grade(await office.lesson(MONDAY), 5)
    await office.new_group(student=student)
    await office.grade(await office.lesson(TODAY, hour=15), 2)
    await office.exam(name="Begona")
    assert len((await office.progress())["groups"]) == 2
    theirs = await teacher.progress()
    assert [row["grade"] for row in theirs["groups"]] == ["5"]


async def test_progress_on_paper(office):
    await office.grade(await office.lesson(MONDAY), 5)
    await office.result((await office.exam())["id"], IELTS)
    for language, words in (
        ("uz", ("O'qish natijalari", "Tinglash 6.5", "6.5 / 9", "Oraliq")),
        ("ru", ("Результаты обучения", "Аудирование 6.5", "Средняя оценка")),
    ):
        path = f"/students/{office.student}/progress/file?language={language}"
        text = await words_of(office.client, path)
        for word in words:
            assert word in text, (word, text)
    empty = f"/students/{office.world.free_student}/progress/file"
    assert "belgilangan darslar" in await words_of(office.client, empty)


# --- certificates ---------------------------------------------------------


async def test_certificate_is_checked_by_anybody(office, anonymous, own):
    body = {"student_id": office.student, "group_id": office.group, "result": "B2"}
    paper = await office.call("POST", "/certificates", body)
    assert (paper["number"], paper["course_name"]) == (2, "English")
    assert paper["link"].endswith(f"/certificate/{paper['id']}")
    text = await words_of(office.client, f"/certificates/{paper['id']}/file")
    assert "Ali Valiyev" in text and "B2" in text and "SERTIFIKAT" in text

    path = f"/certificate-checks/{paper['id']}"
    found = (await anonymous.get(path)).json()
    assert found["is_valid"] and found["centre"] == "own"
    assert found["student_name"] == "Ali Valiyev"
    assert found.keys() == {
        "number",
        "student_name",
        "course_name",
        "result",
        "issued_on",
        "centre",
        "is_valid",
    }
    await office.call("DELETE", f"/certificates/{paper['id']}")
    assert (await anonymous.get(path)).json()["is_valid"] is False
    unknown = f"/certificate-checks/{own.centre_id}"
    assert (await anonymous.get(unknown)).status_code == 404
    again = await office.call("POST", "/certificates", body)
    assert again["number"] == 3  # the number is not used twice


async def test_certificates_for_a_whole_group(office, own):
    path = f"/groups/{office.group}/certificates"
    place = {"student_id": own.free_student, "group_id": office.group}
    await office.call("POST", path, {"student_ids": [own.free_student]}, 404)
    await office.call("POST", "/enrollments", {**place, "joined_on": str(TODAY)})
    body = {"student_ids": [office.student, own.free_student], "result": "A2"}
    await office.call("POST", path, body)
    rows = (await office.call("GET", f"/certificates?group_id={office.group}"))["items"]
    assert [row["number"] for row in rows] == [3, 2, 1]
    assert {row["result"] for row in rows} == {"A2", None}
    text = await words_of(office.client, path)
    assert text.count("SERTIFIKAT") == 3
    await office.new_group()
    empty = f"/groups/{office.group}/certificates"
    await office.call("GET", empty, expected=404)


async def test_certificate_keeps_what_was_printed(office, teacher):
    body = {"student_id": office.student, "course_name": "Yozgi lager"}
    paper = await office.call("POST", "/certificates", body)
    path = f"/students/{office.student}"
    await office.call("PATCH", path, {"first_name": "Boshqa"})
    rows = await teacher.call("GET", f"/certificates?student_id={office.student}")
    assert rows["items"][0] == paper and paper["student_name"] == "Ali Valiyev"
    await teacher.call("POST", "/certificates", body, 403)
    await office.call("POST", "/certificates", {"student_id": office.student}, 422)
    body["issued_on"] = "2026-06-01"
    paper = await office.call("POST", "/certificates", body)
    assert paper["issued_on"] == "2026-06-01"


# --- the family -----------------------------------------------------------


async def test_family_sees_how_the_child_studies(office, own, family):  # noqa: F811
    given, now = await office.lesson(MONDAY), await office.lesson(TODAY)
    await office.grade(given, 4)
    await office.give(given)
    await office.check(now, "done")
    await office.give(now, "Yangi")
    secret = {"group_id": office.group, "name": "Javoblar", "link": "https://a.uz"}
    await office.call("POST", "/materials", {**secret, "for_students": False})

    path = f"/family/students/{office.student}"
    study = (await family.get(f"{path}/study")).json()
    assert [(row["text"], row["status"]) for row in study["homework"]] == [
        ("Yangi", None),
        ("5-mashq", "done"),
        ("12-mashq", None),
    ]
    assert [row["name"] for row in study["materials"]] == ["Kitob"]
    assert study["groups"][0]["grade"] == "4"
    assert len(study["certificates"]) == len(study["exams"]) == 1
    assert (await family.get(path)).json()["marks"][0]["grade"] == 4
    stranger = f"/family/students/{own.free_student}/study"
    assert (await family.get(stranger)).status_code == 404


async def test_homework_from_before_the_student_came(office, family):  # noqa: F811
    student = office.student
    await office.new_group()
    for day in (MONDAY, TODAY):
        await office.give(await office.lesson(day, hour=15), f"{day}")
    body = {"student_id": student, "group_id": office.group, "joined_on": str(TODAY)}
    await office.call("POST", "/enrollments", body)
    study = (await family.get(f"/family/students/{student}/study")).json()
    assert [row["text"] for row in study["homework"]] == [str(TODAY), "12-mashq"]
