from abc import ABC, abstractmethod
from datetime import datetime
from typing import Optional, TYPE_CHECKING

from src.application.repositories.base import IBaseRepository
from src.core.enums.user import UserPermissionRoleEnum

if TYPE_CHECKING:
    from src.infrastructure.database.models.user import User, UserPermission


SCANNER_ROLES = [
    UserPermissionRoleEnum.super_admin,
    UserPermissionRoleEnum.admin,
    UserPermissionRoleEnum.manager,
    UserPermissionRoleEnum.controller,
]

FULL_ACCESS_ROLES = [
    UserPermissionRoleEnum.super_admin,
    UserPermissionRoleEnum.admin,
    UserPermissionRoleEnum.manager,
]


class AbstractUserRepository(IBaseRepository["User"], ABC):

    @abstractmethod
    async def get_by_email(self, email: str) -> Optional["User"]:
        raise NotImplementedError

    @abstractmethod
    async def get_by_email_strict(self, email: str) -> "User":
        raise NotImplementedError

    @abstractmethod
    async def get_by_phone_number(self, phone_number: str) -> Optional["User"]:
        raise NotImplementedError

    @abstractmethod
    async def get_by_uuid(self, uuid: str) -> Optional["User"]:
        raise NotImplementedError

    @abstractmethod
    async def get_password_changed_at(self, user_id: int) -> Optional["datetime"]:
        """Когда пользователь последний раз менял пароль.

        Отдельный дешёвый запрос по первичному ключу: значение нужно свежим на
        каждый запрос, даже когда учётка взята из кэша, иначе украденный токен
        продолжает работать после смены пароля.
        """
        raise NotImplementedError

    @abstractmethod
    async def find_scanner_permission_by_scope(
        self,
        user_id: int,
        role: UserPermissionRoleEnum,
        event_id: int | None,
        organization_id: int | None,
        theater_id: int | None,
        country_id: int | None,
    ) -> Optional["UserPermission"]:
        """Право сканера с ровно такой ролью и областью.

        Нужно, когда право из токена исчезло: подставлять можно только
        равнозначное, иначе область видимости расширяется. Отличается от
        `get_scanner_permission` тем, что ищет совпадение, а не право с
        наивысшим приоритетом роли.
        """
        raise NotImplementedError

    @abstractmethod
    async def get_scanner_permission(
        self, user_id: int,
    ) -> Optional["UserPermission"]:
        raise NotImplementedError

    @abstractmethod
    async def get_permission_by_id(self, permission_id: int) -> Optional["UserPermission"]:
        raise NotImplementedError

    @abstractmethod
    async def get_session_scan_zones(self, session_id: int) -> list[dict]:
        """Зоны, назначенные контролёрам на этот сеанс (сырой JSON из учёток)."""
        raise NotImplementedError
