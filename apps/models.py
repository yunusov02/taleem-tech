"""Imports every model, so that SQLModel.metadata describes the whole database."""

from apps.analytics.models import (  # noqa: F401
    Benchmark,
    RiskCheck,
    StudentContact,
)
from apps.assistant.models import (  # noqa: F401
    AssistantCall,
    AssistantChat,
    AssistantConnection,
    AssistantTurn,
)
from apps.audit.models import AuditLog  # noqa: F401
from apps.auth.models import (  # noqa: F401
    Membership,
    MembershipBranch,
    MembershipRole,
    Role,
)
from apps.branch.models import Branch  # noqa: F401
from apps.brand.models import CentreDomain  # noqa: F401
from apps.calls.models import PhoneCall, PhoneLine  # noqa: F401
from apps.centre.models import (  # noqa: F401
    Centre,
    CentreLogo,
    CentreSettings,
    CustomField,
)
from apps.chat.models import (  # noqa: F401
    Chat,
    ChatMember,
    ChatMessage,
    ChatPicture,
)
from apps.coins.models import (  # noqa: F401
    CoinEntry,
    Prize,
    PrizeOrder,
    PrizePicture,
)
from apps.course.models import Course, Curriculum  # noqa: F401
from apps.documents.models import Contract, ContractTemplate  # noqa: F401
from apps.door.models import Arrival, Door  # noqa: F401
from apps.enrollment.models import (  # noqa: F401
    Discount,
    DiscountRule,
    Enrollment,
    Freeze,
)
from apps.finance.models import (  # noqa: F401
    Budget,
    CashEntry,
    CashShift,
    ExpenseTemplate,
    Payroll,
    PayrollLine,
)
from apps.group.models import (  # noqa: F401
    Group,
    GroupTeacher,
    GroupTime,
    WaitlistEntry,
)
from apps.hiring.models import Candidate, Vacancy  # noqa: F401
from apps.homes.models import StudentHome  # noqa: F401
from apps.hr.models import SalaryRule, StaffAttendance, WorkHours  # noqa: F401
from apps.instalments.models import InstalmentPart, InstalmentPlan  # noqa: F401
from apps.lessons.models import Holiday, Lesson, LessonAttendance  # noqa: F401
from apps.marketing.models import (  # noqa: F401
    Campaign,
    Lead,
    LeadStage,
    LeadStageChange,
    LeadTask,
)
from apps.messaging.models import (  # noqa: F401
    Message,
    MessageRule,
    TelegramAccount,
)
from apps.online.models import OnlinePayment, PaymentProvider  # noqa: F401
from apps.open.models import ApiKey, Webhook, WebhookDelivery  # noqa: F401
from apps.payments.models import LedgerEntry, Payment  # noqa: F401
from apps.room.models import Room  # noqa: F401
from apps.site.models import Site, SitePicture  # noqa: F401
from apps.student.models import Guardian, Student, StudentGuardian  # noqa: F401
from apps.study.models import (  # noqa: F401
    Certificate,
    Exam,
    ExamResult,
    Homework,
    HomeworkMark,
    Material,
)
from apps.users.models import User  # noqa: F401
from apps.work.models import (  # noqa: F401
    KpiGoal,
    Observation,
    StaffDocument,
    StaffLeave,
)
