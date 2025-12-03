from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from bot.db import SessionLocal, add_or_update_santa_user, delete_santa_user, get_all_santa_users
from bot.keyboards import delete_data_kb
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from aiogram import Bot

router = Router()

class Form(StatesGroup):
    gender = State()
    hobby = State()

# --- /start ---
@router.message(Command("start"))
async def start_cmd(message: Message, state: FSMContext):
    telegram_id = message.from_user.id
    async with SessionLocal() as session:
        user = await get_all_santa_users(session)
        exists = any(u.telegram_id == telegram_id for u in user)
        if exists:
            await message.answer("Ты уже зарегистрирован! Если хочешь изменить данные, удали их.", reply_markup=delete_data_kb())
            return
    await state.set_state(Form.gender)
    await message.answer("Укажи свой пол:")

@router.message(Form.gender)
async def get_gender(message: Message, state: FSMContext):
    await state.update_data(gender=message.text)
    await state.set_state(Form.hobby)
    await message.answer("Укажи свои увлечения:")

@router.message(Form.hobby)
async def get_hobby(message: Message, state: FSMContext):
    data = await state.get_data()
    gender = data['gender']
    hobbies = message.text
    telegram_id = message.from_user.id

    # TODO: здесь должен быть SELECT из старой БД для fio, role, team_id, is_accepted
    # Заглушка:
    fio = message.from_user.full_name
    role = 'default'
    team_id = 1

    async with SessionLocal() as session:
        await add_or_update_santa_user(session, telegram_id, fio, role, team_id, gender, hobbies)
    await state.clear()
    await message.answer("Данные сохранены!", reply_markup=delete_data_kb())

# --- DELETE ---
@router.callback_query(lambda c: c.data == "delete_me")
async def delete_me(call: CallbackQuery):
    telegram_id = call.from_user.id
    async with SessionLocal() as session:
        await delete_santa_user(session, telegram_id)
    await call.answer("Удалено")
    await call.message.answer("Данные удалены. Введите /start заново.")

# --- /help ---
@router.message(Command("help"))
async def help_cmd(message: Message):
    await message.answer("Привет! Если есть вопросы — пиши @shushiks или @Monchik_osn")

# --- /distribution ---
@router.message(Command("distribution"))
async def distribution_cmd(message: Message, bot: Bot):
    telegram_id = message.from_user.id

    # TODO: проверить роль через старую БД, разрешить только pointer/admin

    async with SessionLocal() as session:
        users = await get_all_santa_users(session)
        if len(users) < 2:
            await message.answer("Недостаточно участников для распределения")
            return

        # Циклическое распределение
        for i, user in enumerate(users):
            target = users[(i+1)%len(users)]
            # Проверка, что team_id не совпадает (если последний совпадает с первым, TODO)
            text = (
                f"🎁 Твой получатель:\n"
                f"ID: {target.id}\n"
                f"Роль: {target.role}\n"
                f"Пол: {target.gender}\n"
                f"Увлечения: {target.hobbies}"
            )
            try:
                await bot.send_message(user.telegram_id, text)
            except Exception as e:
                print(f"Ошибка отправки {user.telegram_id}: {e}")

    await message.answer("Распределение завершено, сообщения отправлены.")
