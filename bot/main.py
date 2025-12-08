from aiogram import Bot, Dispatcher
import asyncio

from dotenv import load_dotenv

from bot.handlers import router, schedule_distribution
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
    dist_str = os.getenv("DISTRIBUTION_DATETIME", "2025-12-19 18:00:00")
    DISTRIBUTION_DATETIME = datetime.strptime(dist_str, "%Y-%m-%d %H:%M:%S")

    # запускаем автоматическое распределение
    asyncio.create_task(schedule_distribution(bot, DISTRIBUTION_DATETIME))

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())

