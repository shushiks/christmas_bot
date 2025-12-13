from aiogram import Bot, Dispatcher
import asyncio

from dotenv import load_dotenv

from bot.handlers import router, schedule_distribution, close_registration
from bot.db import init_db
import os
from datetime import datetime


async def main():
    await init_db()
    load_dotenv()
    bot_token = os.getenv("BOT_TOKEN")
    bot = Bot(token=bot_token)
    dp = Dispatcher()
    dp.include_router(router)

    # Загружаем даты
    dist_str = os.getenv("DISTRIBUTION_DATETIME", "2025-12-18 18:00:00")
    distribution_datetime = datetime.strptime(dist_str, "%Y-%m-%d %H:%M:%S")

    close_str = os.getenv("CLOSE_REGISTRATION", "2025-12-18 14:00:00")
    close_registration_datetime = datetime.strptime(close_str, "%Y-%m-%d %H:%M:%S")

    # Запускаем задачи
    asyncio.create_task(close_registration(bot, close_registration_datetime))
    asyncio.create_task(schedule_distribution(bot, distribution_datetime))

    await dp.start_polling(bot)


