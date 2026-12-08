from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.types import InlineKeyboardMarkup

def delete_data_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="Удалить данные", callback_data="delete_me")
    return builder.as_markup()

def gender_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="Мужчина", callback_data="gender_man")
    builder.button(text="Женщина", callback_data="gender_woman")
    return builder.as_markup()

def moderation_kb(application_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Одобрить",callback_data=f"application_approve_{application_id}")
    builder.button(text="❌ Не одобрить",callback_data=f"application_reject_{application_id}")
    return builder.as_markup()

def gift_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="🎁 Принёс подарок", callback_data="gift_brought")
    return builder.as_markup()
