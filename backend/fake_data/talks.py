"""What colleagues have written to each other in the last days."""

import uuid
from datetime import timedelta

from apps import clock
from apps.auth.tenancy import Tenant
from apps.chat.models import Chat, ChatMember, ChatMessage

# A name is the end of a login: "menejer" is demo-menejer, "" is the director.
TALKS = [
    (
        "O'qituvchilar",
        ("", "menejer", "admin", "ustoz1", "ustoz2", "ustoz3"),
        [
            ("menejer", "Assalomu alaykum! Juma kuni soat 18:00 da yig'ilish bo'ladi."),
            ("ustoz2", "Va alaykum assalom, boraman."),
            ("ustoz1", "Mening darsim 18:30 da tugaydi, biroz kechikaman."),
            ("menejer", "Mayli, sizning savollaringizni oxirida ko'ramiz."),
            ("", "Yarim yillik imtihon natijalarini ham olib keling."),
            ("admin", "2-xonaning proyektori tuzatildi."),
            ("ustoz3", "Rahmat! Bugungi darsda ishlatib ko'raman."),
        ],
        2,
    ),
    (
        "Qabul",
        ("menejer", "admin", "marketing"),
        [
            (
                "marketing",
                "Instagramdan kelgan arizalarga bugun qo'ng'iroq qildinglarmi?",
            ),
            ("admin", "Hammasiga qildim, ikkitasi shanba kuni sinov darsiga keladi."),
        ],
        0,
    ),
    (
        None,
        ("", "menejer"),
        [
            ("", "Yangi guruh uchun xona topildimi?"),
            ("menejer", "Ha, 3-xona seshanba va payshanba kunlari bo'sh ekan."),
            ("", "Zo'r, unda dushanbadan qabulni ochamiz."),
            ("menejer", "Kelishdik. Jadvalni bugun kiritaman."),
        ],
        1,
    ),
    (
        None,
        ("admin", "ustoz1"),
        [
            ("ustoz1", "Ertangi darsni soat 16:00 ga ko'chirsak bo'ladimi?"),
            ("admin", "Bo'ladi, ota-onalarga xabar ketadi."),
        ],
        0,
    ),
]


def write_to_each_other(
    tenant: Tenant, login: str, staff: dict[str, uuid.UUID]
) -> None:
    """The last `unread` messages are still waiting for everybody but their writer."""
    now = clock.now()
    for order, (name, people, lines, unread) in enumerate(TALKS):
        ids = {key: staff[f"{login}-{key}" if key else login] for key in people}
        pair = None if name else ":".join(sorted(map(str, ids.values())))
        began = now - timedelta(hours=3 + 5 * order)
        last_at = began + timedelta(minutes=7 * len(lines))
        chat = Chat(name=name, pair=pair, last_number=len(lines), last_at=last_at)
        tenant.session.add(chat)
        for index, (key, member_id) in enumerate(ids.items()):
            own = [number for number, line in enumerate(lines, 1) if line[0] == key]
            tenant.session.add(
                ChatMember(
                    chat_id=chat.id,
                    membership_id=member_id,
                    is_admin=name is not None and index == 0,
                    read_number=max([len(lines) - unread, *own]),
                )
            )
        for number, (key, text) in enumerate(lines, 1):
            tenant.session.add(
                ChatMessage(
                    chat_id=chat.id,
                    number=number,
                    author_id=ids[key],
                    text=text,
                    created_at=began + timedelta(minutes=7 * number),
                )
            )
