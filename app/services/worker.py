import logging
import threading
from collections.abc import Callable
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.models import (
    LogLevel,
    NotificationLog,
    ScheduledNotification,
    ScheduledStatus,
)
from app.services.sender import simulate_deliver

logger = logging.getLogger(__name__)


def _append_log(session: Session, scheduled_id: int, level: LogLevel, message: str) -> None:
    session.add(
        NotificationLog(
            scheduled_notification_id=scheduled_id,
            level=level,
            message=message,
        )
    )


def process_due_batch(session: Session) -> int:
    now = datetime.now(timezone.utc)

    due = (
        session.execute(
            select(ScheduledNotification)
            .options(selectinload(ScheduledNotification.template))
            .where(
                ScheduledNotification.status == ScheduledStatus.PENDING,
                ScheduledNotification.scheduled_at <= now,
            )
            .order_by(ScheduledNotification.scheduled_at.asc())
            .limit(25)
        )
        .scalars()
        .unique()
        .all()
    )

    attempted = 0
    for row in due:
        tpl = row.template
        if tpl is None:
            upd = session.execute(
                update(ScheduledNotification)
                .where(
                    ScheduledNotification.id == row.id,
                    ScheduledNotification.status == ScheduledStatus.PENDING,
                )
                .values(
                    status=ScheduledStatus.FAILED,
                    processed_at=now,
                    last_error="Template not found",
                )
            )
            if upd.rowcount:
                _append_log(session, row.id, LogLevel.ERROR, "Template missing; cannot deliver.")
            attempted += 1
            continue

        send = simulate_deliver(row, tpl)
        if send.ok:
            upd = session.execute(
                update(ScheduledNotification)
                .where(
                    ScheduledNotification.id == row.id,
                    ScheduledNotification.status == ScheduledStatus.PENDING,
                )
                .values(status=ScheduledStatus.SENT, processed_at=now, last_error=None)
            )
            if upd.rowcount:
                _append_log(session, row.id, LogLevel.INFO, send.message)
        else:
            upd = session.execute(
                update(ScheduledNotification)
                .where(
                    ScheduledNotification.id == row.id,
                    ScheduledNotification.status == ScheduledStatus.PENDING,
                )
                .values(status=ScheduledStatus.FAILED, processed_at=now, last_error=send.message)
            )
            if upd.rowcount:
                _append_log(session, row.id, LogLevel.ERROR, send.message)
        attempted += 1

    return attempted


def scheduler_worker(stop: threading.Event, session_maker: Callable[[], Session]) -> None:
    interval = max(0.5, settings.scheduler_interval_seconds)
    while not stop.is_set():
        session = session_maker()
        try:
            process_due_batch(session)
            session.commit()
        except Exception:
            session.rollback()
            logger.exception("Scheduler tick failed")
        finally:
            session.close()
        if stop.wait(interval):
            break
