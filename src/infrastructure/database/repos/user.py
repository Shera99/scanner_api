from datetime import datetime
from typing import Optional

from sqlalchemy import select, case
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.repositories.user import AbstractUserRepository, SCANNER_ROLES
from src.core.config import settings
from src.core.enums.user import UserPermissionRoleEnum
from src.infrastructure.database.features import db_features
from src.infrastructure.database.models.user import User, UserPermission
from src.infrastructure.database.repos.base import BaseRepository

ROLE_PRIORITY = {role: idx for idx, role in enumerate(SCANNER_ROLES)}


class UserRepository(BaseRepository[User], AbstractUserRepository):

    def __init__(self, session: AsyncSession):
        super().__init__(session, User)

    async def get_by_email(self, email: str) -> Optional[User]:
        result = await self.session.execute(
            select(User).where(
                User.email == email,
                User.encrypted_password.is_not(None),
            )
        )
        return result.scalars().first()

    async def get_by_email_strict(self, email: str) -> User:
        result = await self.session.execute(
            select(User).where(
                User.email == email,
                User.encrypted_password.is_not(None),
            )
        )
        return result.scalars().one()

    async def get_by_phone_number(self, phone_number: str) -> Optional[User]:
        result = await self.session.execute(
            select(User).where(User.phone_number == phone_number)
        )
        return result.scalars().first()

    async def get_by_uuid(self, uuid: str) -> Optional[User]:
        result = await self.session.execute(
            select(User).where(User.uuid == uuid)
        )
        return result.scalars().first()

    async def get_scanner_permission(
        self, user_id: int,
    ) -> Optional[UserPermission]:
        """Return the highest-priority scanner permission (no country_id filter)."""
        priority_order = case(
            *[(UserPermission.role == role, idx) for role, idx in ROLE_PRIORITY.items()],
            else_=999,
        )
        result = await self.session.execute(
            select(UserPermission)
            .where(
                UserPermission.user_id == user_id,
                UserPermission.role.in_(SCANNER_ROLES),
            )
            .order_by(priority_order)
            .limit(1)
        )
        return result.scalars().first()

    async def find_scanner_permission_by_scope(
        self,
        user_id: int,
        role: UserPermissionRoleEnum,
        event_id: int | None,
        organization_id: int | None,
        theater_id: int | None,
        country_id: int | None,
    ) -> Optional[UserPermission]:
        """Право сканера с ровно такой ролью и областью.

        Используется, когда `permission_id` из токена больше не существует
        (админка при правке сотрудника удаляет право и создаёт заново). Брать
        в такой ситуации «любое действующее право» нельзя: у сотрудника может
        быть и `admin` в другой организации, и тогда отзыв доступа к сканеру
        превращался бы в расширение области видимости.

        В отличие от `get_scanner_permission`, ищет совпадение по области, а не
        право с наивысшим приоритетом роли: пересозданное право не обязано быть
        самым приоритетным у этого сотрудника.
        """
        result = await self.session.execute(
            select(UserPermission)
            .where(
                UserPermission.user_id == user_id,
                UserPermission.role == role,
                UserPermission.event_id == event_id,
                UserPermission.organization_id == organization_id,
                UserPermission.theater_id == theater_id,
                UserPermission.country_id == country_id,
            )
            .limit(1)
        )
        return result.scalars().first()

    async def get_password_changed_at(self, user_id: int) -> Optional[datetime]:
        """Когда пользователь последний раз менял пароль.

        Запрос выделен отдельно, потому что значение нужно свежим на каждый
        запрос — в том числе когда учётка взята из кэша в памяти процесса.
        Если читать его из кэша, украденный токен продолжает действовать до
        `auth_cache_ttl` секунд после смены пароля, то есть механизм срочного
        отзыва сессий перестаёт быть срочным.

        Стоимость — выборка одной колонки по первичному ключу. Колонка
        объявлена `deferred`, поэтому читаем её напрямую, без загрузки User.
        """
        if not db_features.password_changed_at:
            return None
        result = await self.session.execute(
            select(User.password_changed_at).where(User.id == user_id)
        )
        return result.scalar_one_or_none()

    async def get_permission_by_id(self, permission_id: int) -> Optional[UserPermission]:
        result = await self.session.execute(
            select(UserPermission).where(UserPermission.id == permission_id)
        )
        return result.scalars().first()

    async def get_session_scan_zones(self, session_id: int) -> list[dict]:
        if not settings.scan_zone_columns:
            return []
        result = await self.session.execute(
            select(UserPermission.scan_zone)
            .where(UserPermission.scan_zone["session_ids"].contains([session_id]))
            .order_by(UserPermission.id)
        )
        return [zone for zone in result.scalars().all() if zone]
