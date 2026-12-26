"""Staff teams (nhóm nhân viên): who is in a team and who leads it. The leader's data scope "Theo nhóm" is made of them;
a technician who leads a team works as "Trưởng nhóm" (services.permissions.find_profile)."""

from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound
from spa.models import Employee, StaffTeam, StaffTeamMember
from spa.services import audit, permissions
from spa.tenancy import TenantContext, load_branch


def _out(session: Session, teams: list[StaffTeam]) -> list[dict]:
    members: dict[str, list[dict]] = {t.id: [] for t in teams}
    for team_id, e in session.execute(select(StaffTeamMember.team_id, Employee).join(
            Employee, Employee.id == StaffTeamMember.employee_id).where(
            StaffTeamMember.team_id.in_(members)).order_by(Employee.full_name)):
        members[team_id].append({"id": e.id, "full_name": e.full_name, "code": e.code, "department": e.department,
                                 "is_active": e.is_active})
    names = dict(session.execute(select(Employee.id, Employee.full_name).where(
        Employee.id.in_([t.lead_employee_id for t in teams if t.lead_employee_id]))).all())
    return [{"id": t.id, "branch_id": t.branch_id, "name": t.name, "is_active": t.is_active,
             "lead_employee_id": t.lead_employee_id, "lead_name": names.get(t.lead_employee_id), "members": members[t.id]}
            for t in teams]


def listing(session: Session, ctx: TenantContext, *, branch_id: str | None = None) -> list[dict]:
    """A manager's branches; a team leader's own teams."""
    ctx = permissions.require(session, ctx, "teams.view")
    query = select(StaffTeam).where(StaffTeam.organization_id == ctx.organization_id, ctx.only(StaffTeam.branch_id))
    if branch_id:
        query = query.where(StaffTeam.branch_id == branch_id)
    reach = permissions.people(session, ctx, "staff")
    if not reach.everyone:
        query = query.where(StaffTeam.lead_employee_id == (ctx.employee_id or "-"))
    return _out(session, list(session.execute(query.order_by(StaffTeam.is_active.desc(), StaffTeam.name)).scalars()))


def _team(session: Session, ctx: TenantContext, team_id: str) -> StaffTeam:
    team = session.get(StaffTeam, team_id)
    if team is None or team.organization_id != ctx.organization_id or not ctx.sees_branch(team.branch_id):
        raise NotFound("Team not found", code="team_not_found")
    return team


def create(session: Session, ctx: TenantContext, *, branch_id: str, name: str) -> dict:
    ctx = permissions.require(session, ctx, "teams.add")
    load_branch(session, ctx, branch_id)
    team = StaffTeam(organization_id=ctx.organization_id, branch_id=branch_id, name=" ".join(name.split())[:100])
    session.add(team)
    _flush(session)
    audit.note(session, ctx.organization_id, entity_type="staff_team", entity_id=team.id, label=f"Nhóm {team.name}",
               branch_id=branch_id, changes={"name": [None, team.name]})
    session.commit()
    return _out(session, [team])[0]


def _flush(session: Session) -> None:
    try:
        session.flush()
    except IntegrityError as exc:
        session.rollback()
        raise Conflict("This branch has a team with this name", code="team_name_taken") from exc


def update(session: Session, ctx: TenantContext, team_id: str, **fields) -> dict:
    """Name and on/off with "teams.edit"; the leader and the members with "teams.assign"."""
    keys = [key for key, names in (("teams.edit", ("name", "is_active")), ("teams.assign", ("lead_employee_id", "member_ids")))
            if any(n in fields for n in names)]
    for key in keys or ["teams.edit"]:
        ctx = permissions.require(session, ctx, key)
    team = _team(session, ctx, team_id)
    if permissions.people(session, ctx, "staff", "assign").employee_ids is not None:
        raise Forbidden("A team is arranged by its manager", code="branch_forbidden")
    before = _out(session, [team])[0]
    if fields.get("name"):
        team.name = " ".join(fields["name"].split())[:100]
    if fields.get("is_active") is not None:
        team.is_active = fields["is_active"]
    _flush(session)
    if "member_ids" in fields or "lead_employee_id" in fields:
        ids = fields["member_ids"] if fields.get("member_ids") is not None else [m["id"] for m in before["members"]]
        lead = fields["lead_employee_id"] if "lead_employee_id" in fields else team.lead_employee_id
        wanted = {*ids, *([lead] if lead else [])}  # the leader is in the team
        found = {e.id: e for e in session.execute(select(Employee).where(Employee.id.in_(wanted))).scalars()}
        old = {m["id"] for m in before["members"]}
        for employee_id in wanted:
            e = found.get(employee_id)
            if e is None or e.organization_id != ctx.organization_id or e.branch_id != team.branch_id or (
                    not e.is_active and employee_id not in old) or e.department in ("management", "accounting", "collaborator"):
                raise InvalidRequest("This person cannot be in a team of this branch", code="team_member")
        team.lead_employee_id = lead or None
        session.execute(delete(StaffTeamMember).where(StaffTeamMember.team_id == team.id))
        session.add_all(StaffTeamMember(team_id=team.id, employee_id=i) for i in sorted(wanted))
        session.flush()
    after = _out(session, [team])[0]

    def names(row: dict) -> str:
        return ", ".join(m["full_name"] for m in row["members"])

    audit.note(session, ctx.organization_id, entity_type="staff_team", entity_id=team.id, label=f"Nhóm {team.name}",
               branch_id=team.branch_id, changes={
                   "name": [before["name"], after["name"]], "is_active": [before["is_active"], after["is_active"]],
                   "lead": [before["lead_name"], after["lead_name"]], "members": [names(before), names(after)]})
    session.commit()
    permissions.clear_cache(session)
    return after
