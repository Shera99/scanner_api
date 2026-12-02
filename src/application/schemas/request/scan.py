"""Scan request schemas."""
from typing import Annotated

from pydantic import BaseModel, EmailStr, Field

from src.core.entities import ScanType, ScanZone

# Границы клиентского ввода. Значения с запасом к реальным: у самой большой
# арены секторов десятки, типов билетов единицы. Смысл не в точной подгонке,
# а в том, чтобы размер запроса не задавал клиент.
MAX_ZONE_IDS = 200          # элементов в списке зоны (сеансы, секторы, типы, области)
MAX_ZONE_OPTION_IDS = 50    # доп. опций сеанса в зоне
MAX_SECTOR_LENGTH = 64      # символов в названии сектора
MAX_TICKET_CODE_LENGTH = 64  # символов в коде QR и в серийном номере билета


class ScanZoneRequest(ScanZone):
    """Зона, пришедшая от приложения в /check, — с границами размера.

    Зачем отдельный класс, а не ограничения в самом `ScanZone`: тот же класс
    разбирает зону, настроенную в админке (`ScanZone.parse`), и там ограничение
    сработало бы иначе — `parse` гасит любую ошибку валидации и возвращает
    `None`, то есть большая, но законная зона организатора молча перестала бы
    ограничивать вход. Поэтому границы стоят только на недоверенном пути: на
    теле запроса. Клиент получает 422, администратор — работающую зону.

    Без границ списки уходили прямо в `IN`-условия SQL и в `scan_logs.payload`:
    одна учётка контролёра могла прислать сотни тысяч элементов и получить
    мегабайтный запрос, который Postgres обязан разобрать и спланировать,
    занимая соединение из пула.
    """
    title: str | None = Field(
        None,
        max_length=120,
        description="Название зоны для экрана сканера",
        examples=["Сектор A, вход 2"],
    )
    session_ids: list[int] = Field(
        default_factory=list,
        max_length=MAX_ZONE_IDS,
        description=f"Сеансы, на которых зона действует (не больше {MAX_ZONE_IDS}). Пусто — на всех",
        examples=[[4471]],
    )
    sectors: list[Annotated[str, Field(max_length=MAX_SECTOR_LENGTH)]] = Field(
        default_factory=list,
        max_length=MAX_ZONE_IDS,
        description=(
            f"Билеты с местом в этих секторах: не больше {MAX_ZONE_IDS} названий "
            f"по {MAX_SECTOR_LENGTH} символов. Пустая строка — места без сектора"
        ),
        examples=[["A", "B"]],
    )
    type_ids: list[int] = Field(
        default_factory=list,
        max_length=MAX_ZONE_IDS,
        description=f"Билеты этих типов, ticket_types.id (не больше {MAX_ZONE_IDS})",
        examples=[[12, 13]],
    )
    area_ids: list[int] = Field(
        default_factory=list,
        max_length=MAX_ZONE_IDS,
        description=f"Билеты этих областей схемы, ticket_areas.id (не больше {MAX_ZONE_IDS})",
        examples=[[320]],
    )
    option_ids: list[int] = Field(
        default_factory=list,
        max_length=MAX_ZONE_OPTION_IDS,
        description=f"Доп. опции сеанса, session_options.id (не больше {MAX_ZONE_OPTION_IDS})",
        examples=[[4]],
    )


class ScanCheckData(BaseModel):
    """Тело запроса сканирования: какой билет, на каком сеансе, вход или выход."""
    session_id: int = Field(..., description="ID сеанса", examples=[4471])
    type: ScanType = Field(..., description="Тип скана: вход (entry) или выход (exit)")
    code: str | None = Field(
        None,
        max_length=MAX_TICKET_CODE_LENGTH,
        description="Зашифрованный код билета из QR. Либо он, либо `no_code`",
        examples=["HUT6SDDN"],
    )
    no_code: str | None = Field(
        None,
        max_length=MAX_TICKET_CODE_LENGTH,
        description="Серийный номер билета, введённый вручную. Либо он, либо `code`",
        examples=["AG518002"],
    )
    zone: ScanZoneRequest | None = Field(
        None,
        description="Зона, выбранная контролёром в приложении. Не учитывается, если зона закреплена за учёткой",
    )


class ScanCheckRequest(BaseModel):
    """Scan check request schema."""
    data: ScanCheckData = Field(..., description="Scan check data")


class TicketListQuery(BaseModel):
    """Query parameters for ticket list."""
    type: str | None = Field(None, description="Filter by scan status: scanned or notScanned")
    email: str | None = Field(None, description="Filter by user email")


class TicketSearchRequest(BaseModel):
    """Ticket search by number request."""
    session_id: int = Field(..., description="Session ID")
    ticket_number: str = Field(..., description="Ticket serial number")


class TicketSearchByMailRequest(BaseModel):
    """Ticket search by email request."""
    session_id: int = Field(..., description="Session ID")
    email: EmailStr = Field(..., description="User email")
