import datetime
from random import choice, random
from typing import List, Optional

from fastapi import APIRouter, Request, status
from fastapi.params import Query
from fastapi.responses import HTMLResponse

from src.apps.group.groups.service import GroupService
from src.apps.room.service import RoomService
from src.core.dependencies import SessionDependency
from src.core.types import UserTypes, WeekDays
from src.frontend.utils import require_login

from ..config import templates

timetable_router = APIRouter()


def generate_times():
    return [datetime.time(hour=i, minute=0) for i in range(0, 24)]


async def generate_time_table(
    branch_id: str, day: WeekDays | None, session: SessionDependency
):
    """Generate the timetable schedule for all rooms of a branch"""

    COLORS = [
        "red",
        "orange",
        "amber",
        "lime",
        "green",
        "teal",
        "sky",
        "blue",
        "violet",
        "pink",
        "rose",
    ]

    schedule = {}

    # Fetch rooms for the branch
    rooms = await RoomService.get_rooms_by_branch(
        branch_id=branch_id, session=session, commons=None
    )
    times = generate_times()

    groups_by_day = await GroupService.get_timetable(
        branch_id=branch_id, session=session, day=day
    )

    for room in rooms:
        room_groups = []

        for time in times:
            group = next(
                (
                    gr
                    for gr in groups_by_day
                    if gr.start_time == time and gr.room_id == room.id
                ),
                None,
            )

            if group:

                datetime2 = datetime.datetime.combine(
                    datetime.date.today(), group.start_time
                )
                datetime1 = datetime.datetime.combine(
                    datetime.date.today(), group.end_time
                )

                timedelta = datetime1 - datetime2

                duration = int(str(timedelta).split(":")[0])

                room_groups.append(
                    {"group": group, "duration": duration, "color": choice(COLORS)}
                )
            else:
                room_groups.append(False)

        schedule[room.name] = room_groups

    for room, groups in schedule.items():
        i = 0

        while i < len(groups):
            if isinstance(groups[i], dict) and "duration" in groups[i]:
                duration = groups[i]["duration"]
                del groups[i + 1 : i + duration]

            i += 1

        schedule[room] = groups

    return schedule


@timetable_router.get("/timetable", response_class=HTMLResponse, name="timetable")
@require_login(roles=[UserTypes.MANAGER, UserTypes.ADMIN, UserTypes.CEO])
async def time_table(
    request: Request,
    session: SessionDependency,
    day: Optional[WeekDays] = Query(None),
    user: dict = None,
):

    schedule_day = await generate_time_table(
        branch_id=user["branch_id"], day=day, session=session
    )
    times = generate_times()
    rooms = await RoomService.get_rooms_by_branch(
        branch_id=user["branch_id"], session=session, commons=None
    )
    groups = await GroupService.get_timetable(
        branch_id=user["branch_id"], session=session, day=day
    )

    return templates.TemplateResponse(
        "groups/timetable.html",
        {
            "request": request,
            "schedule_day": schedule_day,
            "times": times,
            "rooms": rooms,
            "groups": groups,
            "day": day,
            "user": user,
            "week_days": list(WeekDays),
        },
    )
