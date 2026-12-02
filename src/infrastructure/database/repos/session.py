import logging
from datetime import datetime
from typing import Optional, List

from sqlalchemy import select, or_, true
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from src.application.repositories.session import AbstractSessionRepository
from src.application.repositories.user import FULL_ACCESS_ROLES
from src.infrastructure.database.models.event import Event
from src.infrastructure.database.models.region import Region
from src.infrastructure.database.models.session import Session
from src.infrastructure.database.models.theater import Theater
from src.infrastructure.database.models.user import UserPermission
from src.infrastructure.database.repos.base import BaseRepository

logger = logging.getLogger(__name__)

_SESSION_EAGER_OPTIONS = [
    joinedload(Session.event).joinedload(Event.category),
    joinedload(Session.event).joinedload(Event.theater).joinedload(Theater.address),
]

# Сеансы событий с ежедневным сканированием видны любому контролёру —
# это существующее решение, одинаковое для списка сеансов и для проверки доступа.
_ALWAYS_VISIBLE = Event.is_daily_scanning_enabled == True  # noqa: E712


def _scope_condition(permission: UserPermission):
    """Область видимости учётки: какие сеансы ей вообще принадлежат.

    Условие вынесено отдельно, потому что его используют два разных запроса —
    список сеансов (`get_sessions_for_permission`) и проверка доступа к одному
    сеансу (`is_visible_for_permission`). Пока правило было записано в одном
    месте и проверялось в другом, эндпоинты со `{session_id}` в пути отдавали
    данные любого сеанса любому контролёру.

    Фильтра по дате здесь нет умышленно: право на сеанс не зависит от того,
    попадает ли сеанс в окно текущего списка.

    Возвращает `None`, если у учётки нет ни одной области, — такая учётка
    видит только события с ежедневным сканированием.
    """
    if permission.role in FULL_ACCESS_ROLES:
        return true()
    if permission.event_id is not None:
        return Session.event_id == permission.event_id
    if permission.organization_id is not None:
        return Event.organization_id == permission.organization_id
    if permission.theater_id is not None:
        return Event.theater_id == permission.theater_id
    if permission.country_id is not None:
        return Region.country_id == permission.country_id
    return None


class SessionRepository(BaseRepository[Session], AbstractSessionRepository):

    def __init__(self, session: AsyncSession):
        super().__init__(session, Session)

    async def get_sessions_for_permission(
        self,
        permission: UserPermission,
        start_time: datetime,
        end_time: datetime,
    ) -> List[Session]:
        date_filter = (Session.date_time >= start_time) & (Session.date_time <= end_time)
        scope = _scope_condition(permission)

        if scope is None:
            # У учётки нет области: показываем только ежедневное сканирование.
            # Фильтр по дате здесь не применяется — так было и раньше.
            query = (
                select(Session)
                .join(Event)
                .where(_ALWAYS_VISIBLE)
                .options(*_SESSION_EAGER_OPTIONS)
            )
        else:
            query = (
                select(Session)
                .join(Event)
                .outerjoin(Theater, Event.theater_id == Theater.id)
                .outerjoin(Region, Theater.region_id == Region.id)
                .where(or_(_ALWAYS_VISIBLE, date_filter & scope))
                .options(*_SESSION_EAGER_OPTIONS)
            )

        result = await self.session.execute(query)
        return list(result.unique().scalars().all())

    async def get_session_by_id(self, session_id: int) -> Optional[Session]:
        result = await self.session.execute(
            select(Session)
            .where(Session.id == session_id)
            .options(*_SESSION_EAGER_OPTIONS)
        )
        return result.unique().scalars().first()

    async def is_visible_for_permission(
        self,
        session_id: int,
        permission: UserPermission,
    ) -> bool:
        """Попадает ли сеанс в область видимости учётки.

        Нужна для эндпоинтов, принимающих `session_id` в пути: роль контролёра
        сама по себе не даёт права на конкретный сеанс, а база общая для всех
        организаций и стран, поэтому запрос без этой проверки возвращает чужие
        данные, а не пустой результат.

        Граница та же, что у списка сеансов: `_scope_condition` используется
        обоими запросами. Фильтра по дате нет — сеанс вне окна списка
        по-прежнему доступен своему контролёру.

        Запрос дешёвый: выборка одного `id` по первичному ключу, без загрузки
        связанных сущностей.
        """
        scope = _scope_condition(permission)
        visibility = _ALWAYS_VISIBLE if scope is None else or_(_ALWAYS_VISIBLE, scope)

        result = await self.session.execute(
            select(Session.id)
            .join(Event)
            .outerjoin(Theater, Event.theater_id == Theater.id)
            .outerjoin(Region, Theater.region_id == Region.id)
            .where(Session.id == session_id, visibility)
            .limit(1)
        )
        return result.scalar_one_or_none() is not None
