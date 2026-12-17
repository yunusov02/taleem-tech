"""The sheet on which staff sign for their pay."""

from collections import defaultdict
from datetime import date
from decimal import Decimal

from apps.auth.models import Membership
from apps.auth.tenancy import Tenant
from apps.documents.paper import Paper, money
from apps.documents.words import Language, say_month
from apps.finance.models import Payroll
from apps.finance.payroll import WITH_LINES
from apps.types import PayrollLineKind, PayrollStatus
from apps.users.models import User

# Which column a line of a payroll belongs to. Corrections change what was earned.
COLUMNS = {
    PayrollLineKind.BASE: "earned",
    PayrollLineKind.CORRECTION: "earned",
    PayrollLineKind.BONUS: "bonus",
    PayrollLineKind.PENALTY: "penalty",
    PayrollLineKind.ADVANCE: "advance",
}
SUMS = ("earned", "bonus", "penalty", "advance", "to_pay")


def _cell(amount: Decimal) -> str:
    return money(amount) if amount else "–"


async def get_payroll_sheet(tenant: Tenant, month: date, language: Language) -> Paper:
    statement = (
        tenant.select(Payroll)
        .join(Membership, Membership.id == Payroll.membership_id)
        .join(User, User.id == Membership.user_id)
        .where(Payroll.period == month)
        .options(*WITH_LINES)
        .order_by(User.first_name, User.last_name, Payroll.id)
    )
    payrolls = (await tenant.session.exec(statement)).unique().all()

    rows, total = [], defaultdict(Decimal)
    for payroll in payrolls:
        sums: dict[str, Decimal] = defaultdict(Decimal)
        for line in payroll.lines:
            sums[COLUMNS[line.kind]] += line.amount
        sums["to_pay"] = payroll.total
        for column in SUMS:
            total[column] += sums[column]
        rows.append((payroll.staff.name, sums))

    paper = Paper(language, orientation="landscape", margin=14)
    paper.line_of(tenant.centre.name, size=10)
    title = f"{paper.say('payroll')}: {say_month(month, language)}"
    paper.line_of(title, bold=True, size=15, height=9)
    if any(payroll.status is PayrollStatus.DRAFT for payroll in payrolls):
        paper.line_of(paper.say("draft"), size=9)
    paper.ln(3)
    paper.set_font("Noto", size=9.5)
    with paper.table(
        col_widths=(5, 32, 15, 13, 13, 13, 15, 22),
        text_align=("RIGHT", "LEFT", *["RIGHT"] * len(SUMS), "LEFT"),
        line_height=7,
        padding=(0.6, 1.5),
    ) as table:
        table.row(
            ["№", paper.say("staff"), *map(paper.say, SUMS), paper.say("signature")]
        )
        for number, (name, sums) in enumerate(rows, 1):
            table.row([str(number), name, *(_cell(sums[c]) for c in SUMS), ""])
        paper.set_font("Noto", "B", 9.5)
        table.row(["", paper.say("total"), *(_cell(total[c]) for c in SUMS), ""])
    paper.signatures(paper.say("director"), paper.say("accountant"))
    return paper
