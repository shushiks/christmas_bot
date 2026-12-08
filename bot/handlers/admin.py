from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import BufferedInputFile, Message

from bot.config import Settings
from bot.db import Database
from bot.exports import export_participants

router = Router()


@router.message(Command("export_csv"), F.chat.type == "private")
async def export_csv(message: Message, database: Database, settings: Settings):
    if message.from_user.id not in settings.export_admin_ids:
        await message.answer("Экспорт доступен организаторам.")
        return
    contents = await export_participants(database)
    await message.answer_document(BufferedInputFile(contents, filename="secret-santa.csv"))
