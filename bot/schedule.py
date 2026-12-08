import asyncio
import logging
from datetime import datetime, timedelta
from enum import Enum

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from sqlalchemy import select
from sqlalchemy.orm import aliased

from bot.config import Settings
from bot.db import Database, Distribution, GiftSubmission, NotificationDelivery, PendingApplication, SecretSantaUser
from bot.keyboards import gift_kb

logger = logging.getLogger(__name__)


class DeliveryResult(Enum):
    SENT = "sent"
    REJECTED = "rejected"
    RETRY = "retry"


async def run_due_jobs(bot: Bot, database: Database, settings: Settings, *, now=None):
    if now is None:
        now = datetime.now(settings.distribution_at.tzinfo)
    if settings.close_registration_at <= now < settings.distribution_at:
        await _notify_registration_closed(bot, database)
    if settings.distribution_at <= now < (settings.gift_deadline or settings.distribution_at + timedelta(days=1)):
        await _create_distribution(database)
        await _notify_assignments(bot, database, settings.moderator_chat_id)
    if settings.reminder_at and settings.reminder_at <= now < settings.gift_deadline:
        await _remind_about_gifts(bot, database, settings.gift_deadline)


async def _create_distribution(database: Database):
    async with database.sessions.begin() as session:
        if await session.scalar(select(Distribution.from_id).limit(1)) is not None:
            return

        participants = (await session.scalars(
            select(SecretSantaUser)
            .where(~SecretSantaUser.id.in_(select(PendingApplication.participant_id)))
            .order_by(SecretSantaUser.id)
        )).all()
        if len(participants) < 2:
            return

        for giver, receiver in zip(participants, [*participants[1:], participants[0]]):
            session.add(Distribution(from_id=giver.id, to_id=receiver.id))
            session.add(NotificationDelivery(kind="assignment", telegram_id=giver.telegram_id))


async def _notify_assignments(bot: Bot, database: Database, moderator_chat_id: int):
    receiver = aliased(SecretSantaUser)
    query = (
        select(NotificationDelivery.telegram_id, receiver)
        .join(SecretSantaUser, SecretSantaUser.telegram_id == NotificationDelivery.telegram_id)
        .join(Distribution, Distribution.from_id == SecretSantaUser.id)
        .join(receiver, receiver.id == Distribution.to_id)
        .where(NotificationDelivery.kind == "assignment", ~NotificationDelivery.processed)
    )
    async with database.sessions() as session:
        assignments = (await session.execute(query)).all()
    failures = []
    for telegram_id, recipient in assignments:
        text = (
            f"🎁 Твой получатель\nID: {recipient.id}\nРоль: {recipient.role[:300]}\n"
            f"Пол: {recipient.gender[:100]}\nУвлечения: {recipient.hobbies[:2500]}"
        )
        result = await _send(bot, telegram_id, text, reply_markup=gift_kb())
        if result is not DeliveryResult.RETRY:
            await _mark_processed(database, "assignment", telegram_id)
            if result is DeliveryResult.REJECTED:
                failures.append(str(telegram_id))
    for offset in range(0, len(failures), 100):
        batch = ", ".join(failures[offset:offset + 100])
        await _send(bot, moderator_chat_id, f"Не удалось доставить результаты. Telegram ID: {batch}")


async def _notify_registration_closed(bot: Bot, database: Database):
    async with database.sessions() as session:
        telegram_ids = (await session.scalars(
            select(SecretSantaUser.telegram_id).where(
                _has_no_processed_notification("registration_closed"),
            )
        )).all()
    for telegram_id in telegram_ids:
        result = await _send(bot, telegram_id, "Регистрация закрыта! Ожидай жеребьёвки 🎄")
        if result is not DeliveryResult.RETRY:
            await _mark_processed(database, "registration_closed", telegram_id)


async def _remind_about_gifts(bot: Bot, database: Database, deadline: datetime):
    async with database.sessions() as session:
        telegram_ids = (await session.scalars(
            select(SecretSantaUser.telegram_id)
            .join(Distribution, Distribution.from_id == SecretSantaUser.id)
            .outerjoin(GiftSubmission, GiftSubmission.participant_id == SecretSantaUser.id)
            .where(GiftSubmission.participant_id.is_(None), _has_no_processed_notification("gift_reminder"))
        )).all()
    text = f"🎁 Не забудь принести подарок до {deadline:%d.%m.%Y, %H:%M}."
    for telegram_id in telegram_ids:
        result = await _send(bot, telegram_id, text, reply_markup=gift_kb())
        if result is not DeliveryResult.RETRY:
            await _mark_processed(database, "gift_reminder", telegram_id)


def _has_no_processed_notification(kind: str):
    return ~SecretSantaUser.telegram_id.in_(
        select(NotificationDelivery.telegram_id).where(
            NotificationDelivery.kind == kind, NotificationDelivery.processed,
        )
    )


async def _mark_processed(database: Database, kind: str, telegram_id: int):
    async with database.sessions.begin() as session:
        delivery = await session.get(NotificationDelivery, (kind, telegram_id))
        if delivery is None:
            session.add(NotificationDelivery(kind=kind, telegram_id=telegram_id, processed=True))
        else:
            delivery.processed = True


async def _send(bot: Bot, chat_id: int, text: str, **kwargs) -> DeliveryResult:
    try:
        try:
            await bot.send_message(chat_id, text, **kwargs)
        except TelegramRetryAfter as error:
            await asyncio.sleep(error.retry_after)
            await bot.send_message(chat_id, text, **kwargs)
    except (TelegramForbiddenError, TelegramBadRequest) as error:
        logger.warning("Message to chat %s rejected: %s", chat_id, type(error).__name__)
        return DeliveryResult.REJECTED
    except TelegramAPIError as error:
        logger.warning("Message to chat %s delayed: %s", chat_id, type(error).__name__)
        return DeliveryResult.RETRY
    finally:
        await asyncio.sleep(0.05)
    return DeliveryResult.SENT
