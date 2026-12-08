import asyncio
import csv
import os
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from io import StringIO
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from aiogram import Bot, Dispatcher
from aiogram.client.session.base import BaseSession
from aiogram.fsm.storage.memory import SimpleEventIsolation
from aiogram.methods import AnswerCallbackQuery, SendDocument, SendMessage, SendPhoto
from aiogram.types import Update
from sqlalchemy import select
from sqlalchemy.schema import DropSchema

from bot.config import Settings
from bot.db import Database, Distribution, GiftSubmission, ParticipantTelegramProfile, PendingApplication, SecretSantaUser
from bot.gift_intake import GiftResult, submit_gift
from bot.handlers import admin, gifts, registration
from bot.schedule import run_due_jobs


EVENT_ENV = {
    "BOT_TOKEN": "123456:test-token",
    "DB_URL": "postgresql+asyncpg://test:test@localhost/test",
    "MODERATOR_CHAT_ID": "-100100",
    "GIFT_CHAT_ID": "-100200",
    "EXPORT_ADMIN_IDS": "101, 202",
    "CLOSE_REGISTRATION": "2026-12-18 14:00:00",
    "DISTRIBUTION_DATETIME": "2026-12-18 18:00:00",
    "GIFT_DEADLINE": "2026-12-25 16:00:00",
}


def make_settings():
    with patch.dict(os.environ, EVENT_ENV, clear=True), patch("bot.config.load_dotenv"):
        return Settings.from_env()


class SettingsTests(unittest.TestCase):
    def test_deadline_and_registration_survive_restart(self):
        settings = make_settings()
        self.assertEqual(settings.gift_deadline - settings.reminder_at, timedelta(days=3))
        self.assertEqual(settings.reminder_at.strftime("%d.%m %H:%M %z"), "22.12 16:00 +0300")
        self.assertTrue(settings.registration_is_open(settings.close_registration_at - timedelta(seconds=1)))
        self.assertFalse(make_settings().registration_is_open(settings.close_registration_at))

    def test_chat_and_export_access_are_explicit(self):
        with patch.dict(os.environ, {**EVENT_ENV, "EXPORT_ADMIN_IDS": "@shushiks"}, clear=True):
            with self.assertRaises(ValueError):
                Settings.from_env()
        with patch.dict(os.environ, {**EVENT_ENV, "GIFT_CHAT_ID": EVENT_ENV["MODERATOR_CHAT_ID"]}, clear=True):
            with self.assertRaisesRegex(ValueError, "must be different"):
                Settings.from_env()


class FakeTelegram(BaseSession):
    def __init__(self):
        super().__init__()
        self.calls = []

    async def close(self):
        pass

    async def make_request(self, bot, method, timeout=None):
        self.calls.append(method)
        return SimpleNamespace(message_id=321)

    async def stream_content(self, *args, **kwargs):
        raise AssertionError("Photos should be reused by Telegram file ID")
        yield b""


@unittest.skipUnless(os.getenv("TEST_DB_URL"), "Set TEST_DB_URL for PostgreSQL integration tests")
class BotIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.schema = "santa_test_" + uuid4().hex
        self.database = Database(
            os.environ["TEST_DB_URL"], santa_schema=self.schema,
        )
        self.settings = make_settings()
        self.addAsyncCleanup(self.drop_schema)
        await self.database.initialize()

    async def drop_schema(self):
        try:
            async with self.database.engine.begin() as conn:
                await conn.execute(DropSchema(self.schema, cascade=True, if_exists=True))
        finally:
            await self.database.close()

    async def seed(self):
        async with self.database.sessions.begin() as session:
            participants = [
                SecretSantaUser(
                    telegram_id=user_id, fio=name, role="Студент", team_id=1,
                    gender="Мужчина", hobbies=hobbies,
                )
                for user_id, name, hobbies in [
                    (101, "Иван", " =2+2"),
                    (202, "Пётр", "Чтение, музыка"),
                    (303, "Семён", "Кино"),
                ]
            ]
            session.add_all(participants)
            await session.flush()
            session.add(ParticipantTelegramProfile(participant_id=participants[0].id, username="santa_example"))
            session.add(PendingApplication(participant_id=participants[2].id))

    async def test_schedule_is_repeatable_and_reminds_only_outstanding_givers(self):
        await self.seed()
        bot = SimpleNamespace(send_message=AsyncMock())
        close = self.settings.close_registration_at
        await run_due_jobs(bot, self.database, self.settings, now=close)
        await run_due_jobs(bot, self.database, self.settings, now=close)
        self.assertEqual(bot.send_message.await_count, 3)
        bot.send_message.reset_mock()
        draw = self.settings.distribution_at
        await run_due_jobs(bot, self.database, self.settings, now=draw)
        await run_due_jobs(bot, self.database, self.settings, now=draw)
        self.assertCountEqual([c.args[0] for c in bot.send_message.await_args_list], [101, 202])
        async with self.database.sessions() as session:
            assignments = (await session.scalars(select(Distribution))).all()
            self.assertEqual(len(assignments), 2)
            self.assertTrue(all(row.from_id != row.to_id for row in assignments))
        self.assertEqual(await submit_gift(self.database, 101, "photo-id", AsyncMock(return_value=4)), GiftResult.SUBMITTED)
        bot.send_message.reset_mock()
        reminder = self.settings.reminder_at
        await run_due_jobs(bot, self.database, self.settings, now=reminder - timedelta(seconds=1))
        self.assertEqual(bot.send_message.await_count, 0)
        await run_due_jobs(bot, self.database, self.settings, now=reminder)
        await run_due_jobs(bot, self.database, self.settings, now=reminder + timedelta(minutes=5))
        self.assertEqual(bot.send_message.await_count, 1)
        self.assertIn("Не забудь принести подарок", bot.send_message.await_args.args[1])
        self.assertEqual(bot.send_message.await_args.args[0], 202)

    async def test_gift_retry_and_concurrent_photos(self):
        await self.seed()
        bot = SimpleNamespace(send_message=AsyncMock())
        await run_due_jobs(bot, self.database, self.settings, now=self.settings.distribution_at)
        broken = AsyncMock(side_effect=RuntimeError("Telegram unavailable"))
        with self.assertRaisesRegex(RuntimeError, "Telegram unavailable"):
            await submit_gift(self.database, 101, "photo", broken)
        publish = AsyncMock(return_value=10)
        results = await asyncio.gather(
            submit_gift(self.database, 101, "photo-a", publish),
            submit_gift(self.database, 101, "photo-b", publish),
        )
        self.assertCountEqual(results, [GiftResult.SUBMITTED, GiftResult.ALREADY_SUBMITTED])
        publish.assert_awaited_once()
        self.assertEqual(await submit_gift(self.database, 303, "photo", publish), GiftResult.NOT_ASSIGNED)

    async def test_telegram_routes_register_and_moderate_locally_export_privately_and_route_photo(self):
        await self.seed()
        transport = FakeTelegram()
        async with Bot(self.settings.bot_token, session=transport).context() as bot:
            await run_due_jobs(bot, self.database, self.settings, now=self.settings.distribution_at)
            transport.calls.clear()
            dp = Dispatcher(events_isolation=SimpleEventIsolation())
            dp.include_routers(admin.router, gifts.router, registration.router)

            def chat(user_id, group=False):
                return {"id": -100300 if group else user_id, "type": "supergroup" if group else "private"}

            def user(user_id):
                return {"id": user_id, "first_name": "Test", "is_bot": False}

            def message(user_id, payload, group=False):
                return {"chat": chat(user_id, group), "from": user(user_id), "message_id": 1,
                        "date": int(datetime.now(timezone.utc).timestamp()), **payload}

            async def feed(payload, settings=None):
                return await dp.feed_update(
                    bot, Update.model_validate({"update_id": 1, **payload}),
                    database=self.database, settings=settings or self.settings,
                )

            now = datetime.now(timezone.utc)
            open_settings = replace(
                self.settings, close_registration_at=now + timedelta(hours=1),
                distribution_at=now + timedelta(hours=2),
            )
            await feed({"message": message(404, {"text": "/start"})}, open_settings)
            self.assertIn("имя", transport.calls[-1].text.lower())
            for text in ("Ирина Петрова", "Студент", "/skip", "Книги"):
                await feed({"message": message(404, {"text": text})}, open_settings)
            new_user = {**user(404), "username": "fresh_santa"}
            await feed({"callback_query": {
                "data": "gender_woman", "from": new_user, "id": "test-reg", "chat_instance": "test",
                "message": message(404, {"text": "Пол"}),
            }}, open_settings)
            self.assertEqual(transport.calls[-2].chat_id, self.settings.moderator_chat_id)
            self.assertIn("Ирина Петрова", transport.calls[-2].text)
            moderation_message = transport.calls[-2]
            self.assertIn("анкета", transport.calls[-1].text.lower())
            transport.calls.clear()

            await feed({"message": message(999, {"text": "/export_csv"})})
            self.assertEqual(len(transport.calls), 1)
            self.assertIsInstance(transport.calls[0], SendMessage)
            await feed({"message": message(101, {"text": "/export_csv"}, group=True)})
            self.assertEqual(len(transport.calls), 1)
            await feed({"message": message(101, {"text": "/export_csv"})})
            self.assertIsInstance(transport.calls[-1], SendDocument)
            self.assertEqual(transport.calls[-1].chat_id, 101)
            await feed({"callback_query": {
                "data": "gift_brought", "from": user(101), "id": "test", "chat_instance": "test",
                "message": message(101, {"text": "Результат жеребьёвки"}),
            }})
            self.assertIsInstance(transport.calls[-2], AnswerCallbackQuery)
            await feed({"message": message(101, {"photo": [
                {"file_id": "photo", "file_unique_id": "unique-photo", "width": 100, "height": 100},
            ]})})
            self.assertIsInstance(transport.calls[-2], SendPhoto)
            self.assertEqual(transport.calls[-2].chat_id, self.settings.gift_chat_id)
            self.assertEqual(transport.calls[-2].photo, "photo")
            self.assertIn("Telegram ID дарителя: 101", transport.calls[-2].caption)
            async with self.database.sessions() as session:
                self.assertIsNotNone(await session.scalar(select(GiftSubmission.submitted_at)))
            await feed({"message": message(101, {"text": "/export_csv"})})
            csv_content = transport.calls[-1].document.data.decode("utf-8-sig")
            rows = {r["telegram_id"]: r for r in csv.DictReader(StringIO(csv_content))}
            self.assertEqual(rows["101"]["gift_submitted"], "yes")
            self.assertEqual(rows["101"]["username"], "santa_example")
            self.assertEqual(rows["101"]["receiver_telegram_id"], "202")
            self.assertEqual(rows["101"]["hobbies"], "' =2+2")
            self.assertEqual(rows["202"]["gift_submitted"], "no")
            self.assertEqual(rows["303"]["application_status"], "pending")
            self.assertEqual(rows["404"]["name"], "Ирина Петрова")
            self.assertEqual(rows["404"]["username"], "fresh_santa")
            self.assertEqual(rows["404"]["team_id"], "")
            self.assertEqual(rows["404"]["application_status"], "pending")
            approve = moderation_message.reply_markup.inline_keyboard[0][0].callback_data
            await feed({"callback_query": {
                "data": approve, "from": user(101), "id": "test-approve", "chat_instance": "test",
                "message": {
                    **message(101, {"text": moderation_message.text}, group=True),
                    "chat": {"id": self.settings.moderator_chat_id, "type": "supergroup"},
                },
            }}, open_settings)
            self.assertEqual(transport.calls[-1].chat_id, 404)
            self.assertIn("одобрена", transport.calls[-1].text.lower())
