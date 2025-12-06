from aiogram import Bot, Dispatcher
import asyncio

from dotenv import load_dotenv

from bot.handlers import router
from bot.db import init_db
import os


async def main():
    await init_db()
    load_dotenv()
    bot_token = os.getenv("BOT_TOKEN")
    bot = Bot(token=bot_token)
    dp = Dispatcher()
    dp.include_router(router)


    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())


