"""The dental commission policy the owner gave (21/12/2026), as rates of Cấu hình > Hoa hồng.

- Commission on payment: "khách thanh toán bao nhiêu trích bấy nhiêu".
- Tư vấn (seller), on revenue less cost: Trụ, niềng 1.5%; Nha tổng quát, sứ 2.5%.
- Điều trị, on revenue less cost: phụ tá (assistant) 2.5% on Nha tổng quát, sứ and 7.5% on Trụ, niềng;
  bác sĩ (performer) 5% and 15%.
- Dẫn khách (referrer), on revenue: on probation 2.5%; official staff by their total in the month: under 100 million
  2.5%, 100–150 million 4%, 150–200 million 5%, 200–250 million 6%, 250–500 million 6%, from 500 million 8%.

No rates were given for massage, aesthetics or CTV: none are set here (no commission, shown as "chưa có mức").
Recording revenue (manager, receptionist, accountant) is the default of the "revenue.record" permission.
"""

from __future__ import annotations

import json
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from spa.models import CommissionRule, Organization, Service
from spa.models.commission import ALWAYS
from spa.services import commissions
from spa.tenancy import TenantContext

IMPLANT_ORTHO = "Trụ, niềng"
GENERAL_CROWN = "Nha tổng quát, sứ"
# A dental service whose name or code has one of these is in "Trụ, niềng"; any other dental service in
# "Nha tổng quát, sứ". The chief accountant can move a service to another group in Cấu hình > Hoa hồng.
IMPLANT_ORTHO_WORDS = ("implant", "trụ", "niềng", "chỉnh nha", "mắc cài", "invisalign", "khay trong")
REFERRER_TIERS = ((0, 2.5), (100_000_000, 4), (150_000_000, 5), (200_000_000, 6), (250_000_000, 6),
                  (500_000_000, 8))
# (role, group, staff status, base, percent or tiers)
RATES = (
    ("seller", IMPLANT_ORTHO, None, "margin", 1.5),
    ("seller", GENERAL_CROWN, None, "margin", 2.5),
    ("assistant", GENERAL_CROWN, None, "margin", 2.5),
    ("assistant", IMPLANT_ORTHO, None, "margin", 7.5),
    ("performer", GENERAL_CROWN, None, "margin", 5),
    ("performer", IMPLANT_ORTHO, None, "margin", 15),
    *(("referrer", group, "probation", "revenue", 2.5) for group in (IMPLANT_ORTHO, GENERAL_CROWN)),
    *(("referrer", group, "official", "revenue", REFERRER_TIERS) for group in (IMPLANT_ORTHO, GENERAL_CROWN)),
)


def group_for(service: Service) -> str | None:
    """The policy's group of a service from its name: dental only."""
    if service.category != "dental":
        return None
    text = f"{service.name} {service.code}".lower()
    return IMPLANT_ORTHO if any(word in text for word in IMPLANT_ORTHO_WORDS) else GENERAL_CROWN


def _wanted(rule: CommissionRule | None, kind: str, rate_bp: int | None, tiers: str | None, base: str) -> bool:
    """True when the rule is missing or differs from the policy."""
    return rule is None or (rule.kind, rule.rate_bp, rule.tiers, rule.base) != (kind, rate_bp, tiers, base)


def apply_dental(session: Session, ctx: TenantContext, *, effective_from: date | None = None,
                 dry_run: bool = False) -> list[str]:
    """Put dental services without a commission group in theirs (by name), set the rates above from
    ``effective_from`` (none: from always) and commission on payment. Running it again changes nothing.
    ``dry_run``: only say what would change. Returns one line per change, in Vietnamese."""
    done: list[str] = []
    for service in session.execute(select(Service).where(
            Service.organization_id == ctx.organization_id, Service.is_active.is_(True),
            Service.commission_group.is_(None)).order_by(Service.name)).scalars().all():
        group = group_for(service)
        if group is None:
            continue
        done.append(f"Dịch vụ {service.name} ({service.code}) → nhóm {group}")
        if not dry_run:
            commissions.set_service_group(session, ctx, service.id, group)
    day = effective_from or ALWAYS
    for role, group, status, base, value in RATES:
        key = commissions._scope_key(role, None, None, group, status)
        rule = session.execute(select(CommissionRule).where(
            CommissionRule.organization_id == ctx.organization_id, CommissionRule.scope_key == key,
            CommissionRule.effective_from == day)).scalar_one_or_none()
        tiered = isinstance(value, tuple)
        tiers = [{"from_vnd": start, "percent": pct} for start, pct in value] if tiered else None
        tiers_json = json.dumps([[start, round(pct * 100)] for start, pct in value]) if tiered else None
        rate_bp = None if tiered else round(value * 100)
        if not _wanted(rule, "tiered" if tiered else "percent", rate_bp, tiers_json, base):
            continue
        label = commissions.ROLE_LABELS[role] + f" · nhóm {group}" + (
            f" · {commissions.STATUS_LABELS[status].lower()}" if status else "")
        what = "bậc thang theo tổng doanh thu tháng" if tiered else f"{value:g}%"
        done.append(f"Mức {label}: {what} trên {commissions.BASE_LABELS[base]}")
        if not dry_run:
            commissions.set_rule(session, ctx, role=role, kind="tiered" if tiered else "percent", service_group=group,
                                 staff_status=status, base=base, percent=None if tiered else value, tiers=tiers,
                                 effective_from=effective_from)
    if session.get(Organization, ctx.organization_id).commission_basis != "paid":
        done.append("Tính hoa hồng khi khách trả tiền (trả bao nhiêu trích bấy nhiêu)")
        if not dry_run:
            commissions.set_basis(session, ctx, "paid")
    return done
