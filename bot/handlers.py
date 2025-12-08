from aiogram import Router, Bot
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from sqlalchemy import delete

from bot.db import SessionLocal, add_or_update_santa_user, delete_santa_user, get_all_santa_users, \
    get_santa_user_by_telegram, get_user_by_telegram_mock, get_user_by_telegram, Distribution
from bot.keyboards import delete_data_kb
router = Router()


distributions_flag = True
MODERATOR_CHAT_ID = -5075155656


class Form(StatesGroup):
    gender = State()
    hobby = State()




# --- /start ---
@router.message(Command("start"))
async def start_cmd(message: Message, state: FSMContext):
    telegram_id = message.from_user.id
    if distributions_flag:
        async with SessionLocal() as session:
            user = await get_santa_user_by_telegram(session, telegram_id)
            if user is not None:
                await message.answer(
                    "Ты уже зарегистрирован! Если хочешь изменить данные, удали их.",
                    reply_markup=delete_data_kb()
                )
                return
            pasha_user = await get_user_by_telegram_mock(None, telegram_id)
            if pasha_user is None or pasha_user.is_accepted=="False":
                await message.answer("Перейдите в бота @NewYearAtCUBot и зарегистрируйтесь")
            await state.update_data(
                fio=pasha_user.fio,
                role=pasha_user.role,
                team_id= pasha_user.team_id,
                telegram_id = telegram_id
            )
        await state.set_state(Form.gender)
        await message.answer("Укажи свой пол:")
    else:
        await message.answer("Регистрация закрыта")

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
    fio = data['fio']
    role = data['role']
    team_id = data['team_id']
    async with SessionLocal() as session:
        # Сохраняем временные данные ДО модерации
        await add_or_update_santa_user(
            session,
            telegram_id=telegram_id,
            fio=fio,
            role=role,
            team_id=team_id,
            gender=gender,
            hobbies=hobbies
        )
        await session.commit()


    text = (
        f"📝 Новый пользователь для добавления:\n\n"
        f"ФИО: {fio}\n"
        f"Роль: {role}\n"
        f"Команда: {team_id}\n"
        f"Телеграм: @{message.from_user.username}\n"
        f"Пол: {gender}\n"
        f"Увлечения: {hobbies}"
    )

    approve = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Одобрить", callback_data=f"approve_{telegram_id}"),
                InlineKeyboardButton(text="❌ Не одобрить", callback_data=f"reject_{telegram_id}")
            ]
        ]
    )

    '''async with SessionLocal() as session:
        await add_or_update_santa_user(session, telegram_id, fio, role, team_id, gender, hobbies)
    await state.clear()
    await message.answer("Данные сохранены!", reply_markup=delete_data_kb())'''

    await message.bot.send_message(chat_id=MODERATOR_CHAT_ID, text=text, reply_markup=approve)
    await state.clear()
    await message.answer("Ваши данные отправлены на модерацию. Ожидайте подтверждения.")


# --- Обработка кнопок модерации ---
@router.callback_query(lambda c: c.data.startswith(("approve_", "reject_")))
async def moderate_user(call: CallbackQuery):
    telegram_id = int(call.data.split("_")[1])
    action = call.data.split("_")[0]

    async with SessionLocal() as session:
        temp_data = await get_santa_user_by_telegram(session, telegram_id)

        if action == "approve":
            pasha_user = await get_user_by_telegram(session, telegram_id)

            if pasha_user:
                # Добавляем только нужные поля
                await add_or_update_santa_user(
                    session,
                    telegram_id=telegram_id,
                    fio=pasha_user.fio,
                    role=pasha_user.role,
                    team_id=pasha_user.team_id,
                    gender=getattr(temp_data, "gender", "не указан"),
                    hobbies=getattr(temp_data, "hobbies", "не указаны")
                )
            await call.bot.send_message(telegram_id, "Ваши данные одобрены и сохранены ✅", reply_markup=delete_data_kb())
        else:
            await delete_santa_user(session, telegram_id)
            await call.bot.send_message(telegram_id, "Ваши данные не прошли проверку ❌")
            await call.bot.send_message(telegram_id, "Данные не прошли проверку. Введите /start заново.")

    # Удаляем сообщение модерации
    await call.message.delete()

# --- DELETE ---
@router.callback_query(lambda c: c.data == "delete_me")
async def delete_me(call: CallbackQuery):
    telegram_id = call.from_user.id
    if distributions_flag:
        async with SessionLocal() as session:
            await delete_santa_user(session, telegram_id)
        await call.answer("Удалено")
        await call.message.answer("Данные удалены. Введите /start заново.")
    else:
        await call.answer("Распределение уже было, нельзя удалять свои данные")

# --- /help ---
@router.message(Command("help"))
async def help_cmd(message: Message):
    await message.answer("Привет! Если есть вопросы — пиши @shushiks или @Monchik_osn")


# --- /distribution ---
@router.message(Command("distribution"))
async def distribution_cmd(message: Message, bot: Bot):
    global distributions_flag
    distributions_flag = False
    telegram_id = message.from_user.id

    async with SessionLocal() as session:
        # Получаем пользователя, который запускает команду
        pasha_user = await get_user_by_telegram_mock(None, telegram_id)
        if not pasha_user or pasha_user.role not in ("pointer", "admin"):
            return await message.answer("У вас нет прав на распределение.")

        users = await get_all_santa_users(session)
        if len(users) < 2:
            return await message.answer("Недостаточно участников для распределения.")

        # Сортировка по id
        users.sort(key=lambda u: u.id)

        await session.execute(delete(Distribution))

        # Создание нового распределения и сохранение в памяти
        mapping = {}
        for i, giver in enumerate(users):
            receiver = users[(i + 1) % len(users)]
            session.add(Distribution(from_id=giver.id, to_id=receiver.id))
            mapping[giver.id] = receiver

        await session.commit()

        # Рассылка
        success = 0
        fails = []

        for giver in users:
            receiver = mapping[giver.id]
            text = (
                "🎁 *Твой получатель:*\n"
                f"ID: `{receiver.id}`\n"
                f"Роль: {receiver.role}\n"
                f"Пол: {receiver.gender}\n"
                f"Увлечения: {receiver.hobbies}"
            )
            try:
                await bot.send_message(chat_id=giver.telegram_id, text=text, parse_mode="Markdown")
                success += 1
            except Exception as e:
                print(f"Ошибка отправки {giver.telegram_id}: {e}")
                fails.append((giver.telegram_id, str(e)))

        await message.answer(f"Распределение завершено. Успешно: {success}, ошибок: {len(fails)}")