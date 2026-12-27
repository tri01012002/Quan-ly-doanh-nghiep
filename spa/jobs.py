"""Background jobs. Run one worker next to the API:

    python -m spa.jobs            # loop every 30 seconds
    python -m spa.jobs --once     # one pass (cron / scheduled task)

Each pass: expire stale holds, answer conversations left unanswered, queue
booking reminders, follow-up (tái khám) reminders, feedback requests after visits and recall messages, give new
customers to staff, make care tasks and raise the late ones, watch for many failed logins, make the evening report once its time has come, fetch / transcribe / score
call recordings, deliver the outbox. Every step is idempotent.
"""

from __future__ import annotations

import argparse
import logging
import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from spa import models  # noqa: F401  (registers tables)
from spa.ai import runner
from spa.db import SessionLocal
from spa.models import Branch
from spa.services import (accounting, ai_calls, auto_invoices, automation, bookings, calls, care, customer_app, daily_report, feedback,
                          notifications, outbox, recalls, records, reminders, security, signin, workspace)

logger = logging.getLogger("spa.jobs")


_last_prune = 0.0


def _prune_hourly(session: Session) -> None:
    """Old sign-in records are personal data kept only LOGIN_ATTEMPT_RETENTION_DAYS."""
    global _last_prune
    if time.monotonic() - _last_prune >= 3600:
        signin.prune(session)
        customer_app.prune_codes(session)
        notifications.prune(session)
        workspace.purge(session)
        security.prune(session)
        _last_prune = time.monotonic()


def run_once(session: Session, senders: dict | None = None, llm=None) -> dict:
    for branch_id in session.execute(select(Branch.id).where(Branch.is_active.is_(True))).scalars().all():
        bookings.expire_stale_holds(session, branch_id)
    session.commit()
    answered = runner.process_pending(session, llm)
    queued = reminders.enqueue_reminders(session)
    asked = feedback.enqueue_requests(session)
    follow_ups = records.enqueue_follow_up_reminders(session)
    recalled = recalls.enqueue_due(session)
    automated = automation.run_due(session)
    invoiced = auto_invoices.run_due(session)
    cared = care.run(session)
    phoned = ai_calls.run_due(session)
    login_alerts = security.check_logins(session)
    synced = accounting.run_due(session)
    reports_made = daily_report.run_due(session, llm)
    call_work = calls.process_due(session, llm=llm)
    delivered = outbox.dispatch_due(session, senders if senders is not None else outbox.default_senders())
    _prune_hourly(session)
    return {"conversations_answered": answered, "reminders": queued, "feedback": asked, "follow_ups": follow_ups, "recalls": recalled, "automation": automated, "invoices": invoiced, "care": cared, "login_alerts": login_alerts, "accounting_synced": synced, "daily_reports": reports_made,
            "calls": call_work, "ai_calls": phoned,
            "outbox": delivered}


def main() -> None:
    parser = argparse.ArgumentParser(description="Spa background jobs")
    parser.add_argument("--once", action="store_true", help="run one pass and exit")
    parser.add_argument("--interval", type=int, default=30, help="seconds between passes")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    senders = outbox.default_senders()
    while True:
        try:
            with SessionLocal() as session:
                logger.info("jobs pass: %s", run_once(session, senders))
        except Exception:
            logger.exception("jobs pass failed")
        if args.once:
            break
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
