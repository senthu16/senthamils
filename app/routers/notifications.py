from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.config import settings
from app.deps import CurrentUser, DbSession
from app.models import NotificationTemplate, ScheduledNotification, ScheduledStatus, UserRole
from app.schemas import HistoryItemOut, ScheduleCreate, ScheduledOut, ScheduledStatusEnum

router = APIRouter(prefix="/notifications", tags=["Notifications"])


def _ensure_aware_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="scheduled_at must be timezone-aware (use UTC, e.g. append 'Z' in ISO-8601).",
        )
    return dt.astimezone(timezone.utc)


@router.post(
    "/schedule",
    response_model=ScheduledOut,
    status_code=status.HTTP_201_CREATED,
    responses={
        400: {"description": "scheduled_at is not in the future (when past scheduling is disabled)"},
        401: {"description": "Missing or invalid JWT"},
        404: {"description": "No row in notification_templates for template_id"},
        422: {"description": "Validation error (e.g. naive scheduled_at, template_id < 1)"},
    },
)
def schedule_notification(
    payload: ScheduleCreate,
    session: DbSession,
    user: CurrentUser,
) -> ScheduledNotification:
    when = _ensure_aware_utc(payload.scheduled_at)
    now = datetime.now(timezone.utc)
    if not settings.allow_past_scheduling:
        if when <= now:
            skew = (now - when).total_seconds()
            if 0 <= skew <= settings.schedule_clock_skew_grace_seconds:
                when = now + timedelta(seconds=1)
            else:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "error": "scheduled_at_in_past",
                        "grace_seconds": settings.schedule_clock_skew_grace_seconds,
                        "message": (
                            "scheduled_at must be after the server UTC time, "
                            f"or within the last {settings.schedule_clock_skew_grace_seconds}s "
                            "(then it is bumped to now+1s)."
                        ),
                        "fix": "Use a later ISO time ending in Z, increase SCHEDULE_CLOCK_SKEW_GRACE_SECONDS, or set ALLOW_PAST_SCHEDULING=true in .env.",
                    },
                )

    tpl = session.execute(select(NotificationTemplate).where(NotificationTemplate.id == payload.template_id)).scalar_one_or_none()
    if tpl is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error": "template_not_found",
                "template_id": payload.template_id,
                "message": (
                    f"There is no notification template with id={payload.template_id}. "
                    "Call GET /templates with your bearer token to see valid ids, "
                    "then create a template with POST /templates if the list is empty."
                ),
            },
        )

    row = ScheduledNotification(
        user_id=user.id,
        template_id=payload.template_id,
        scheduled_at=when,
        recipient=payload.recipient.strip(),
        status=ScheduledStatus.PENDING,
    )
    session.add(row)
    session.flush()
    session.refresh(row)
    return row


@router.get(
    "/my",
    response_model=list[ScheduledOut],
    responses={401: {"description": "Missing or invalid JWT"}},
)
def my_notifications(session: DbSession, user: CurrentUser) -> list[ScheduledNotification]:
    rows = session.execute(
        select(ScheduledNotification)
        .where(ScheduledNotification.user_id == user.id)
        .order_by(ScheduledNotification.scheduled_at.desc())
    ).scalars().all()
    return list(rows)


@router.patch(
    "/{notification_id}/cancel",
    response_model=ScheduledOut,
    responses={
        401: {"description": "Missing or invalid JWT"},
        404: {"description": "No scheduled row with this id for your user (use GET /notifications/my)"},
        409: {"description": "Not pending (already sent, failed, or cancelled)"},
    },
)
def cancel_notification(
    notification_id: int,
    session: DbSession,
    user: CurrentUser,
) -> ScheduledNotification:
    row = session.execute(
        select(ScheduledNotification).where(
            ScheduledNotification.id == notification_id,
            ScheduledNotification.user_id == user.id,
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error": "notification_not_found",
                "notification_id": notification_id,
                "message": (
                    f"No scheduled notification with id={notification_id} for your account. "
                    "Call GET /notifications/my to list your ids, then schedule with POST /notifications/schedule first."
                ),
            },
        )

    if row.status != ScheduledStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only pending notifications can be cancelled.",
        )

    row.status = ScheduledStatus.CANCELLED
    session.flush()
    session.refresh(row)
    return row


@router.get(
    "/history",
    response_model=list[HistoryItemOut],
    responses={401: {"description": "Missing or invalid JWT"}},
)
def notification_history(
    session: DbSession,
    user: CurrentUser,
    status_filter: list[ScheduledStatusEnum] | None = Query(
        default=None,
        alias="status",
        description="Defaults to sent and failed. Pass one or more of: sent, failed.",
    ),
) -> list[ScheduledNotification]:
    statuses = status_filter or [ScheduledStatusEnum.sent, ScheduledStatusEnum.failed]
    orm_statuses = {ScheduledStatus(s.value) for s in statuses}

    stmt = (
        select(ScheduledNotification)
        .options(selectinload(ScheduledNotification.logs))
        .where(ScheduledNotification.status.in_(orm_statuses))
        .order_by(ScheduledNotification.processed_at.desc().nulls_last(), ScheduledNotification.id.desc())
    )

    if user.role != UserRole.ADMIN:
        stmt = stmt.where(ScheduledNotification.user_id == user.id)

    rows = list(session.execute(stmt).scalars().unique().all())
    for row in rows:
        row.logs.sort(key=lambda log: log.id)
    return rows
