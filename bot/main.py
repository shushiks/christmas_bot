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

    # Таймеры
    dist_str = os.getenv("DISTRIBUTION_DATETIME")
    DISTRIBUTION_DATETIME = datetime.strptime(dist_str, "%Y-%m-%d %H:%M:%S")
    close_str = os.getenv("CLOSE_REGISTRATION")
    CLOSE_REGISTRATION = datetime.strptime(close_str, "%Y-%m-%d %H:%M:%S")

    # Запуск задач в уже работающем event loop
    asyncio.create_task(close_registration(bot, CLOSE_REGISTRATION))
    asyncio.create_task(schedule_distribution(bot, DISTRIBUTION_DATETIME))

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
