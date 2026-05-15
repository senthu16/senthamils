import logging
import threading
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI
from sqlalchemy import select

from app.config import settings
from app.database import Base, SessionLocal, engine
from app.deps import DbSession, get_current_user
from app.models import NotificationTemplate, User, UserRole
from app.routers import auth, notifications, templates
from app.schemas import TemplateOut
from app.security import hash_password
from app.services.worker import scheduler_worker

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def _bootstrap_admin() -> None:
    if not settings.bootstrap_admin_email or not settings.bootstrap_admin_password:
        return
    email = settings.bootstrap_admin_email.strip().lower()
    with SessionLocal() as session:
        existing = session.execute(select(User).where(User.email == email)).scalar_one_or_none()
        if existing is not None:
            return
        session.add(
            User(
                email=email,
                hashed_password=hash_password(settings.bootstrap_admin_password),
                role=UserRole.ADMIN,
            )
        )
        session.commit()
        logger.info("Created bootstrap admin user for %s", email)


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    _bootstrap_admin()

    stop = threading.Event()
    worker: threading.Thread | None = None
    if settings.scheduler_enabled:
        worker = threading.Thread(target=scheduler_worker, args=(stop, SessionLocal), daemon=True)
        worker.start()
    try:
        yield
    finally:
        if worker is not None:
            stop.set()
            worker.join(timeout=15)
        engine.dispose()


API_DESCRIPTION = """
JWT-protected REST API for notification templates, scheduling, delivery simulation, and history.

**Swagger:** authorize with **OAuth2PasswordBearer** — click **Authorize**, call `POST /auth/login` with
`username` = your **email** and `password`, then paste the returned `access_token` into the bearer field.

**Roles:** The **first registered user** in an empty database becomes **admin**; later signups are **users**.
Optional: set `BOOTSTRAP_ADMIN_EMAIL` / `BOOTSTRAP_ADMIN_PASSWORD` in `.env` to create an admin on startup.
Any logged-in user may **list** templates (`GET /templates`) to choose a `template_id`.
**POST/PUT/DELETE** `/templates` require **admin** only when `REQUIRE_ADMIN_FOR_TEMPLATE_MUTATIONS=true` in `.env` (default is **false** so any logged-in user can manage templates in local dev).
Admins see all rows on `GET /notifications/history`; users see only their own.

**Background worker:** pending rows with `scheduled_at <= now` are processed on a timer; cancelled rows are never sent. If `scheduled_at` is at or slightly before `now` (UTC), it may be nudged forward (`schedule_clock_skew_grace_seconds`, default 600). Older past times need `ALLOW_PAST_SCHEDULING=true` in `.env` (local testing only).
""".strip()

app = FastAPI(title=settings.app_name, description=API_DESCRIPTION, lifespan=lifespan)

app.include_router(auth.router)
app.include_router(templates.router)
app.include_router(notifications.router)


@app.get(
    "/templates",
    response_model=list[TemplateOut],
    tags=["Templates"],
    summary="List notification templates",
    description="Open to any authenticated user (JWT). Admin is not required.",
    responses={401: {"description": "Invalid or missing bearer token"}},
)
def list_notification_templates(
    session: DbSession,
    _current_user: Annotated[User, Depends(get_current_user)],
) -> list[NotificationTemplate]:
    rows = session.execute(select(NotificationTemplate).order_by(NotificationTemplate.id.asc())).scalars().all()
    return list(rows)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
