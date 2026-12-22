"""All ORM models; importing this module registers every table on Base.metadata."""

from spa.models.accounting import (
    AccountingConnection,
    InvoiceSendAttempt,
    LedgerRecord,
    SyncAttempt,
    SyncItem,
    TaxPeriod,
    TaxPeriodEvent,
)
from spa.models.assignment import CategoryLead, StaffNotification
from spa.models.audit import ConfigChange
from spa.models.booking import Booking, BookingEvent, BookingReservation
from spa.models.calls import Call, CallAccount, CallAgent, CallScript
from spa.models.conversation import ChannelAccount, Conversation, KnowledgeArticle, Message, OutboundMessage
from spa.models.commission import (
    BookingStaff,
    CommissionAdjustment,
    CommissionLine,
    CommissionPayout,
    CommissionPeriod,
    CommissionRule,
)
from spa.models.catalog import Resource, Service, ServiceResourceRequirement
from spa.models.crm import Customer, CustomerActivity, CustomerMergeRequest, CustomerNote, RecordFile, ServiceRecord
from spa.models.customer_app import CustomerAppAccount, CustomerAppSetting, CustomerOtp
from spa.models.daily_report import DailyReport, ReportLinkCode, ReportRecipient
from spa.models.devices import AttendanceDevice, DevicePunch, DeviceUser
from spa.models.feedback import BookingRating, FeedbackRequest
from spa.models.security import LoginAttempt, MfaBackupCode
from spa.models.recall import RecallContact, RecallRule, RecallRuleService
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
from spa.models.hr import (
    Attendance,
    Certification,
    Employee,
    EmployeeSkill,
    LeaveRequest,
    Shift,
    TimesheetAdjustment,
)
from spa.models.payroll import EmployeePay, PayrollAdjustment, PayrollPeriod, PayrollSetting, PayrollSlip
from spa.models.workspace import ChatMember, ChatMessage, ChatRoom, DriveAccess, DriveFile, DriveFolder, PushSubscription
from spa.models.package import ServicePackage, ServicePackageItem

from spa.models.org import Branch, Membership, Organization, PeriodLockEvent, RolePermission, ScheduleLock, User
from spa.models.records import BusinessModelConfig, CareRecord, RecordFollowUp, ServiceRecordEntry, ServiceRecordFile

__all__ = [
    "AccountingConnection",
    "InvoiceSendAttempt",
    "LedgerRecord",
    "SyncAttempt",
    "SyncItem",
    "TaxPeriod",
    "TaxPeriodEvent",
    "ChatMember",
    "ChatMessage",
    "ChatRoom",
    "DriveAccess",
    "DriveFile",
    "DriveFolder",
    "PushSubscription",
    "EmployeePay",
    "PayrollAdjustment",
    "PayrollPeriod",
    "PayrollSetting",
    "PayrollSlip",
    "CategoryLead",
    "StaffNotification",
    "CustomerAppAccount",
    "CustomerAppSetting",
    "CustomerOtp",
    "ServicePackage",
    "ServicePackageItem",
    "LoginAttempt",
    "MfaBackupCode",
    "RecallContact",
    "RecallRule",
    "RecallRuleService",

    "BusinessModelConfig",
    "CareRecord",
    "RecordFollowUp",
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
    "BookingStaff",
    "CommissionLine",
    "CommissionPeriod",
    "CommissionRule",
    "CommissionAdjustment",
    "CommissionPayout",
    "ConfigChange",
    "Customer",
    "CustomerActivity",
    "CustomerMergeRequest",
    "PeriodLockEvent",
    "CustomerNote",
    "RecordFile",
    "ServiceRecord",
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
    "TimesheetAdjustment",
    "User",
]
