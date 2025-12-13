from aiogram import Bot, Dispatcher
import asyncio
from dotenv import load_dotenv
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.date import DateTrigger
from bot.handlers import router, schedule_distribution, close_registration
from bot.db import init_db
import os
from datetime import datetime


async def main():
    load_dotenv()
    bot_token = os.getenv("BOT_TOKEN")

    CLOSE_REGISTRATION = os.getenv("CLOSE_REGISTRATION", "2025-12-18 14:00:00")
    CLOSE_REGISTRATION = datetime.strptime(CLOSE_REGISTRATION, "%Y-%m-%d %H:%M:%S")

    DISTRIBUTION_DATETIME = os.getenv("DISTRIBUTION_DATETIME", "2025-12-18 18:00:00")
    DISTRIBUTION_DATETIME = datetime.strptime(DISTRIBUTION_DATETIME, "%Y-%m-%d %H:%M:%S")

    # Инициализация базы данных
    await init_db()

    # Бот и диспетчер
    bot = Bot(token=bot_token)
    dp = Dispatcher()
    dp.include_router(router)

    # Планировщик
    scheduler = AsyncIOScheduler()
    scheduler.add_job(close_registration, DateTrigger(run_date=CLOSE_REGISTRATION), args=[bot])
    scheduler.add_job(schedule_distribution, DateTrigger(run_date=DISTRIBUTION_DATETIME), args=[bot])
    scheduler.start()

    print("Бот запущен.")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
