from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings

sync_url = settings.database_url
if sync_url.startswith("sqlite+aiosqlite:///"):
    sync_url = "sqlite:///" + sync_url.removeprefix("sqlite+aiosqlite:///")

engine = create_engine(
    sync_url,
    echo=False,
    future=True,
    connect_args={"check_same_thread": False} if sync_url.startswith("sqlite") else {},
)

SessionLocal = sessionmaker(bind=engine, class_=Session, autoflush=False, autocommit=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_session() -> Generator[Session, None, None]:
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
