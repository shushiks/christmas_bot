from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.types import InlineKeyboardMarkup

def delete_data_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="Удалить данные", callback_data="delete_me")
    builder.button(text="QR ссылка", url="https://t.me/NewYearAtCUBot?start=start")
    builder.adjust(1)  # 1 кнопка на ряд
    return builder.as_markup()
