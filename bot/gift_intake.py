from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from enum import Enum

from bot.db import Database, GiftSubmission, get_assigned_participant


class GiftResult(Enum):
    NOT_ASSIGNED = "not_assigned"
    ALREADY_SUBMITTED = "already_submitted"
    SUBMITTED = "submitted"


async def gift_status(database: Database, telegram_id: int) -> GiftResult | None:
    async with database.sessions() as session:
        participant = await get_assigned_participant(session, telegram_id)
        if participant is None:
            return GiftResult.NOT_ASSIGNED
        if await session.get(GiftSubmission, participant.id):
            return GiftResult.ALREADY_SUBMITTED
    return None


async def submit_gift(
    database: Database,
    telegram_id: int,
    photo_file_id: str,
    publish_photo: Callable[[], Awaitable[int]],
) -> GiftResult:
    async with database.sessions.begin() as session:
        participant = await get_assigned_participant(session, telegram_id, for_update=True)
        if participant is None:
            return GiftResult.NOT_ASSIGNED
        if await session.get(GiftSubmission, participant.id):
            return GiftResult.ALREADY_SUBMITTED
        message_id = await publish_photo()
        session.add(GiftSubmission(
            participant_id=participant.id,
            photo_file_id=photo_file_id,
            submitted_at=datetime.now(timezone.utc),
            staff_message_id=message_id,
        ))
    return GiftResult.SUBMITTED
