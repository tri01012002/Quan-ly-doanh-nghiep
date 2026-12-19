"""All ORM models; importing this module registers every table on Base.metadata."""

from spa.models.audit import ConfigChange
from spa.models.booking import Booking, BookingEvent, BookingReservation
from spa.models.calls import Call, CallAccount, CallAgent, CallScript
from spa.models.conversation import ChannelAccount, Conversation, KnowledgeArticle, Message, OutboundMessage
from spa.models.commission import CommissionLine, CommissionPeriod, CommissionRule
from spa.models.catalog import Resource, Service, ServiceResourceRequirement
from spa.models.crm import Customer, CustomerActivity, CustomerMergeRequest
from spa.models.daily_report import DailyReport, ReportLinkCode, ReportRecipient
from spa.models.devices import AttendanceDevice, DevicePunch, DeviceUser
from spa.models.feedback import BookingRating, FeedbackRequest
from spa.models.invoice import Invoice, InvoiceLine, InvoiceSeries, InvoiceSetting
from spa.models.inventory import (
    Expense,
    GoodsReceipt,
    LabOrder,
    Material,
    RecurringExpense,
    ServiceMaterial,
    StockLot,
    StockMovement,
    Supplier,
)
from spa.models.finance import (
    CashClosing,
    DocumentCounter,
    Payment,
    PlanInstallment,
    TreatmentPlan,
    TreatmentPlanItem,
    TreatmentPlanVersion,
    RefundRequest,
)
from spa.models.hr import Attendance, Certification, Employee, EmployeeSkill, LeaveRequest, Shift
from spa.models.org import Branch, Membership, Organization, PeriodLockEvent, RolePermission, ScheduleLock, User
from spa.models.records import BusinessModelConfig, RecordFollowUp, ServiceRecord, ServiceRecordEntry, ServiceRecordFile

__all__ = [
    "BusinessModelConfig",
    "RecordFollowUp",
    "ServiceRecord",
    "ServiceRecordEntry",
    "ServiceRecordFile",
    "OutboundMessage",
    "Message",
    "KnowledgeArticle",
    "Conversation",
    "ChannelAccount",
    "Attendance",
    "BookingRating",
    "FeedbackRequest",
    "LeaveRequest",
    "AttendanceDevice",
    "DevicePunch",
    "DeviceUser",
    "Booking",
    "Call",
    "CallAccount",
    "CallAgent",
    "CallScript",
    "CashClosing",
    "Expense",
    "GoodsReceipt",
    "LabOrder",
    "Material",
    "RecurringExpense",
    "ServiceMaterial",
    "StockLot",
    "StockMovement",
    "Invoice",
    "InvoiceLine",
    "InvoiceSeries",
    "InvoiceSetting",
    "Supplier",
    "DocumentCounter",
    "Payment",
    "PlanInstallment",
    "TreatmentPlan",
    "TreatmentPlanItem",
    "TreatmentPlanVersion",
    "RefundRequest",
    "BookingEvent",
    "BookingReservation",
    "Branch",
    "Certification",
    "CommissionLine",
    "CommissionPeriod",
    "CommissionRule",
    "ConfigChange",
    "Customer",
    "CustomerActivity",
    "CustomerMergeRequest",
    "PeriodLockEvent",
    "DailyReport",
    "ReportLinkCode",
    "ReportRecipient",
    "Employee",
    "EmployeeSkill",
    "Membership",
    "RolePermission",
    "Organization",
    "Resource",
    "ScheduleLock",
    "Service",
    "ServiceResourceRequirement",
    "Shift",
    "User",
]
