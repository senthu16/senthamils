from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_session
from app.models import User, UserRole
from app.security import decode_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")

DbSession = Annotated[Session, Depends(get_session)]


def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
    session: DbSession,
) -> User:
    user_id_str = decode_token(token)
    if user_id_str is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")
    try:
        user_id = int(user_id_str)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token subject")

    user = session.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_admin(user: CurrentUser) -> User:
    if user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "This action requires an administrator account. "
                f"Your role is '{user.role.value}'. "
                "Use BOOTSTRAP_ADMIN_EMAIL in .env, or run: python make_admin.py <your_user_id>"
            ),
        )
    return user


AdminUser = Annotated[User, Depends(require_admin)]


def require_template_editor(user: CurrentUser) -> User:
    if settings.require_admin_for_template_mutations and user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Template create/update/delete requires an administrator when "
                "REQUIRE_ADMIN_FOR_TEMPLATE_MUTATIONS=true in .env. "
                f"Your role is '{user.role.value}'. "
                "For local use, omit that setting or set it to false; or run: python make_admin.py <your_user_id>"
            ),
        )
    return user


TemplateEditor = Annotated[User, Depends(require_template_editor)]
