from aiogram import Router, Bot
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from bot.db import SessionLocal, add_or_update_santa_user, delete_santa_user, get_all_santa_users, \
    get_santa_user_by_telegram, get_user_by_telegram, Distribution
from bot.keyboards import delete_data_kb, gender_kb, moderation_kb
import asyncio
from datetime import datetime
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError

router = Router()

distribution_flag = True
MODERATOR_CHAT_ID = -5075155656


class Form(StatesGroup):
    gender = State()
    hobby = State()


# --- /start ---
@router.message(Command("start"))
async def start_cmd(message: Message, state: FSMContext):
    global distribution_flag

    if not distribution_flag:
        return await message.answer(
            "Регистрация закрыта, распределение уже проведено 🎄"
        )
    telegram_id = message.from_user.id
    async with SessionLocal() as session:
        user = await get_santa_user_by_telegram(session, telegram_id)
        if user is not None:
            await message.answer("Ты уже зарегистрирован! Если хочешь изменить данные, удали их.", reply_markup=delete_data_kb())
            return
        pasha_user = await get_user_by_telegram(session, telegram_id)
        if pasha_user is None or pasha_user.is_accepted=="False":
            await message.answer(
                "Перейдите в бота @NewYearAtCUBot и зарегистрируйтесь.\n"
                "После подтверждения — возвращайтесь сюда ❤️"
            )
            return
        await state.update_data(
            fio=pasha_user.fio,
            role=pasha_user.role,
            team_id= pasha_user.team_id,
            telegram_id = telegram_id
        )
    await state.set_state(Form.hobby)
    await message.answer("Укажи свои увлечения:")


@router.message(Form.hobby)
async def get_gender(message: Message, state: FSMContext):
    await state.update_data(hobby=message.text)
    await message.answer("Укажи свой пол:", reply_markup=gender_kb())


@router.callback_query(lambda c: c.data.startswith("gender_"))
async def gender_db(call: CallbackQuery, state: FSMContext):
    gender = call.data.split("_")[1]
    data = await state.get_data()
    hobbies = data['hobby']
    telegram_id = call.from_user.id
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
        f"Телеграм: @{call.from_user.username}\n"
        f"Пол: {gender}\n"
        f"Увлечения: {hobbies}"
    )
    await call.bot.send_message(chat_id=MODERATOR_CHAT_ID, text=text, reply_markup=moderation_kb(telegram_id))
    await state.clear()
    await call.message.answer( "Ваши данные отправлены на модерацию. Ожидайте подтверждения.")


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
                await add_or_update_santa_user(
                    session,
                    telegram_id=telegram_id,
                    fio=pasha_user.fio,
                    role=pasha_user.role,
                    team_id=pasha_user.team_id,
                    gender=getattr(temp_data, "gender", "не указан"),
                    hobbies=getattr(temp_data, "hobbies", "не указаны")
                )

            status_text = "\n\n✅ *Одобрено*"

            await call.bot.send_message(
                telegram_id,
                "Ваши данные одобрены и сохранены ✅",
                reply_markup=delete_data_kb()
            )

        else:
            await delete_santa_user(session, telegram_id)
            status_text = "\n\n❌ *Отклонено*"

            await call.bot.send_message(telegram_id,"Ваши данные не прошли проверку ❌")
            await call.bot.send_message(telegram_id,"Данные не прошли проверку. Введите /start заново.")

    # 👉 Обновляем сообщение модератора:
    await call.message.edit_text(call.message.text + status_text, reply_markup=None, parse_mode="Markdown")
    await call.answer()


# --- DELETE ---
@router.callback_query(lambda c: c.data == "delete_me")
async def delete_me(call: CallbackQuery):
    global distribution_flag
    telegram_id = call.from_user.id
    if distribution_flag:
        async with SessionLocal() as session:
            await delete_santa_user(session, telegram_id)
        await call.answer("Удалено")
        await call.message.answer("Данные удалены. Введите /start заново.")
    else:
        await call.answer("Распределение уже было, нельзя удалять свои данные")


# --- /help ---
@router.message(Command("help"))
async def help_cmd(message: Message):
    await message.answer("Привет! Если есть вопросы — пиши @shushiks или @OlegHolms")


# --- Автоматическое распределение ---
async def close_registration(bot: Bot, close_datetime: datetime):
    now = datetime.now()
    if now < close_datetime:
        await asyncio.sleep((close_datetime - now).total_seconds())

    async with SessionLocal() as session:
        users = await get_all_santa_users(session)
        for u in users:
            try:
                await bot.send_message(u.telegram_id, "Регистрация закрыта! "
                                                      "❌ Теперь новые заявки не будут участвовать в распределении. "
                                                      "Скоро будет распределение")
            except Exception:
                pass  # Игнорируем ошибки

    print("Регистрация закрыта!")


async def schedule_distribution(bot: Bot, distribution_datetime: datetime):
    now = datetime.now()
    if now < distribution_datetime:
        await asyncio.sleep((distribution_datetime - now).total_seconds())

    async with SessionLocal() as session:
        global distribution_flag
        distribution_flag = False

        users = await get_all_santa_users(session)  # только апрувнутые пользователи

        if len(users) < 2:
            print("Недостаточно участников для распределения")
            return

        mapping = {}
        send_errors = []

        # Распределение
        users.sort(key=lambda u: u.id)
        for i, giver in enumerate(users):
            receiver = users[(i + 1) % len(users)]
            mapping[giver.id] = receiver
            session.add(Distribution(from_id=giver.id, to_id=receiver.id))
        await session.commit()

        # Рассылка результатов распределения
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
                await bot.send_message(giver.telegram_id, text, parse_mode="Markdown")
            except TelegramForbiddenError:
                send_errors.append((giver.telegram_id, "Пользователь заблокировал бота"))
            except TelegramBadRequest as e:
                send_errors.append((giver.telegram_id, f"BadRequest: {e}"))
            except Exception as e:
                send_errors.append((giver.telegram_id, f"Другая ошибка: {e}"))

        # Уведомление модератора о проблемных пользователях
        if send_errors:
            error_text = "⚠️ Ошибки при рассылке сообщений:\n\n"
            for telegram_id, error in send_errors:
                error_text += f"ID {telegram_id}: {error}\n"
            try:
                await bot.send_message(MODERATOR_CHAT_ID, error_text)
            except Exception:
                pass  # игнорируем ошибки уведомления модератора

    print("Распределение завершено!")