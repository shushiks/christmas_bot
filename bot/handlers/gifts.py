import logging

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from bot.config import Settings
from bot.db import Database
from bot.gift_intake import GiftResult, gift_status, submit_gift

router = Router()
logger = logging.getLogger(__name__)


class GiftForm(StatesGroup):
    photo = State()


STATUS_TEXT = {
    GiftResult.NOT_ASSIGNED: "Сдать подарок можно после участия в жеребьёвке.",
    GiftResult.ALREADY_SUBMITTED: "Фото твоего подарка уже передано организаторам ✅",
    GiftResult.SUBMITTED: "Фото передано организаторам. Подарок отмечен как сданный ✅",
}


@router.callback_query(F.data == "gift_brought", F.message.chat.type == "private")
async def request_photo(call: CallbackQuery, state: FSMContext, database: Database):
    status = await gift_status(database, call.from_user.id)
    if status:
        await call.answer(STATUS_TEXT[status], show_alert=True)
        return
    await state.set_state(GiftForm.photo)
    await call.answer()
    await call.message.answer("Пришли одно фото подарка. Чтобы отменить отправку, введи /cancel.")


@router.message(GiftForm.photo, Command("cancel"), F.chat.type == "private")
async def cancel_photo(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Отправка фото отменена.")


@router.message(GiftForm.photo, F.chat.type == "private", F.photo)
async def receive_photo(message: Message, state: FSMContext, database: Database, settings: Settings):
    telegram_id = message.from_user.id
    photo_file_id = message.photo[-1].file_id

    async def publish_photo():
        sent = await message.bot.send_photo(
            settings.gift_chat_id,
            photo_file_id,
            caption=f"🎁 Подарок принесён\nTelegram ID дарителя: {telegram_id}",
        )
        return sent.message_id

    try:
        result = await submit_gift(database, telegram_id, photo_file_id, publish_photo)
    except TelegramAPIError as error:
        logger.warning("Gift photo delivery failed: %s", type(error).__name__)
        await message.answer("Фото пока не дошло до организаторов. Попробуй отправить его чуть позже.")
        return

    await state.clear()
    await message.answer(STATUS_TEXT[result])


@router.message(GiftForm.photo, F.chat.type == "private", ~F.text.startswith("/"))
async def explain_photo(message: Message):
    await message.answer("Пришли изображение как фото, чтобы бот мог его принять.")
