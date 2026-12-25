"""Setup, login, branches and staff accounts."""

from __future__ import annotations

from fastapi import APIRouter, Request, status

from spa.api.deps import ContextDep, MfaUserDep, SessionDep, SetupContextDep, client_ip
from spa.errors import Forbidden
from spa.models import User
from spa.schemas.api import (
    AccountSecurityOut,
    BackupCodesOut,
    LoginCodeIn,
    MfaCodeIn,
    MfaDisableIn,
    MfaSetupOut,
    PasswordChangeIn,
    BootstrapIn,
    BranchDeleteIn,
    BranchIn,
    BranchOut,
    BranchUpdate,
    LoginIn,
    MeOut,
    OrganizationIn,
    OrganizationOut,
    PermissionChange,
    StaffAccountIn,
    StaffAccountOut,
    StaffAccountUpdate,
    TokenOut,
    UserOut,
)
from spa.services import permissions, setup, signin
from spa.tenancy import TenantContext

router = APIRouter(tags=["auth & setup"])


@router.post("/setup/bootstrap", status_code=status.HTTP_201_CREATED)
def bootstrap(body: BootstrapIn, session: SessionDep) -> dict:
    """First run only: create the organization, first branch and owner account."""
    return setup.bootstrap(session, **body.model_dump())


def _agent(request: Request) -> str | None:
    return request.headers.get("user-agent")


@router.post("/auth/login", response_model=TokenOut)
def login(body: LoginIn, session: SessionDep, request: Request) -> TokenOut:
    """Step one. Locked for LOGIN_LOCK_MINUTES (429 too_many_attempts) after repeated failures.

    With two-step login on, returns ``mfa_required`` and a 5-minute ``mfa_token`` for /auth/login/code."""
    return TokenOut(**signin.login(session, body.email, body.password, ip=client_ip(request),
                                   user_agent=_agent(request)))


@router.post("/auth/login/code", response_model=TokenOut)
def login_code(body: LoginCodeIn, session: SessionDep, user: MfaUserDep, request: Request) -> TokenOut:
    """Step two: send the mfa_token as the bearer token, and the app's 6-digit code (or a backup code)."""
    return TokenOut(**signin.login_with_code(session, user, body.code, ip=client_ip(request),
                                             user_agent=_agent(request)))


@router.get("/auth/me", response_model=MeOut)
def me(ctx: SetupContextDep, session: SessionDep) -> MeOut:
    user = session.get(User, ctx.user_id)
    status_ = signin.account_status(session, user)
    return MeOut(user_id=ctx.user_id, organization_id=ctx.organization_id, role=ctx.role,
                 branch_id=ctx.branch_id, employee_id=ctx.employee_id, mfa_enabled=status_["mfa_enabled"],
                 mfa_setup_required=status_["mfa_required"] and not status_["mfa_enabled"],
                 permissions=sorted(p for p in permissions.PERMISSIONS if permissions.has(session, ctx, p)))


def _me(session, ctx: TenantContext) -> User:
    return session.get(User, ctx.user_id)


@router.get("/auth/security", response_model=AccountSecurityOut)
def my_security(ctx: SetupContextDep, session: SessionDep):
    """Own account: two-step login on or required, backup codes left, last password change."""
    return signin.account_status(session, _me(session, ctx))


@router.post("/auth/password", response_model=TokenOut)
def change_password(body: PasswordChangeIn, ctx: SetupContextDep, session: SessionDep, request: Request) -> TokenOut:
    """Change your own password (min 10 characters, not a common one). Other devices are signed out;
    the returned token keeps this one signed in."""
    return TokenOut(**signin.change_password(session, _me(session, ctx), body.current_password, body.new_password,
                                             ip=client_ip(request), user_agent=_agent(request)))


@router.post("/auth/logout-all", status_code=status.HTTP_204_NO_CONTENT)
def logout_everywhere(ctx: ContextDep, session: SessionDep) -> None:
    """End every session of your account, this one included."""
    signin.logout_everywhere(session, _me(session, ctx))


@router.post("/auth/mfa/setup", response_model=MfaSetupOut)
def mfa_setup(ctx: SetupContextDep, session: SessionDep):
    """A new secret and QR code to scan with an authenticator app; confirm with /auth/mfa/enable."""
    return signin.start_mfa_setup(session, _me(session, ctx))


@router.post("/auth/mfa/enable", response_model=BackupCodesOut)
def mfa_enable(body: MfaCodeIn, ctx: SetupContextDep, session: SessionDep):
    """Turn two-step login on with one code from the app. Returns 8 backup codes, shown only this once."""
    return signin.enable_mfa(session, _me(session, ctx), body.code)


@router.post("/auth/mfa/disable", status_code=status.HTTP_204_NO_CONTENT)
def mfa_disable(body: MfaDisableIn, ctx: ContextDep, session: SessionDep) -> None:
    """Turn it off (not allowed for roles that must use it)."""
    signin.disable_mfa(session, _me(session, ctx), body.password, body.code)


@router.post("/auth/mfa/backup-codes", response_model=BackupCodesOut)
def mfa_backup_codes(body: MfaCodeIn, ctx: ContextDep, session: SessionDep):
    """New backup codes (the old ones stop working)."""
    return signin.regenerate_backup_codes(session, _me(session, ctx), body.code)


def _security_viewer(ctx: TenantContext) -> None:
    if ctx.role != "owner" and not (ctx.role == "manager" and ctx.branch_id is None):
        raise Forbidden("Only the owner or a manager of every branch sees sign-ins", code="role_forbidden")


@router.get("/security/logins")
def login_history(ctx: ContextDep, session: SessionDep, days: int = 7, failures_only: bool = False):
    """Sign-ins to the spa's accounts (who, when, from where, result) and accounts locked right now."""
    _security_viewer(ctx)
    return signin.recent_attempts(session, ctx.organization_id, days=max(1, min(days, 90)),
                                  failures_only=failures_only)


@router.post("/security/logins/{user_id}/unlock", status_code=status.HTTP_204_NO_CONTENT)
def unlock_login(user_id: str, ctx: ContextDep, session: SessionDep) -> None:
    """Owner: lift a sign-in lockout early, after checking with the person."""
    ctx.require_settings_editor()
    signin.unlock(session, ctx.organization_id, user_id)
@router.get("/permissions")
def get_permissions(session: SessionDep, ctx: ContextDep) -> dict:
    """Which role has which permission (owner and managers may look)."""
    return permissions.matrix(session, ctx)


@router.put("/permissions")
def set_permissions(body: list[PermissionChange], session: SessionDep, ctx: ContextDep) -> dict:
    """Grant or withdraw permissions per role (owner only). The owner always has everything."""
    return permissions.set_matrix(session, ctx, [c.model_dump() for c in body])


@router.post("/permissions/reset")
def reset_permissions(session: SessionDep, ctx: ContextDep) -> dict:
    """Back to the default permissions (owner only)."""
    return permissions.reset(session, ctx)


@router.get("/organization", response_model=OrganizationOut)
def get_organization(session: SessionDep, ctx: ContextDep):
    return setup.get_organization(session, ctx)


@router.patch("/organization", response_model=OrganizationOut)
def update_organization(body: OrganizationIn, session: SessionDep, ctx: ContextDep):
    """Rename the spa (owner). The AI introduces itself as the assistant of this name."""
    return setup.update_organization(session, ctx, name=body.name)


@router.get("/branches", response_model=list[BranchOut])
def list_branches(session: SessionDep, ctx: ContextDep, include_inactive: bool = False):
    """Active branches; ``include_inactive`` adds turned-off ones (owner/manager)."""
    return setup.list_branches(session, ctx, include_inactive=include_inactive)


@router.patch("/branches/{branch_id}", response_model=BranchOut)
def update_branch(branch_id: str, body: BranchUpdate, session: SessionDep, ctx: ContextDep):
    """Edit name, address, hotline (owner or that branch's manager); time zone and on/off (owner)."""
    return setup.update_branch(session, ctx, branch_id, **body.model_dump(exclude_unset=True))


@router.post("/branches", response_model=BranchOut, status_code=status.HTTP_201_CREATED)
def create_branch(body: BranchIn, session: SessionDep, ctx: ContextDep):
    return setup.create_branch(session, ctx, **body.model_dump())


@router.get("/branches/deleted", response_model=list[BranchOut])
def deleted_branches(session: SessionDep, ctx: ContextDep):
    return setup.deleted_branches(session, ctx)


@router.post("/branches/{branch_id}/delete", status_code=status.HTTP_204_NO_CONTENT)
def delete_branch(branch_id: str, body: BranchDeleteIn, session: SessionDep, ctx: ContextDep) -> None:
    setup.delete_branch(session, ctx, branch_id, **body.model_dump())


@router.post("/branches/{branch_id}/restore", response_model=BranchOut)
def restore_branch(branch_id: str, session: SessionDep, ctx: ContextDep):
    return setup.restore_branch(session, ctx, branch_id)


@router.post("/staff-accounts", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_staff_account(body: StaffAccountIn, session: SessionDep, ctx: ContextDep):
    """Create a login for a staff member (role, optional branch limit, linked employee)."""
    return setup.create_staff_account(session, ctx, **body.model_dump())


@router.get("/staff-accounts", response_model=list[StaffAccountOut])
def list_staff_accounts(session: SessionDep, ctx: ContextDep):
    return setup.list_staff_accounts(session, ctx)


@router.patch("/staff-accounts/{user_id}", response_model=StaffAccountOut)
def update_staff_account(user_id: str, body: StaffAccountUpdate, session: SessionDep, ctx: ContextDep):
    """Change role or branch limit (null = all branches), lock/unlock (active), or set a new password."""
    return setup.update_staff_account(session, ctx, user_id, **body.model_dump(exclude_unset=True))
