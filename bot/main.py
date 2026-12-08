import asyncio
import logging
from datetime import datetime

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import SimpleEventIsolation
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from bot.config import Settings
from bot.db import Database
from bot.handlers import admin, gifts, registration
from bot.schedule import run_due_jobs


async def main():
    logging.basicConfig(level=logging.INFO)
    settings = Settings.from_env()
    database = Database(settings.database_url, santa_schema=settings.santa_db_schema)
    try:
        await database.initialize()
        async with Bot(token=settings.bot_token).context() as bot:
            dispatcher = Dispatcher(events_isolation=SimpleEventIsolation())
            dispatcher.include_routers(admin.router, gifts.router, registration.router)
            scheduler = AsyncIOScheduler(timezone=settings.distribution_at.tzinfo)
            scheduler.add_job(
                run_due_jobs,
                "interval",
                seconds=60,
                args=[bot, database, settings],
                next_run_time=datetime.now(settings.distribution_at.tzinfo),
                max_instances=1,
                coalesce=True,
            )
            scheduler.start()
            try:
                await dispatcher.start_polling(bot, database=database, settings=settings, close_bot_session=False)
            finally:
                scheduler.shutdown(wait=False)
    finally:
        await database.close()


if __name__ == "__main__":
    asyncio.run(main())
