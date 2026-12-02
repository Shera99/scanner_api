"""Проверка права на конкретный сеанс.

Проверка роли (`ScanAuthContext`) отвечает на вопрос «это вообще контролёр?»,
но не на вопрос «его ли это сеанс?». База общая для всех организаций, театров и
стран, поэтому эндпоинт с `{session_id}` в пути без этой проверки отдаёт данные
чужого сеанса, а не пустой результат: достаточно перебирать id.

Границу берём ту же, что у списка сеансов — `_scope_condition` в
`repos/session.py` используется обоими запросами, чтобы правило не разъехалось.
"""
import logging
from typing import Annotated

from fastapi import Depends, Path
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.exceptions import AccessDeniedException
from src.infrastructure.database.repos.session import SessionRepository
from src.infrastructure.database.session import get_session
from src.infrastructure.dependencies.auth import AuthContext, ScanAuthContext

logger = logging.getLogger(__name__)


async def require_session_access(
    session_id: Annotated[int, Path(description="ID сеанса")],
    auth: ScanAuthContext,
    db: AsyncSession = Depends(get_session),
) -> AuthContext:
    """Пускает дальше, только если сеанс принадлежит области видимости учётки.

    Возвращает тот же `AuthContext`, что и `ScanAuthContext`, — эндпоинту
    достаточно заменить тип параметра, отдельный параметр-заглушка не нужен.

    Решение о доступе принимается fail-closed: нет права — нет ответа.
    """
    if auth.permission is None:
        # До сюда не доходит: RoleChecker уже отверг бы такую учётку.
        # Оставлено на случай применения зависимости без проверки роли.
        logger.warning(
            "Доступ к сеансу %s запрещён: у пользователя %s нет права",
            session_id, auth.user.id,
        )
        raise AccessDeniedException("The user has no permission")

    session_repo = SessionRepository(db)
    if not await session_repo.is_visible_for_permission(session_id, auth.permission):
        logger.warning(
            "Доступ к сеансу %s запрещён: user_id=%s permission_id=%s role=%s",
            session_id,
            auth.user.id,
            auth.permission.id,
            auth.permission.role.value,
        )
        raise AccessDeniedException("Сеанс недоступен для этой учётной записи")

    return auth


# Тип для эндпоинтов с `{session_id}` в пути: роль + право на этот сеанс.
SessionScopedAuth = Annotated[AuthContext, Depends(require_session_access)]
