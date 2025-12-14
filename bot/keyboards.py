from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.types import InlineKeyboardMarkup

def delete_data_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="Удалить данные", callback_data="delete_me")
    builder.button(text="QR ссылка", url="https://t.me/NewYearAtCUBot?start=start")
    return builder.as_markup()

def gender_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="Мужчина", callback_data="gender_man")
    builder.button(text="Женщина", callback_data="gender_woman")
    return builder.as_markup()

def moderation_kb(telegram_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Одобрить",callback_data=f"approve_{telegram_id}")
    builder.button(text="❌ Не одобрить",callback_data=f"reject_{telegram_id}")
    return builder.as_markup()