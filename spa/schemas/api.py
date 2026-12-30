"""Request and response models for the HTTP API."""

from __future__ import annotations

import json
from datetime import date, datetime

from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---- auth / setup
class BootstrapIn(_In):
    organization_name: str = Field(min_length=1, max_length=200)
    branch_name: str = Field(min_length=1, max_length=200)
    timezone: str = "Asia/Ho_Chi_Minh"
    owner_email: str = Field(min_length=3, max_length=254)
    owner_name: str = Field(min_length=1, max_length=200)
    owner_password: str = Field(min_length=1, max_length=200)


class LoginIn(_In):
    email: str
    password: str


class TokenOut(BaseModel):
    """Either a session (access_token), or step two still needed (mfa_required + mfa_token).

    mfa_setup_required: the token only allows setting up two-step login (required for this role)."""
    access_token: str | None = None
    token_type: str = "bearer"
    mfa_required: bool = False
    mfa_token: str | None = None
    mfa_setup_required: bool = False


class LoginCodeIn(_In):
    code: str = Field(min_length=6, max_length=20)


class PasswordChangeIn(_In):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=1, max_length=200)


class MfaCodeIn(_In):
    code: str = Field(min_length=6, max_length=20)


class MfaDisableIn(_In):
    password: str = Field(min_length=1, max_length=200)
    code: str = Field(min_length=6, max_length=20)


class MfaSetupOut(BaseModel):
    secret: str
    otpauth_uri: str
    qr_svg: str


class BackupCodesOut(BaseModel):
    backup_codes: list[str]
    access_token: str | None = None


class AccountSecurityOut(BaseModel):
    email: str
    full_name: str
    mfa_enabled: bool
    mfa_required: bool
    backup_codes_left: int
    password_changed_at: datetime | None


class MeOut(BaseModel):
    user_id: str
    organization_id: str
    role: str
    branch_id: str | None  # when the account works in exactly one branch
    all_branches: bool = False
    branch_ids: list[str] | None = None  # None: every branch
    profile: str | None = None  # the business role: "manager_spa", "team_lead"… (permission_catalog.PROFILES)
    profile_name: str | None = None
    employee_id: str | None
    permissions: list[str] = []
    mfa_enabled: bool = False
    mfa_setup_required: bool = False  # this sign-in may only set up two-step login
    full_name: str | None = None
    guard: dict = {}  # what the web app does to keep data on the screen: services/guard.py


class UnlockIn(BaseModel):
    password: str = Field(min_length=1, max_length=200)


class BranchIn(_In):
    name: str = Field(min_length=1, max_length=200)
    timezone: str = "Asia/Ho_Chi_Minh"
    address: str | None = None
    phone: str | None = None
    business_models: list[str] | None = None
    opening_hours: dict[str, list[list[str]]] | None = None


class BranchDeleteIn(_In):
    confirm_name: str = Field(min_length=1, max_length=200)
    reason: str | None = Field(default=None, max_length=300)


class BranchUpdate(_In):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    address: str | None = Field(default=None, max_length=500)
    phone: str | None = Field(default=None, max_length=32)
    google_review_url: str | None = Field(default=None, max_length=500)
    email: str | None = Field(default=None, max_length=254)
    # {"0": [["08:00", "20:00"]], ...}: Monday is 0, no pair is closed. null: not entered.
    opening_hours: dict[str, list[list[str]]] | None = None
    company_id: str | None = None
    timezone: str | None = None
    business_models: list[str] | None = None
    is_active: bool | None = None


class OrganizationIn(_In):
    name: str = Field(min_length=1, max_length=200)


class OrganizationOut(_Out):
    id: str
    name: str


class ConfigChangeOut(BaseModel):
    id: str
    created_at: datetime
    branch_id: str | None
    user_id: str | None
    actor_name: str | None
    entity_type: str
    entity_id: str
    entity_label: str
    action: str
    changes: dict


class BranchOut(_Out):
    id: str
    name: str
    timezone: str
    address: str | None
    phone: str | None
    google_review_url: str | None = None
    business_models: str = "dental,aesthetic,therapy"
    is_active: bool
    email: str | None = None
    opening_hours: dict[str, list[list[str]]] | None = None
    company_id: str | None = None
    deleted_at: datetime | None = None
    delete_reason: str | None = None

    @field_validator("opening_hours", mode="before")
    @classmethod
    def _hours(cls, value):
        return json.loads(value) if isinstance(value, str) and value else value or None


class StaffAccountIn(_In):
    email: str
    full_name: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=200)
    role: str
    branch_id: str | None = None
    employee_id: str | None = None
    all_branches: bool = False  # the owner only; without it and without a branch the account sees no branch


class StaffAccountUpdate(_In):
    role: str | None = None
    branch_id: str | None = None
    all_branches: bool | None = None
    employee_id: str | None = None
    active: bool | None = None
    password: str | None = Field(default=None, min_length=1, max_length=200)
    reset_mfa: bool = False  # turn off two-step login (lost phone); ends every session of the account


class StaffAccountOut(BaseModel):
    user_id: str
    email: str
    full_name: str
    role: str
    branch_id: str | None
    all_branches: bool = False
    org_scope: str = "branches"
    access_role: str | None = None
    status: str
    employee_id: str | None
    employee_name: str | None
    mfa_enabled: bool = False


class UserOut(_Out):
    id: str
    email: str
    full_name: str
    is_active: bool


# ---- catalog
class ServiceIn(_In):
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=200)
    category: str = "spa"
    description: str | None = None
    duration_minutes: int = Field(ge=5, le=600)
    buffer_minutes: int = Field(default=0, ge=0, le=120)
    price_vnd: int = Field(default=0, ge=0)
    price_varies: bool = Field(default=False, description="No fixed price: entered with each booking")
    price_note: str | None = Field(default=None, max_length=200, description="Usual range, for staff only")
    vat_rate: str | None = None
    resource_types: list[str] = Field(default_factory=list, description="e.g. ['room'] or ['dental_chair']")
    commission_group: str | None = Field(default=None, max_length=64)


class ServiceUpdate(_In):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    category: str | None = None
    description: str | None = None
    duration_minutes: int | None = Field(default=None, ge=5, le=600)
    buffer_minutes: int | None = Field(default=None, ge=0, le=120)
    price_vnd: int | None = Field(default=None, ge=0)
    price_varies: bool | None = None
    price_note: str | None = Field(default=None, max_length=200)
    vat_rate: str | None = None
    is_active: bool | None = None
    resource_types: list[str] | None = None
    commission_group: str | None = Field(default=None, max_length=64)


class ServiceOut(_Out):
    id: str
    code: str
    name: str
    category: str
    description: str | None
    duration_minutes: int
    buffer_minutes: int
    price_vnd: int
    price_varies: bool = False
    price_note: str | None = None
    vat_rate: str | None = None
    is_active: bool
    resource_types: list[str] = []
    commission_group: str | None = None


class ResourceIn(_In):
    branch_id: str
    name: str = Field(min_length=1, max_length=200)
    resource_type: str = Field(min_length=1, max_length=64, pattern=r"^[a-z0-9_]+$")


class ResourceOut(_Out):
    id: str
    branch_id: str
    name: str
    resource_type: str
    is_active: bool


# ---- employees
class EmployeeIn(_In):
    branch_id: str
    code: str = Field(min_length=1, max_length=32)
    full_name: str = Field(min_length=1, max_length=200)
    phone: str | None = None
    department: str
    job_title: str | None = None
    hired_on: date | None = None
    probation_until: date | None = None
    annual_leave_days: int | None = Field(default=None, ge=0, le=60)  # None: 12
    business_models: list[str] | None = None
    also_branch_ids: list[str] | None = Field(default=None, max_length=50)


class EmployeeUpdate(_In):
    branch_id: str | None = None
    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    phone: str | None = None
    department: str | None = None
    job_title: str | None = None
    hired_on: date | None = None
    probation_until: date | None = None
    annual_leave_days: int | None = Field(default=None, ge=0, le=60)
    business_models: list[str] | None = None
    also_branch_ids: list[str] | None = Field(default=None, max_length=50)
    is_active: bool | None = None


class EmployeeOut(_Out):
    id: str
    branch_id: str
    user_id: str | None
    code: str
    full_name: str
    phone: str | None
    department: str
    job_title: str | None
    hired_on: date | None
    probation_until: date | None = None
    annual_leave_days: int | None = None
    business_models: str | None = None
    also_branch_ids: list[str] = []  # beside branch_id
    is_active: bool


class SkillIn(_In):
    service_id: str
    level: int = Field(default=1, ge=1, le=3)


class SkillOut(_Out):
    service_id: str
    level: int


class CertificationIn(_In):
    name: str = Field(min_length=1, max_length=200)
    number: str | None = None
    issued_on: date | None = None
    expires_on: date | None = None


class CertificationOut(_Out):
    id: str
    employee_id: str
    name: str
    number: str | None
    issued_on: date | None
    expires_on: date | None


class ExpiringCertificationOut(CertificationOut):
    employee_name: str


# ---- customers
class CustomerIn(_In):
    full_name: str = Field(min_length=1, max_length=200)
    phone: str
    email: str | None = None
    gender: str | None = None
    date_of_birth: date | None = None
    address: str | None = Field(default=None, max_length=300)
    code: str | None = Field(default=None, max_length=32)
    source: str = "other"
    marketing_consent: bool = False
    notes: str | None = None
    lead_status: str = "new"
    tier: str = "normal"
    interest: str | None = Field(default=None, max_length=200)
    assigned_user_id: str | None = None
    branch_id: str | None = None
    next_follow_up_on: date | None = None
    country: str | None = Field(default=None, max_length=2)
    language: str | None = Field(default=None, max_length=5)
    timezone: str | None = Field(default=None, max_length=64)


class CustomerUpdate(_In):
    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    phone: str | None = None
    email: str | None = None
    gender: str | None = None
    date_of_birth: date | None = None
    address: str | None = Field(default=None, max_length=300)
    code: str | None = Field(default=None, max_length=32)
    source: str | None = None
    marketing_consent: bool | None = None
    do_not_contact: bool | None = None
    notes: str | None = None
    lead_status: str | None = None
    tier: str | None = None
    interest: str | None = Field(default=None, max_length=200)
    assigned_user_id: str | None = None
    branch_id: str | None = None
    next_follow_up_on: date | None = None
    country: str | None = Field(default=None, max_length=2)
    language: str | None = Field(default=None, max_length=5)
    timezone: str | None = Field(default=None, max_length=64)


class CustomerOut(_Out):
    id: str
    code: str | None = None
    full_name: str
    phone: str
    email: str | None
    gender: str | None
    date_of_birth: date | None
    address: str | None = None
    source: str
    marketing_consent: bool
    do_not_contact: bool
    consent_updated_at: datetime | None
    notes: str | None
    created_at: datetime
    lead_status: str = "new"
    tier: str = "normal"
    interest: str | None = None
    assigned_user_id: str | None = None
    assigned_name: str | None = None
    my_work: dict | None = None  # the asker's own latest visit with this customer: service, at, status
    branch_id: str | None = None
    branch_name: str | None = None
    next_follow_up_on: date | None = None
    last_activity_at: datetime | None = None
    contact_hidden: bool = False
    hidden: bool = False
    country: str | None = None
    language: str | None = None
    timezone: str | None = None
    campaign: str | None = None
    merged_into_id: str | None = None
    collaborator_id: str | None = None
    collaborator_code: str | None = None
    collaborator_name: str | None = None
    referrer_employee_id: str | None = None
    referrer_code: str | None = None
    referrer_name: str | None = None


class CustomerNoteIn(_In):
    kind: str = "note"
    body: str = Field(min_length=1, max_length=4000)
    lead_status: str | None = None
    next_follow_up_on: date | None = None


class CustomerActivityOut(BaseModel):
    id: str
    kind: str
    body: str
    actor_name: str | None
    created_at: datetime
    edited_at: datetime | None = None
    can_edit: bool = False


class CustomerNoteEditIn(_In):
    body: str = Field(min_length=1, max_length=4000)


class PermissionChange(_In):
    permission: str
    role: str
    allowed: bool


class ScopeChange(_In):
    role: str
    resource: str
    action: str = ""
    scope: str | None  # None: back to the default
    branch_ids: list[str] | None = None


class PermissionsSaveIn(_In):
    changes: list[PermissionChange] = []
    scopes: list[ScopeChange] = []
    reason: str | None = Field(default=None, max_length=500)


class PermissionsResetIn(_In):
    role: str | None = None
    reason: str | None = Field(default=None, max_length=500)


class RoleIn(_In):
    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=300)
    base_role: str | None = None
    copy_from: str | None = None


class RoleUpdate(_In):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=300)
    is_active: bool | None = None


class AccountScope(_In):
    resource: str
    action: str = ""
    scope: str | None
    branch_ids: list[str] | None = None


class AccountExceptionIn(_In):
    permission: str
    allowed: bool | None  # None: what the role says


class AccountAccessIn(_In):
    reason: str = Field(min_length=3, max_length=500)
    access_role: str | None = None  # "": found from the branch and the team
    org_scope: str | None = Field(default=None, pattern="^(all|company|brand|branches)$")
    scope_ref: str | None = Field(default=None, max_length=100)
    branch_ids: list[str] | None = None
    exceptions: list[AccountExceptionIn] = []
    scopes: list[AccountScope] = []


class TeamIn(_In):
    branch_id: str
    name: str = Field(min_length=1, max_length=100)


class TeamUpdate(_In):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    is_active: bool | None = None
    lead_employee_id: str | None = None
    member_ids: list[str] | None = None


class CustomerServiceIn(_In):
    customer_id: str
    service_id: str
    branch_id: str | None = None
    quantity: int = Field(default=1, ge=1, le=100)
    employee_id: str | None = None
    description: str | None = Field(default=None, max_length=200)
    work_note: str | None = Field(default=None, max_length=4000)


class CustomerServiceUpdate(_In):
    service_id: str | None = None
    quantity: int | None = Field(default=None, ge=1, le=100)
    employee_id: str | None = None
    description: str | None = Field(default=None, max_length=200)
    work_note: str | None = Field(default=None, max_length=4000)
    result_note: str | None = Field(default=None, max_length=4000)
    started: bool | None = None


class CustomerServiceDone(_In):
    work_note: str | None = Field(default=None, max_length=4000)
    result_note: str | None = Field(default=None, max_length=4000)


# ---- shifts / attendance
class ShiftIn(_In):
    employee_id: str
    branch_id: str | None = None  # the employee's own when left out
    start_at: AwareDatetime
    end_at: AwareDatetime
    note: str | None = None


class ShiftBatchIn(_In):
    shifts: list[ShiftIn] = Field(min_length=1, max_length=500)


class ShiftOut(_Out):
    id: str
    branch_id: str
    employee_id: str
    start_at: datetime
    end_at: datetime
    status: str
    note: str | None


class AttendanceIn(_In):
    employee_id: str | None = Field(default=None, description="Omit to check yourself in")
    # "device" is only ever set by a time clock itself (/iclock), never claimed through this endpoint.
    method: str = Field(default="app", pattern="^(app|manual)$")
    at: AwareDatetime | None = Field(default=None, description="Managers only: record a past time")
    note: str | None = None


class AttendanceOut(_Out):
    id: str
    employee_id: str
    shift_id: str | None
    check_in_at: datetime
    check_out_at: datetime | None
    method: str
    late_minutes: int
    early_leave_minutes: int
    note: str | None


# ---- bookings
class HelperIn(_In):
    employee_id: str
    role: Literal["performer", "assistant"] = "performer"


class BookingIn(_In):
    branch_id: str
    customer_id: str
    service_id: str
    start_at: AwareDatetime
    employee_id: str | None = Field(default=None, description="Omit to let the engine pick the least-booked qualified employee")
    hold: bool = Field(default=False, description="Reserve for a few minutes until confirmed (AI agents, phone sales)")
    channel: str = "other"
    sales_employee_id: str | None = None
    note: str | None = None
    back_to_back: bool = Field(default=False, description="Accept no cleaning time before / after this visit (front desk)")
    helpers: list[HelperIn] = Field(default_factory=list, max_length=8, description="Who else works on it: other doctors or technicians, assistants. Needs employee_id")
    price_vnd: int | None = Field(default=None, ge=0, description="Only for a service without a fixed price")
    idempotency_key: str = Field(min_length=8, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")


class RescheduleIn(_In):
    expected_version: int = Field(ge=1)
    start_at: AwareDatetime
    employee_id: str | None = None
    branch_id: str | None = None
    reason: str | None = Field(default=None, max_length=500)


class PriceIn(_In):
    price_vnd: int = Field(ge=0)


class VersionIn(_In):
    expected_version: int | None = Field(default=None, ge=1)


class CancelIn(VersionIn):
    reason: str | None = Field(default=None, max_length=500)


class BookingOut(_Out):
    id: str
    branch_id: str
    customer_id: str
    service_id: str
    employee_id: str
    start_at: datetime
    end_at: datetime
    status: str
    hold_expires_at: datetime | None
    channel: str
    sales_employee_id: str | None
    assistant_employee_id: str | None = None
    price_vnd: int
    charged_vnd: int | None
    version: int
    note: str | None
    cancel_reason: str | None
    needs_assignment: bool = False
    accepted_at: datetime | None = None
    created_at: datetime


class SlotEmployee(BaseModel):
    id: str
    full_name: str


class SlotOut(BaseModel):
    start_at: datetime
    end_at: datetime
    employees: list[SlotEmployee]


# ---- commission

class CompleteIn(_In):
    # What the customer actually paid, if not the list price (discounts, add-ons).
    charged_vnd: int | None = Field(default=None, ge=0)
    # Assistant and customer care / collaborator credited (commission); left out: unchanged.
    assistant_employee_id: str | None = None
    sales_employee_id: str | None = None
    # A session of the customer's package / plan line used up by this visit (sets the amount).
    plan_item_id: str | None = None


class BookingPeopleIn(_In):
    assistant_employee_id: str | None = None
    sales_employee_id: str | None = None


class ChargedIn(_In):
    charged_vnd: int = Field(ge=0)


class RecordServiceIn(_In):
    """A service already done, recorded after the fact (Excel KT-003): service, price, discount, who did it."""
    branch_id: str
    customer_id: str
    employee_id: str  # who did it (the performer)
    service_id: str | None = None  # left out with plan_item_id: the line's service
    done_at: datetime | None = None  # left out: now
    price_vnd: int | None = Field(default=None, ge=0)  # only for a service without a fixed price
    discount_vnd: int = Field(default=0, ge=0)
    plan_item_id: str | None = None  # the plan / quote line done in this visit (its price and discount apply)
    note: str | None = Field(default=None, max_length=2000)
    idempotency_key: str | None = Field(default=None, max_length=128)
    # Who took part, recorded with the visit in one go: tư vấn, thực hiện, giới thiệu, phụ tá, CTV; one person may be
    # in several roles, several people share a role. Left out: the performer above, the customer's referrer and CTV.
    staff: list[StaffMemberIn] | None = Field(default=None, max_length=30)


class CommissionTierIn(_In):
    from_vnd: int = Field(ge=0)  # this tier applies from this total in the month
    percent: float = Field(ge=0, le=100)


class CommissionRuleIn(_In):
    role: Literal["performer", "assistant", "seller", "referrer", "collaborator"]
    kind: Literal["percent", "fixed", "tiered"]
    service_id: str | None = None
    service_group: str | None = Field(default=None, max_length=64)  # a commission group instead of one service
    employee_id: str | None = None
    staff_status: Literal["probation", "official"] | None = None  # only staff on probation / official staff
    department: str | None = Field(default=None, max_length=32)  # only one job title (doctor, technician ...)
    base: Literal["revenue", "margin"] = "revenue"  # percent of the revenue, or of the revenue less cost
    percent: float | None = Field(default=None, ge=0, le=100)
    amount_vnd: int | None = Field(default=None, ge=0)
    tiers: list[CommissionTierIn] | None = Field(default=None, max_length=20)
    effective_from: date | None = None  # applies to services from this day; none: from always


class CollaboratorRateIn(_In):
    """A CTV rate: for every CTV (no employee) or one CTV; every service, one service or a commission group."""
    kind: Literal["percent", "fixed", "tiered"]
    employee_id: str | None = None
    service_id: str | None = None
    service_group: str | None = Field(default=None, max_length=64)
    base: Literal["revenue", "margin"] = "revenue"
    percent: float | None = Field(default=None, ge=0, le=100)
    amount_vnd: int | None = Field(default=None, ge=0)
    tiers: list[CommissionTierIn] | None = Field(default=None, max_length=20)
    effective_from: date | None = None


class CommissionTierOut(BaseModel):
    from_vnd: int
    percent: float


class CommissionRuleOut(BaseModel):
    id: str
    role: str
    service_id: str | None
    employee_id: str | None
    service_group: str | None = None
    staff_status: str | None = None
    department: str | None = None
    department_label: str | None = None
    kind: str
    percent: float | None
    amount_vnd: int | None
    base: str = "revenue"
    tiers: list[CommissionTierOut] | None = None
    updated_at: datetime
    effective_from: date | None = None
    role_label: str | None = None


class CommissionSettingsIn(_In):
    basis: Literal["paid", "charged"]


class CommissionGroupIn(_In):
    commission_group: str | None = Field(default=None, max_length=64)


class CommissionMonthIn(_In):
    branch_id: str
    month: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    reason: str | None = Field(default=None, max_length=500)  # reopening, sending back: why; approving: a note


class CommissionPayoutIn(_In):
    branch_id: str
    month: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    employee_id: str
    amount_vnd: int = Field(gt=0, le=10_000_000_000)
    method: Literal["salary", "cash", "bank_transfer"]
    paid_on: date | None = None
    reference: str | None = Field(default=None, max_length=100)
    note: str | None = Field(default=None, max_length=500)


class VoidIn(_In):
    reason: str = Field(min_length=1, max_length=300)


class CommissionAdjustmentIn(_In):
    branch_id: str
    month: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    employee_id: str
    amount_vnd: int = Field(ge=-10_000_000_000, le=10_000_000_000)  # plus or minus
    role: Literal["performer", "assistant", "seller", "referrer", "collaborator"] | None = None
    reason: str = Field(min_length=1, max_length=500)


class TimesheetDayIn(_In):
    branch_id: str
    employee_id: str
    day: date
    code: Literal["work", "half", "absent", "annual", "personal", "sick", "unpaid", "holiday"] | None = None
    reason: str = Field(min_length=1, max_length=500)


# ---- daily report

class DailyReportSettingsIn(_In):
    enabled: bool | None = None
    time: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")


# ---- call centre

class CallAccountIn(_In):
    branch_id: str
    provider: Literal["stringee", "generic"]
    display_name: str = Field(min_length=1, max_length=200)
    signing_secret: str | None = Field(default=None, max_length=500)
    api_key_sid: str | None = Field(default=None, max_length=128)
    api_key_secret: str | None = Field(default=None, max_length=500)
    recording_url_prefix: str | None = Field(default=None, max_length=300)
    recording_retention_days: int = Field(default=90, ge=1, le=3650)
    scoring_enabled: bool = True


class CallAccountUpdate(_In):
    display_name: str | None = Field(default=None, min_length=1, max_length=200)
    signing_secret: str | None = Field(default=None, max_length=500)
    api_key_sid: str | None = Field(default=None, max_length=128)
    api_key_secret: str | None = Field(default=None, max_length=500)
    recording_url_prefix: str | None = Field(default=None, max_length=300)
    recording_retention_days: int | None = Field(default=None, ge=1, le=3650)
    scoring_enabled: bool | None = None
    is_active: bool | None = None


class CallAgentIn(_In):
    agent_ref: str = Field(min_length=1, max_length=128)
    employee_id: str


class CallScriptIn(_In):
    criteria: list[dict] = Field(min_length=1, max_length=15)
    min_talk_seconds: int = Field(ge=0, le=600)


# ---- time clocks

class AttendanceDeviceIn(_In):
    branch_id: str
    serial_number: str = Field(min_length=4, max_length=64)
    display_name: str = Field(min_length=1, max_length=200)
    allowed_ips: str | None = Field(default=None, max_length=500)


class AttendanceDeviceUpdate(_In):
    display_name: str | None = Field(default=None, min_length=1, max_length=200)
    allowed_ips: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None


class DeviceUserIn(_In):
    pin: str = Field(min_length=1, max_length=32)
    employee_id: str


class LeaveIn(_In):
    employee_id: str | None = None  # managers file for someone else; staff leave it empty
    leave_type: str = Field(pattern="^(annual|sick|personal|unpaid)$")
    start_day: date
    end_day: date
    reason: str | None = Field(default=None, max_length=1000)
    day_part: str | None = Field(default=None, pattern="^(am|pm)$")  # the half of a single day taken off
    draft: bool = False


class LeaveUpdate(_In):
    leave_type: str | None = Field(default=None, pattern="^(annual|sick|personal|unpaid)$")
    start_day: date | None = None
    end_day: date | None = None
    day_part: str | None = Field(default=None, pattern="^(am|pm)$")
    reason: str | None = Field(default=None, max_length=1000)


class LeaveAdjustIn(LeaveUpdate):
    note: str = Field(min_length=1, max_length=1000)


class LeavePolicyIn(_In):
    independent_approval: bool


class LeaveDecision(_In):
    note: str | None = Field(default=None, max_length=1000)


class FeedbackRatingIn(_In):
    id: str
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=1000)


class FeedbackIn(_In):
    ratings: list[FeedbackRatingIn] = Field(min_length=1, max_length=20)


class FollowUpIn(_In):
    note: str | None = Field(default=None, max_length=1000)


# ---------------------------------------------------------------- finance (phase 1: money in)


class PlanItemIn(_In):
    service_id: str
    quantity: int = Field(default=1, ge=1, le=100)
    unit_price_vnd: int | None = Field(default=None, ge=0, le=10_000_000_000)
    discount_vnd: int = Field(default=0, ge=0, le=10_000_000_000)
    tooth: str | None = Field(default=None, max_length=64)
    description: str | None = Field(default=None, max_length=200)


class PlanItemUpdate(_In):
    quantity: int | None = Field(default=None, ge=1, le=100)
    unit_price_vnd: int | None = Field(default=None, ge=0, le=10_000_000_000)
    discount_vnd: int | None = Field(default=None, ge=0, le=10_000_000_000)
    tooth: str | None = Field(default=None, max_length=64)
    description: str | None = Field(default=None, max_length=200)


class PlanIn(_In):
    branch_id: str
    customer_id: str
    title: str = Field(min_length=1, max_length=200)
    doctor_employee_id: str | None = None
    assistant_employee_id: str | None = None
    sales_by_stage: bool = False
    note: str | None = Field(default=None, max_length=2000)
    items: list[PlanItemIn] = Field(min_length=1, max_length=50)


class PlanUpdate(_In):
    title: str | None = Field(default=None, max_length=200)
    doctor_employee_id: str | None = None
    assistant_employee_id: str | None = None
    sales_by_stage: bool | None = None
    note: str | None = Field(default=None, max_length=2000)
    expires_on: date | None = None


class PackageItemIn(_In):
    service_id: str
    sessions: int = Field(ge=1, le=50)


class PackageIn(_In):
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    price_vnd: int = Field(ge=0, le=10_000_000_000)
    valid_days: int | None = Field(default=None, ge=1, le=3650)
    items: list[PackageItemIn] = Field(min_length=1, max_length=10)


class PackageUpdate(_In):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    price_vnd: int | None = Field(default=None, ge=0, le=10_000_000_000)
    valid_days: int | None = Field(default=None, ge=1, le=3650)
    is_active: bool | None = None
    items: list[PackageItemIn] | None = Field(default=None, min_length=1, max_length=10)


class PackageSaleIn(_In):
    branch_id: str
    customer_id: str
    package_id: str
    price_vnd: int | None = Field(default=None, ge=0, le=10_000_000_000, description="Agreed price, if not the list price")
    note: str | None = Field(default=None, max_length=2000)


class PlanCancel(_In):
    reason: str | None = Field(default=None, max_length=500)


class ItemDone(_In):
    booking_id: str | None = None
    employee_id: str | None = None
    # {material_id: lot_id}: the implant / lot actually used.
    lots: dict[str, str] | None = None


class InstallmentIn(_In):
    due_day: date
    amount_vnd: int = Field(gt=0, le=10_000_000_000)
    note: str | None = Field(default=None, max_length=200)


class InstallmentsIn(_In):
    installments: list[InstallmentIn] = Field(max_length=60)


class PaymentIn(_In):
    branch_id: str
    customer_id: str
    amount_vnd: int = Field(gt=0, le=10_000_000_000)
    method: str = Field(pattern="^(cash|bank_transfer|card|ewallet)$")
    kind: str = Field(default="payment", pattern="^(payment|refund)$")
    # None: worked out (service when it pays what is owed, deposit for a service not done, advance otherwise).
    purpose: str | None = Field(default=None, pattern="^(service|deposit|advance)$")
    plan_id: str | None = None
    booking_id: str | None = None
    reference: str | None = Field(default=None, max_length=100)
    note: str | None = Field(default=None, max_length=500)
    # The same amount was just taken from this customer: say yes to take it again (not a double click).
    allow_duplicate: bool = False


class VoidIn(_In):
    reason: str | None = Field(default=None, max_length=500)


class QuoteSend(_In):
    valid_until: date | None = None


class RefundRequestIn(_In):
    branch_id: str
    customer_id: str
    amount_vnd: int = Field(gt=0, le=10_000_000_000)
    method: str = Field(pattern="^(cash|bank_transfer|card|ewallet)$")
    reason: str | None = Field(default=None, max_length=500)
    plan_id: str | None = None
    booking_id: str | None = None  # the service given back for: its commission is reduced
    reference: str | None = Field(default=None, max_length=100)


class DecisionIn(_In):
    note: str | None = Field(default=None, max_length=500)


class ClosingIn(_In):
    branch_id: str
    counted_cash_vnd: int = Field(ge=0, le=10_000_000_000)
    kept_cash_vnd: int = Field(default=0, ge=0, le=10_000_000_000)
    payment_count: int = Field(ge=0)
    expense_count: int | None = Field(default=None, ge=0)
    note: str | None = Field(default=None, max_length=500)


# ------------------------------------------------------------------ phase 2: money and goods out

_METHOD = "^(cash|bank_transfer|card|ewallet)$"
_CATEGORY = "^(rent|salary|utilities|marketing|supplies|equipment|maintenance|tax|bank_fee|supplier|other)$"
_QTY = Field(gt=0, le=1_000_000_000)


class SupplierIn(_In):
    name: str = Field(min_length=1, max_length=200)
    kind: str = Field(default="material", pattern="^(material|lab|other)$")
    phone: str | None = Field(default=None, max_length=32)
    tax_code: str | None = Field(default=None, max_length=20)
    address: str | None = Field(default=None, max_length=500)
    note: str | None = Field(default=None, max_length=500)


class SupplierUpdate(_In):
    name: str | None = Field(default=None, max_length=200)
    kind: str | None = Field(default=None, pattern="^(material|lab|other)$")
    phone: str | None = Field(default=None, max_length=32)
    tax_code: str | None = Field(default=None, max_length=20)
    address: str | None = Field(default=None, max_length=500)
    note: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None


class ExpenseIn(_In):
    branch_id: str
    category: str = Field(pattern=_CATEGORY)
    description: str = Field(min_length=1, max_length=500)
    amount_vnd: int = Field(gt=0, le=10_000_000_000)
    method: str = Field(pattern=_METHOD)
    supplier_id: str | None = None
    recurring_id: str | None = None
    period: str | None = Field(default=None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    paid_on: date | None = None
    reference: str | None = Field(default=None, max_length=100)
    vat_vnd: int = Field(default=0, ge=0)
    # A salary voucher for a month whose payroll expense is already recorded: say so on purpose.
    confirm_duplicate: bool = False


class RecurringIn(_In):
    branch_id: str
    name: str = Field(min_length=1, max_length=200)
    category: str = Field(pattern=_CATEGORY)
    amount_vnd: int = Field(gt=0, le=10_000_000_000)
    day_of_month: int = Field(ge=1, le=28)
    method: str = Field(default="bank_transfer", pattern=_METHOD)
    supplier_id: str | None = None


class RecurringUpdate(_In):
    name: str | None = Field(default=None, max_length=200)
    amount_vnd: int | None = Field(default=None, gt=0, le=10_000_000_000)
    day_of_month: int | None = Field(default=None, ge=1, le=28)
    method: str | None = Field(default=None, pattern=_METHOD)
    is_active: bool | None = None


class MaterialIn(_In):
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=200)
    unit: str = Field(min_length=1, max_length=32)
    category: str = Field(default="consumable", pattern="^(consumable|drug|implant|orthodontic|prosthetic|other)$")
    track_lots: bool = False
    min_stock: float = Field(default=0, ge=0, le=1_000_000_000)


class MaterialUpdate(_In):
    name: str | None = Field(default=None, max_length=200)
    unit: str | None = Field(default=None, max_length=32)
    category: str | None = Field(default=None, pattern="^(consumable|drug|implant|orthodontic|prosthetic|other)$")
    track_lots: bool | None = None
    min_stock: float | None = Field(default=None, ge=0, le=1_000_000_000)
    is_active: bool | None = None


class NormIn(_In):
    material_id: str
    quantity: float = _QTY


class NormsIn(_In):
    materials: list[NormIn] = Field(max_length=50)


class ReceiptLineIn(_In):
    material_id: str
    quantity: float = _QTY
    unit_cost_vnd: int = Field(ge=0, le=10_000_000_000)
    lot_no: str | None = Field(default=None, max_length=64)
    expiry_day: date | None = None


class GoodsReceiptIn(_In):
    branch_id: str
    supplier_id: str
    invoice_no: str | None = Field(default=None, max_length=64)
    note: str | None = Field(default=None, max_length=500)
    vat_vnd: int = Field(default=0, ge=0)
    lines: list[ReceiptLineIn] = Field(min_length=1, max_length=100)


class UseIn(_In):
    branch_id: str
    material_id: str
    quantity: float = _QTY
    lot_id: str | None = None
    customer_id: str | None = None
    note: str | None = Field(default=None, max_length=500)


class CountIn(_In):
    branch_id: str
    material_id: str
    counted: float = Field(ge=0, le=1_000_000_000)
    note: str | None = Field(default=None, max_length=500)


class WriteOffIn(_In):
    lot_id: str
    quantity: float = _QTY
    reason: str = Field(pattern="^(damaged|expired|lost|other)$")
    note: str | None = Field(default=None, max_length=500)


class LabOrderIn(_In):
    branch_id: str
    supplier_id: str
    customer_id: str
    description: str = Field(min_length=1, max_length=200)
    due_day: date
    cost_vnd: int = Field(default=0, ge=0, le=10_000_000_000)
    tooth: str | None = Field(default=None, max_length=64)
    shade: str | None = Field(default=None, max_length=32)
    plan_item_id: str | None = None
    doctor_employee_id: str | None = None
    note: str | None = Field(default=None, max_length=500)


class LabReceiveIn(_In):
    cost_vnd: int | None = Field(default=None, ge=0, le=10_000_000_000)


class LabRemakeIn(_In):
    reason: str = Field(min_length=1, max_length=500)
    due_day: date
    cost_vnd: int = Field(default=0, ge=0, le=10_000_000_000)


# ------------------------------------------------------------------ e-invoices and tax

_RATE = r"^(KCT|KKKNT|0|5|8|10)$"


class InvoiceSettingsIn(_In):
    legal_name: str | None = Field(default=None, max_length=400)
    tax_code: str | None = Field(default=None, max_length=14)
    address: str | None = Field(default=None, max_length=400)
    phone: str | None = Field(default=None, max_length=32)
    email: str | None = Field(default=None, max_length=200)
    bank_account: str | None = Field(default=None, max_length=64)
    bank_name: str | None = Field(default=None, max_length=200)
    series_letters: str | None = Field(default=None, max_length=2)
    prices_include_vat: bool | None = None
    vat_dental: str | None = Field(default=None, pattern=_RATE)
    vat_spa: str | None = Field(default=None, pattern=_RATE)
    vat_aesthetic: str | None = Field(default=None, pattern=_RATE)
    vat_other: str | None = Field(default=None, pattern=_RATE)
    cit_rate: int | None = Field(default=None, ge=0, le=50)
    gateway: str | None = Field(default=None, pattern=r"^(manual|demo|sandbox|api)$")
    start_day: date | None = None
    api_url: str | None = Field(default=None, max_length=300)
    api_token: str | None = Field(default=None, max_length=2000)
    auto_issue: str | None = Field(default=None, pattern=r"^(off|paid|completed)$")
    auto_summary: bool | None = None
    auto_summary_time: str | None = Field(default=None, max_length=5)


class InvoiceProfileIn(_In):
    buyer_name: str | None = Field(default=None, max_length=200)
    buyer_company: str | None = Field(default=None, max_length=400)
    buyer_tax_code: str | None = Field(default=None, max_length=14)
    buyer_address: str | None = Field(default=None, max_length=400)
    buyer_email: str | None = Field(default=None, max_length=200)
    auto_invoice: bool = True


class CertificateIn(_In):
    p12_base64: str = Field(min_length=10, max_length=200_000)
    password: str | None = Field(default=None, max_length=200)


class _BuyerIn(_In):
    buyer_name: str | None = Field(default=None, max_length=200)
    buyer_company: str | None = Field(default=None, max_length=400)
    buyer_tax_code: str | None = Field(default=None, max_length=14)
    buyer_id_number: str | None = Field(default=None, max_length=12)
    buyer_address: str | None = Field(default=None, max_length=400)
    buyer_email: str | None = Field(default=None, max_length=200)
    buyer_phone: str | None = Field(default=None, max_length=32)
    payment_method: str | None = Field(default=None, max_length=32)
    note: str | None = Field(default=None, max_length=500)


class InvoiceIn(_BuyerIn):
    branch_id: str
    customer_id: str
    work_keys: list[str] = Field(min_length=1, max_length=200)


class DaySummaryIn(_In):
    branch_id: str
    day: date


class InvoiceUpdate(_BuyerIn):
    remove_lines: list[str] | None = None
    line_amounts: dict[str, int] | None = None


class CorrectionIn(_In):
    reason: str = Field(min_length=1, max_length=500)
    agreement_note: str | None = Field(default=None, max_length=500)


class AdjustLineIn(_In):
    name: str = Field(min_length=1, max_length=400)
    amount_vnd: int = Field(ge=-10_000_000_000, le=10_000_000_000)
    vat_rate: str = Field(default="KCT", pattern=_RATE)


class AdjustmentIn(CorrectionIn):
    lines: list[AdjustLineIn] = Field(min_length=1, max_length=50)


class AuthorityIn(_In):
    code: str | None = Field(default=None, max_length=64)
    rejected_reason: str | None = Field(default=None, max_length=500)


class RecordIn(_In):
    customer_id: str
    branch_id: str
    title: str | None = Field(default=None, max_length=200)
    model: str | None = Field(default=None, pattern="^(dental|aesthetic|therapy)$")
    booking_id: str | None = None
    plan_id: str | None = None
    owner_employee_id: str | None = None
    fields: dict | None = None


class RecordUpdate(_In):
    title: str | None = Field(default=None, max_length=200)
    status: str | None = Field(default=None, pattern="^(open|in_treatment|follow_up|closed)$")
    owner_employee_id: str | None = None
    transfer_note: str | None = Field(default=None, max_length=500)
    fields: dict | None = None


class EntryIn(_In):
    kind: str = Field(pattern="^(visit|note)$")
    body: str | None = Field(default=None, max_length=4000)
    booking_id: str | None = None


class FollowUpIn(_In):
    due_on: date
    note: str | None = Field(default=None, max_length=500)
    remind: bool = True


class FollowUpUpdate(_In):
    due_on: date | None = None
    note: str | None = Field(default=None, max_length=500)
    status: str | None = Field(default=None, pattern="^(scheduled|paused|done|cancelled)$")
    remind: bool | None = None


class FileRemoveIn(_In):
    reason: str | None = Field(default=None, max_length=500)


class ModelFieldsIn(_In):
    fields: list[dict]


class MergeRequestIn(_In):
    keep_id: str
    merge_id: str
    reason: str | None = Field(default=None, max_length=500)


class ReasonIn(_In):
    reason: str | None = Field(default=None, max_length=500)


class LeadIn(_In):
    full_name: str | None = Field(default=None, max_length=200)
    source: str | None = None
    interest: str | None = Field(default=None, max_length=200)
    note: str | None = Field(default=None, max_length=500)


class PeriodLockIn(_In):
    locked_through: date | None = None
    reason: str | None = Field(default=None, max_length=500)
class RecallRuleIn(_In):
    name: str = Field(min_length=1, max_length=200)
    interval_days: int = Field(default=180, ge=7, le=1095)
    service_ids: list[str] = Field(min_length=1, max_length=50)
    suggest_service_id: str | None = None
    auto_send: bool = False
    days_before: int = Field(default=7, ge=0, le=60)
    follow_up_days: int = Field(default=14, ge=0, le=90)


class RecallRuleUpdate(_In):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    interval_days: int | None = Field(default=None, ge=7, le=1095)
    service_ids: list[str] | None = Field(default=None, min_length=1, max_length=50)
    suggest_service_id: str | None = None
    auto_send: bool | None = None
    days_before: int | None = Field(default=None, ge=0, le=60)
    follow_up_days: int | None = Field(default=None, ge=0, le=90)
    is_active: bool | None = None


class RecallTargetIn(_In):
    customer_id: str
    rule_id: str


class RecallContactIn(RecallTargetIn):
    method: str = Field(pattern=r"^(call|desk)$")
    result: str = Field(max_length=16)
    note: str | None = Field(default=None, max_length=500)
    call_back_day: date | None = None


class AccountingConnectionIn(_In):
    enabled: bool | None = None
    start_day: date | None = None
    simulate_outage: bool | None = None


class MappingRow(_In):
    source: str = Field(max_length=40)
    target: str = Field(max_length=40)
    required: bool = False


class AccountingMappingIn(_In):
    mapping: dict[str, list[MappingRow]]


class SandboxEditIn(_In):
    field: str = Field(max_length=40)
    value: int | str | None = None


class TaxReopenIn(_In):
    reason: str | None = Field(default=None, max_length=500)


class StaffMemberIn(_In):
    role: Literal["performer", "assistant", "seller", "referrer", "collaborator"]
    employee_id: str
    share: float | None = Field(default=None, gt=0, le=10000)  # percent, or parts (2 and 1)


class BookingStaffIn(_In):
    staff: list[StaffMemberIn] = Field(max_length=30)


class CollaboratorIn(_In):
    code: str | None = Field(default=None, max_length=32)


class CollaboratorCreateIn(_In):
    branch_id: str
    full_name: str = Field(min_length=2, max_length=200)
    phone: str | None = Field(default=None, max_length=20)
    code: str | None = Field(default=None, max_length=32)  # left out: the next CTV001, CTV002…
    job_title: str | None = Field(default=None, max_length=100)


class CollaboratorUpdateIn(_In):
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    phone: str | None = Field(default=None, max_length=20)
    code: str | None = Field(default=None, max_length=32)
    job_title: str | None = Field(default=None, max_length=100)


class CollaboratorActiveIn(_In):
    active: bool
    reason: str | None = Field(default=None, max_length=300)


class ReferrerIn(_In):
    employee_id: str | None = Field(default=None, max_length=36)
