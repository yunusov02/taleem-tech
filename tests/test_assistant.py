"""What an AI may read and how it answers. The AI itself is played here."""

import json
from decimal import Decimal
from types import SimpleNamespace

import anthropic
import httpx2
import pytest
from sqlmodel import select

from apps.assistant import chat, tools  # noqa: F401  (registers the tools)
from apps.assistant.models import AssistantCall, AssistantTurn
from apps.assistant.registry import TOOLS, Asking, plain, tools_for, use
from apps.auth.tenancy import load_tenant
from apps.db.session import AsyncSessionLocal
from apps.settings import settings
from apps.types import AssistantSource, RoleCode
from tests.conftest import TODAY
from tests.test_mcp import switch_on
from tests.test_money import Office

CHAT = Asking(AssistantSource.CHAT)


async def ask(world, role, tool, **arguments):
    """What a tool tells this person."""
    async with AsyncSessionLocal() as session:
        tenant = await load_tenant(session, world.staff[role])
        answer = await use(tenant, tool, arguments, CHAT)
    return answer.text if answer.is_error else json.loads(answer.text)


async def names_for(world, role) -> set[str]:
    async with AsyncSessionLocal() as session:
        tenant = await load_tenant(session, world.staff[role])
        return {tool.name for tool in tools_for(tenant)}


# --- what a tool tells ----------------------------------------------------


async def test_every_tool_answers(own):
    needed = {"student": {"student": "Ali Valiyev"}, "group": {"group": "a"}}
    for name in TOOLS:
        told = await ask(own, RoleCode.CEO, name, **needed.get(name, {}))
        assert isinstance(told, dict), (name, told)
        assert told["page"].startswith("/"), name


async def test_a_tool_is_for_those_who_see_the_page(own):
    everything = await names_for(own, RoleCode.CEO)
    assert everything == set(TOOLS)
    finance = await names_for(own, RoleCode.FINANCE)
    assert {"profit", "group_profit", "debtors"} <= finance
    assert not {"lessons", "group", "leads"} & finance
    assert await names_for(own, RoleCode.MARKETING) == {"today", "leads"}
    assert "group_profit" not in await names_for(own, RoleCode.MANAGER)

    told = await ask(own, RoleCode.MARKETING, "profit")
    assert told == "There is no tool called 'profit' for this person."


async def test_the_numbers_of_the_pages(own, ceo):
    office = Office(ceo, own)
    await office.pay(100_000)
    page = (await ceo.get("/dashboard")).json()
    told = await ask(own, RoleCode.CEO, "today")
    assert told["money"]["received_today"] == float(page["money"]["received_today"])
    assert told["students"]["studying"] == page["students"]["studying"]

    debtors = (await ceo.get("/students?debtors=true")).json()
    told = await ask(own, RoleCode.CEO, "debtors")
    assert told["total"] == debtors["total"]
    owed = sum(Decimal(row["balance"]) for row in debtors["items"])
    assert told["owed_by_all"] == -owed

    paid = await ask(own, RoleCode.CEO, "payments", day_from=str(TODAY))
    assert paid["by_method"]["cash"]["paid"] >= 100_000
    profit = (await ceo.get("/finance/profit")).json()
    told = await ask(own, RoleCode.CEO, "profit")
    assert told["profit"] == float(profit["profit"])


async def test_money_is_for_those_who_may_see_it(own):
    told = await ask(own, RoleCode.TEACHER, "find_students")
    assert all("balance" not in row for row in told["students"])
    code = told["students"][0]["code"]
    told = await ask(own, RoleCode.TEACHER, "student", student=code)
    assert not {"balance", "last_payments"} & told.keys()
    told = await ask(own, RoleCode.CEO, "student", student=code)
    assert {"balance", "last_payments"} <= told.keys()


async def test_a_teacher_gets_own_groups_only(own, ceo):
    every = await ask(own, RoleCode.CEO, "find_students")
    told = await ask(own, RoleCode.TEACHER, "find_students")
    assert 0 < told["total"] < every["total"]


async def test_another_centre_does_not_exist(own, foreign, ceo):
    theirs = await ask(foreign, RoleCode.CEO, "find_students")
    codes = {row["code"] for row in theirs["students"]}
    ours = await ask(own, RoleCode.CEO, "find_students")
    assert not codes & {row["code"] for row in ours["students"]}
    told = await ask(own, RoleCode.CEO, "student", student=codes.pop())
    assert told.startswith("There is no student")


async def test_telephones_and_addresses_are_not_told(own, ceo):
    student = own.ids["student_id"]
    body = {"address": "Bunyodkor 1", "notes": "Yashirin gap"}
    assert (await ceo.patch(f"/students/{student}", json=body)).status_code == 200
    person = (await ceo.get(f"/students/{student}")).json()
    secrets = [person["phone_number"], "Bunyodkor", "Yashirin", "+998", student[:13]]
    needed = {
        "student": {"student": person["code"]},
        "group": {"group": "a"},
    }
    for name in TOOLS:
        told = await ask(own, RoleCode.CEO, name, **needed.get(name, {}))
        told.pop("page")
        found = [one for one in secrets if one and one in json.dumps(told)]
        assert not found, (name, found)


async def test_names_as_people_write_them(own, ceo):
    branch = own.ids["branch_id"]
    for first, last in (("O'g'iloy", "Yo'ldosheva"), ("Aziz", "Karimov")):
        body = {"first_name": first, "last_name": last, "branch_id": branch}
        assert (await ceo.post("/students", json=body)).status_code == 201
    for written in ("O‘g‘iloy", "yoʻldosheva oʻgʻiloy", "YO'LDOSHEVA"):
        told = await ask(own, RoleCode.CEO, "student", student=written)
        assert told["name"] == "O'g'iloy Yo'ldosheva", written
    for written in ("%", "_", "\\"):
        told = await ask(own, RoleCode.CEO, "find_students", name=written)
        assert told["total"] == 0, written


async def test_one_of_several(own, ceo):
    branch = own.ids["branch_id"]
    for last in ("Valiyev", "Valiyeva"):
        body = {"first_name": "Olim", "last_name": last, "branch_id": branch}
        await ceo.post("/students", json=body)
    told = await ask(own, RoleCode.CEO, "student", student="Olim")
    assert told.startswith("More than one student")
    assert "Olim Valiyev (code " in told
    # The whole name is enough, though the other one begins with it.
    told = await ask(own, RoleCode.CEO, "student", student="olim valiyev")
    assert told["name"] == "Olim Valiyev"


async def test_mistakes_are_explained(own):
    async def told(tool, **arguments):
        return await ask(own, RoleCode.CEO, tool, **arguments)

    assert "The branches are: " in await told("profit", branch="Nowhere")
    assert "month" in await told("profit", month="last")
    assert "longer than a year" in await told("payments", day_from="2020-01-01")
    assert "later than" in await told("payments", day_from="2027-01-01")
    assert "not permitted" in await told("today", password="x")


async def test_an_error_of_ours(own, monkeypatch, session):
    async def broken(tenant, args):
        raise RuntimeError("a secret of the database")

    monkeypatch.setitem(
        TOOLS,
        "today",
        SimpleNamespace(
            **{**vars(TOOLS["today"]), "run": broken, "is_for": lambda tenant: True}
        ),
    )
    told = await ask(own, RoleCode.CEO, "today")
    assert "secret" not in told
    calls = await session.exec(
        select(AssistantCall).where(AssistantCall.error.is_not(None))
    )
    assert calls.one().error == told


def test_short_and_readable():
    told = plain({"a": Decimal("5.00"), "b": Decimal("4.5"), "c": None})
    assert told == {"a": 5, "b": 4.5}


# --- the conversation -----------------------------------------------------


class Ai:
    """Claude as far as the chat needs it. `turns`: what it does one after another."""

    def __init__(self, *turns):
        self.turns = list(turns)
        self.asked: list[dict] = []
        self.beta = SimpleNamespace(messages=self)

    def stream(self, **request):
        self.asked.append({**request, "messages": list(request["messages"])})
        turn = self.turns.pop(0)
        if isinstance(turn, Exception):
            raise turn
        return _Stream(turn)


class _Stream:
    def __init__(self, turn):
        self.turn = turn

    async def __aenter__(self):
        return self

    async def __aexit__(self, *error):
        pass

    async def __aiter__(self):
        for text in self.turn.get("texts", []):
            yield SimpleNamespace(type="text", text=text)

    async def get_final_message(self):
        uses = [
            SimpleNamespace(type="tool_use", id=f"use-{i}", name=name, input=arguments)
            for i, (name, arguments) in enumerate(self.turn.get("tools", []))
        ]
        return SimpleNamespace(
            content=[SimpleNamespace(type="thinking"), *uses],
            stop_reason=self.turn.get("stop", "tool_use" if uses else "end_turn"),
            usage=SimpleNamespace(
                input_tokens=100,
                cache_read_input_tokens=1000,
                cache_creation_input_tokens=None,
                output_tokens=10,
            ),
        )


@pytest.fixture
def ai(monkeypatch):
    def play(*turns) -> Ai:
        one = Ai(*turns)
        monkeypatch.setattr(chat, "_client", one)
        return one

    monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "a-key")
    return play


async def say(person, question, chat_id=None) -> list[dict]:
    body = {"question": question, "chat_id": chat_id}
    response = await person.post("/assistant/questions", json=body)
    assert response.status_code == 200, response.text
    assert response.headers["X-Accel-Buffering"] == "no"
    lines = [line for line in response.text.split("\n\n") if line.startswith("data: ")]
    return [json.loads(line.removeprefix("data: ")) for line in lines]


async def test_a_question_and_its_answer(session, ceo, ai):
    await switch_on(ceo)
    one = ai(
        {"tools": [("today", {}), ("profit", {"branch": "Nowhere"})]},
        {"texts": ["Bugun ", "**3 ta** dars."]},
    )
    events = await say(ceo, "Bugun nechta dars bor?")
    assert [event["type"] for event in events] == [
        "chat",
        "tool",
        "tool",
        "text",
        "text",
    ]

    first, second = one.asked
    assert {tool["name"] for tool in first["tools"]} == set(TOOLS)
    assert "Wednesday, 2026-12-16" in first["messages"][0]["content"][0]["text"]
    assert "2026" not in first["system"][0]["text"]  # or it would not be cached
    good, bad = second["messages"][-1]["content"]
    assert json.loads(good["content"])["today"] == str(TODAY)
    assert good["tool_use_id"] == "use-0" and not good["is_error"]
    assert bad["is_error"]

    page = (await ceo.get(f"/assistant/chats/{events[0]['id']}")).json()
    assert page["title"] == "Bugun nechta dars bor?"
    turn = page["turns"][0]
    assert turn["answer"] == "Bugun **3 ta** dars."
    assert turn["tools"] == ["today", "profit"]
    assert not turn["is_coming"]
    row = (
        await session.exec(select(AssistantTurn).where(AssistantTurn.id == turn["id"]))
    ).one()
    assert (row.input_tokens, row.output_tokens) == (2200, 20)
    calls = (await ceo.get("/assistant/calls")).json()["items"]
    assert [(row["tool"], row["source"]) for row in calls[:2]] == [
        ("profit", "chat"),
        ("today", "chat"),
    ]


async def test_the_conversation_goes_on(ceo, ai):
    await switch_on(ceo)
    ai({"texts": ["Ali qarzdor."]})
    chat_id = (await say(ceo, "Kim qarzdor?"))[0]["id"]
    one = ai({"texts": ["100 000 so'm."]})
    assert (await say(ceo, "Qancha?", chat_id))[0]["id"] == chat_id
    told = one.asked[0]["messages"]
    assert [message["content"] for message in told[:2]] == [
        "Kim qarzdor?",
        "Ali qarzdor.",
    ]
    assert told[2]["content"][1]["text"] == "Qancha?"
    assert len((await ceo.get("/assistant/chats")).json()) == 2  # one of the factory


async def test_it_has_to_answer_in_the_end(ceo, ai):
    await switch_on(ceo)
    again = [{"tools": [("today", {})]}] * (chat.ROUNDS - 1)
    one = ai(*again, {"texts": ["Bilmadim."]})
    events = await say(ceo, "Nima gap?")
    assert events[-1]["text"] == "Bilmadim."
    choices = [request["tool_choice"]["type"] for request in one.asked]
    assert choices == ["auto"] * (chat.ROUNDS - 1) + ["none"]


async def test_the_ai_is_silent(ceo, ai):
    await switch_on(ceo)
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    for turn, code in (
        (anthropic.APIConnectionError(request=request), "chat_busy"),
        (
            anthropic.AuthenticationError(
                "bad key", response=httpx2.Response(401, request=request), body=None
            ),
            "chat_failed",
        ),
        ({"texts": ["Bu"], "stop": "refusal"}, "chat_failed"),
        ({"texts": []}, "chat_failed"),
    ):
        ai(turn)
        before = (await ceo.get("/assistant")).json()["asked"]
        events = await say(ceo, "Salom bering")
        assert events[-1] == {"type": "error", "code": code}
        page = (await ceo.get(f"/assistant/chats/{events[0]['id']}")).json()
        assert page["turns"][0]["error"] == code
        assert page["turns"][0]["answer"] is None
        # We could not answer: the centre does not lose a question.
        assert (await ceo.get("/assistant")).json()["asked"] == before


async def test_a_conversation_is_private(own, ceo, log_in, ai):
    await switch_on(ceo)
    ai({"texts": ["Salom."]})
    chat_id = (await say(ceo, "Salom"))[0]["id"]
    manager = await log_in(own, RoleCode.MANAGER)
    assert (await manager.get("/assistant/chats")).json() == []
    assert (await manager.get(f"/assistant/chats/{chat_id}")).status_code == 404
    assert (await manager.delete(f"/assistant/chats/{chat_id}")).status_code == 404
    log = (await ceo.get("/audit-log?limit=100")).text
    assert "assistant_chat" not in log and "assistant_turn" not in log


async def test_forgetting(session, ceo, ai):
    await switch_on(ceo)
    ai({"texts": ["Salom."]})
    chat_id = (await say(ceo, "Juda shaxsiy savol"))[0]["id"]
    asked = (await ceo.get("/assistant")).json()["asked"]
    assert (await ceo.delete(f"/assistant/chats/{chat_id}")).status_code == 204
    assert (await ceo.get(f"/assistant/chats/{chat_id}")).status_code == 404
    turns = (await session.exec(select(AssistantTurn))).all()
    assert "Juda shaxsiy savol" not in [turn.question for turn in turns]
    # Otherwise the limit would be easy to go round.
    assert (await ceo.get("/assistant")).json()["asked"] == asked


async def test_the_limit_of_a_month(ceo, ai, monkeypatch, travel):
    await switch_on(ceo)
    monkeypatch.setattr(settings, "ASSISTANT_QUESTIONS", 2)
    ai({"texts": ["Bir."]}, {"texts": ["Yangi oy."]})
    await say(ceo, "Birinchi")  # there is one of the factory
    response = await ceo.post("/assistant/questions", json={"question": "Ikkinchi"})
    assert response.json()["code"] == "questions_over"
    assert response.json()["details"] == {"limit": 2}
    travel(TODAY.replace(year=2027, month=1))
    assert (await say(ceo, "Ikkinchi"))[-1]["text"] == "Yangi oy."


async def test_not_switched_on(own, ceo, log_in, ai, monkeypatch):
    body = {"question": "Salom"}
    answer = await ceo.post("/assistant/questions", json=body)
    assert answer.json()["code"] == "assistant_off"
    await switch_on(ceo)
    monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", None)
    answer = await ceo.post("/assistant/questions", json=body)
    assert answer.json()["code"] == "chat_off"
    assert not (await ceo.get("/assistant")).json()["has_chat"]
    teacher = await log_in(own, RoleCode.TEACHER)
    assert (await teacher.post("/assistant/questions", json=body)).status_code == 403


def _stream_of(blocks: list[dict], stop: str) -> bytes:
    """An answer as the API sends it, word by word."""
    usage = {"input_tokens": 5, "output_tokens": 1, "cache_read_input_tokens": 7}
    start = {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "claude-opus-5-5",
        "content": [],
        "stop_reason": None,
        "stop_sequence": None,
        "usage": usage,
    }
    events = [{"type": "message_start", "message": start}]
    for index, block in enumerate(blocks):
        deltas = block.pop("deltas")
        about = {"type": "content_block_start", "index": index}
        events.append({**about, "content_block": block})
        about["type"] = "content_block_delta"
        events += [{**about, "delta": delta} for delta in deltas]
        events.append({"type": "content_block_stop", "index": index})
    ending = {"stop_reason": stop, "stop_sequence": None}
    events.append(
        {"type": "message_delta", "delta": ending, "usage": {"output_tokens": 9}}
    )
    events.append({"type": "message_stop"})
    lines = [f"event: {one['type']}\ndata: {json.dumps(one)}\n\n" for one in events]
    return "".join(lines).encode()


async def test_with_the_real_library(ceo, monkeypatch):
    """The library of Anthropic with a server of ours behind it: what goes over the wire
    and that a thought comes back to them as they have sent it."""
    await switch_on(ceo)
    thought = {"type": "thinking", "thinking": "", "signature": ""}
    signed = {"type": "signature_delta", "signature": "signed"}
    use_today = {"type": "tool_use", "id": "toolu_1", "name": "today", "input": {}}
    answers = [
        _stream_of(
            [
                {**thought, "deltas": [signed]},
                {
                    **use_today,
                    "deltas": [{"type": "input_json_delta", "partial_json": "{}"}],
                },
            ],
            "tool_use",
        ),
        _stream_of(
            [
                {
                    "type": "text",
                    "text": "",
                    "deltas": [
                        {"type": "text_delta", "text": "Bugun "},
                        {"type": "text_delta", "text": "dars bor."},
                    ],
                }
            ],
            "end_turn",
        ),
    ]
    sent = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        sent.append((request.headers, json.loads(request.content)))
        header = {"content-type": "text/event-stream"}
        return httpx2.Response(200, headers=header, content=answers.pop(0))

    http = httpx2.AsyncClient(transport=httpx2.MockTransport(handle))
    client = anthropic.AsyncAnthropic(api_key="a-key", http_client=http)
    monkeypatch.setattr(chat, "_client", client)
    monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "a-key")

    events = await say(ceo, "Bugun dars bormi?")
    assert [event.get("text") for event in events[-2:]] == ["Bugun ", "dars bor."]
    headers, body = sent[0]
    assert "server-side-fallback" in headers["anthropic-beta"]
    assert body["model"] == settings.ASSISTANT_MODEL
    assert body["stream"] and body["fallbacks"] == "default"
    _, body = sent[1]
    assert body["messages"][:-2] == sent[0][1]["messages"]
    assert body["messages"][1]["content"] == [
        {"type": "thinking", "thinking": "", "signature": "signed"},
        use_today,
    ]
    page = (await ceo.get(f"/assistant/chats/{events[0]['id']}")).json()
    assert page["turns"][0]["answer"] == "Bugun dars bor."
