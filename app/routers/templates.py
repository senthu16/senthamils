from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.deps import DbSession, TemplateEditor
from app.models import NotificationTemplate, NotificationType
from app.schemas import NotificationTypeEnum, TemplateCreate, TemplateOut, TemplateUpdate

router = APIRouter(prefix="/templates", tags=["Templates"])


def _to_model_type(t: NotificationTypeEnum) -> NotificationType:
    return NotificationType(t.value)


@router.post(
    "",
    response_model=TemplateOut,
    status_code=status.HTTP_201_CREATED,
    responses={401: {"description": "Invalid or missing bearer token"}, 403: {"description": "Admin required when REQUIRE_ADMIN_FOR_TEMPLATE_MUTATIONS=true"}},
)
def create_template(payload: TemplateCreate, session: DbSession, _: TemplateEditor) -> NotificationTemplate:
    tpl = NotificationTemplate(
        title=payload.title.strip(),
        body=payload.body,
        notification_type=_to_model_type(payload.notification_type),
    )
    session.add(tpl)
    session.flush()
    session.refresh(tpl)
    return tpl


@router.put(
    "/{template_id}",
    response_model=TemplateOut,
    responses={
        401: {"description": "Invalid or missing bearer token"},
        403: {"description": "Admin required when REQUIRE_ADMIN_FOR_TEMPLATE_MUTATIONS=true"},
        404: {"description": "Template not found"},
    },
)
def update_template(
    template_id: int,
    payload: TemplateUpdate,
    session: DbSession,
    _: TemplateEditor,
) -> NotificationTemplate:
    tpl = session.execute(select(NotificationTemplate).where(NotificationTemplate.id == template_id)).scalar_one_or_none()
    if tpl is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found")

    if payload.title is not None:
        tpl.title = payload.title.strip()
    if payload.body is not None:
        tpl.body = payload.body
    if payload.notification_type is not None:
        tpl.notification_type = _to_model_type(payload.notification_type)

    session.flush()
    session.refresh(tpl)
    return tpl


@router.delete(
    "/{template_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        401: {"description": "Invalid or missing bearer token"},
        403: {"description": "Admin required when REQUIRE_ADMIN_FOR_TEMPLATE_MUTATIONS=true"},
        404: {"description": "Template not found"},
        409: {"description": "Template still referenced by scheduled notifications"},
    },
)
def delete_template(template_id: int, session: DbSession, _: TemplateEditor) -> None:
    tpl = session.execute(select(NotificationTemplate).where(NotificationTemplate.id == template_id)).scalar_one_or_none()
    if tpl is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found")
    session.delete(tpl)
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot delete template: scheduled notifications still reference it.",
        ) from None
