"""Security utilities for JWT tokens and password hashing."""
from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
import jwt
from pydantic import BaseModel

from src.core.config import settings


class TokenData(BaseModel):
    """Состав payload токена.

    Роль и поля области (`event_id` … `country_id`) появились вместе с
    проверкой равнозначности права: если `permission_id` из токена пропал,
    подставить можно только право с такой же ролью и областью. У токенов,
    выданных раньше, этих полей нет — такой токен при пропавшем праве
    отвергается, потому что сверить равнозначность нечем.
    """
    id: int
    permission_id: int | None = None
    role: str | None = None
    event_id: int | None = None
    organization_id: int | None = None
    theater_id: int | None = None
    country_id: int | None = None
    phone_number: str | None = None
    uid: str | None = None


def check_password(password: str, hashed: str) -> bool:
    """Verify password against hashed password."""
    return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))


def get_hashed_password(password: str) -> str:
    """Hash a password using bcrypt."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def create_access_token(data: dict[str, Any]) -> str:
    """Create JWT access token."""
    now = datetime.now(tz=timezone.utc)
    payload = {
        **data,
        "iss": settings.jwt_issuer,
        # время выдачи: по нему входы, выданные до смены пароля, перестают действовать
        "iat": now,
        "exp": now + timedelta(days=settings.access_token_expire_days),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict[str, Any]:
    """Decode and validate JWT token."""
    return jwt.decode(
        token,
        settings.secret_key,
        options={"require": ["exp", "iss"]},
        issuer=settings.jwt_issuer,
        algorithms=[settings.jwt_algorithm],
    )
