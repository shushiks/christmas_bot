from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

def delete_data_kb():
    kb = InlineKeyboardMarkup()
    kb.add(InlineKeyboardButton(text="Удалить данные", callback_data="delete_me"))
    kb.add(InlineKeyboardButton(text="QR ссылка", url="https://t.me/NewYearAtCUBot?start=start"))
    return kb
