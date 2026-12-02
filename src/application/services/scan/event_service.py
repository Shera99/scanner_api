from datetime import datetime

from src.application.repositories.session import AbstractSessionRepository
from src.application.repositories.ticket import AbstractTicketRepository
from src.application.schemas.response import EventListItem, EventListResponse
from src.core.config import settings
from src.core.entities.zone import ScanZone, zone_for_session
from src.infrastructure.database.models.user import UserPermission


class EventService:

    def __init__(
        self,
        session_repo: AbstractSessionRepository,
        ticket_repo: AbstractTicketRepository,
    ):
        self.session_repo = session_repo
        self.ticket_repo = ticket_repo

    async def get_events_for_permission(
        self,
        permission: UserPermission,
        account_zone: ScanZone | None = None,
    ) -> EventListResponse:
        current_time = datetime.utcnow()
        start_time = current_time.replace(hour=0, minute=0, second=0, microsecond=0)
        end_time = current_time.replace(hour=23, minute=59, second=59, microsecond=999999)

        sessions = await self.session_repo.get_sessions_for_permission(
            permission=permission,
            start_time=start_time,
            end_time=end_time,
        )

        # Зона учётки действует не на каждом сеансе, поэтому наборов счётчиков
        # два: по зоне и без неё. Каждый берём одним запросом.
        #
        # Раньше здесь был запрос на каждый сеанс с зоной: 30 сеансов — 30
        # последовательных агрегатов по order_items, у зоны по секторам ещё и с
        # подзапросом по всем местам сеанса, и всё это на одном соединении из
        # пула. Именно этот эндпоинт отвечал 18 секунд в продакшене.
        zones = {s.id: zone_for_session(s.id, account_zone) for s in sessions}
        zoned_ids = [sid for sid, (zone, _) in zones.items() if zone is not None]
        plain_ids = [sid for sid, (zone, _) in zones.items() if zone is None]

        counts_map = await self.ticket_repo.get_ticket_counts_batch(plain_ids)
        if zoned_ids:
            # zone_for_session без requested_zone отдаёт одну и ту же зону
            # учётки, поэтому на весь набор хватает одного запроса.
            counts_map.update(await self.ticket_repo.get_ticket_counts_batch(
                zoned_ids, zones[zoned_ids[0]][0],
            ))

        events = []
        for session in sessions:
            event = session.event
            if not event:
                continue

            zone, zone_locked = zones[session.id]
            counts = counts_map.get(session.id, {})

            event_item = EventListItem(
                id=session.id,
                event_id=event.id,
                event_name=event.title,
                category_id=event.category_id if hasattr(event, "category_id") else None,
                category_name=event.category.title if hasattr(event, "category") and event.category else None,
                image=f"{settings.storage_url}{event.image_path}" if hasattr(event, "image_path") and event.image_path else None,
                date_time=session.date_time,
                all_count=counts.get("all_count", 0),
                scan_count=counts.get("scan_count", 0),
                theater_name=event.theater.title if hasattr(event, "theater") and event.theater else None,
                address=event.theater.address.title if hasattr(event, "theater") and event.theater and hasattr(event.theater, "address") and event.theater.address else None,
                inCount=counts.get("in_count", 0),
                outCount=counts.get("out_count", 0),
                zone=zone,
                zone_locked=zone_locked,
            )
            events.append(event_item)

        return EventListResponse(events=events)
