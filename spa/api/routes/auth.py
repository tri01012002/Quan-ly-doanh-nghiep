"""Setup, login, branches and staff accounts."""

from __future__ import annotations

from fastapi import APIRouter, status

from spa.api.deps import ContextDep, SessionDep
from spa.schemas.api import (
    BootstrapIn,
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
from spa.services import permissions, setup

router = APIRouter(tags=["auth & setup"])


@router.post("/setup/bootstrap", status_code=status.HTTP_201_CREATED)
def bootstrap(body: BootstrapIn, session: SessionDep) -> dict:
    """First run only: create the organization, first branch and owner account."""
    return setup.bootstrap(session, **body.model_dump())


@router.post("/auth/login", response_model=TokenOut)
def login(body: LoginIn, session: SessionDep) -> TokenOut:
    return TokenOut(access_token=setup.login(session, body.email, body.password))


@router.get("/auth/me", response_model=MeOut)
def me(session: SessionDep, ctx: ContextDep) -> MeOut:
    return MeOut(user_id=ctx.user_id, organization_id=ctx.organization_id, role=ctx.role,
                 branch_id=ctx.branch_id, employee_id=ctx.employee_id,
                 permissions=sorted(p for p in permissions.PERMISSIONS if permissions.has(session, ctx, p)))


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
