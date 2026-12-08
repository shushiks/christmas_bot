from datetime import datetime

from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from bot.config import Settings
from bot.db import (
    Database, ParticipantTelegramProfile, PendingApplication, SecretSantaUser,
    get_assigned_participant, get_santa_user_by_telegram,
)
from bot.keyboards import delete_data_kb, gender_kb, gift_kb, moderation_kb

router = Router()


class Form(StatesGroup):
    name = State()
    role = State()
    team = State()
    hobby = State()
    gender = State()


@router.message(Command("start"), F.chat.type == "private")
async def start_cmd(message: Message, state: FSMContext, database: Database, settings: Settings):
    await state.clear()
    telegram_id = message.from_user.id
    async with database.sessions() as session:
        if not settings.registration_is_open():
            participant = await get_assigned_participant(session, telegram_id)
            await message.answer(
                "Регистрация закрыта 🎄",
                reply_markup=gift_kb() if participant else None,
            )
            return
        if await get_santa_user_by_telegram(session, telegram_id):
            await message.answer(
                "Ты уже зарегистрирован! Чтобы изменить данные, удали анкету.",
                reply_markup=delete_data_kb(),
            )
            return
    await state.set_state(Form.name)
    await message.answer("Укажи своё имя и фамилию:")


@router.message(Command("help"), F.chat.type == "private")
async def help_cmd(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Привет! Если есть вопросы — пиши @shushiks или @OlegHolms")


@router.message(StateFilter(Form), Command("cancel"), F.chat.type == "private")
async def cancel_registration(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Анкета отменена. Для новой регистрации введи /start.")


@router.message(Form.name, F.chat.type == "private", F.text, ~F.text.startswith("/"))
async def save_name(message: Message, state: FSMContext):
    name = message.text.strip()
    if not name or len(name) > 160:
        await message.answer("Укажи имя и фамилию в сообщении до 160 символов.")
        return
    await state.update_data(name=name)
    await state.set_state(Form.role)
    await message.answer("Укажи свою роль. Например: студент, преподаватель или сотрудник.")


@router.message(Form.role, F.chat.type == "private", F.text, ~F.text.startswith("/"))
async def save_role(message: Message, state: FSMContext):
    role = message.text.strip()
    if not role or len(role) > 100:
        await message.answer("Укажи роль в сообщении до 100 символов.")
        return
    await state.update_data(role=role)
    await state.set_state(Form.team)
    await message.answer("Укажи номер команды. Если команды нет, введи /skip.")


@router.message(Form.team, Command("skip"), F.chat.type == "private")
async def skip_team(message: Message, state: FSMContext):
    await _set_team(message, state, 0)


@router.message(Form.team, F.chat.type == "private", F.text, ~F.text.startswith("/"))
async def save_team(message: Message, state: FSMContext):
    team = message.text.strip()
    if not team.isdecimal() or len(team) > 19 or not 1 <= int(team) < 2**63:
        await message.answer("Укажи номер команды целым положительным числом или введи /skip.")
        return
    await _set_team(message, state, int(team))


async def _set_team(message: Message, state: FSMContext, team_id: int):
    await state.update_data(team_id=team_id)
    await state.set_state(Form.hobby)
    await message.answer("Укажи свои увлечения:")


@router.message(Form.hobby, F.chat.type == "private", F.text, ~F.text.startswith("/"))
async def save_hobby(message: Message, state: FSMContext):
    if not message.text.strip() or len(message.text) > 1000:
        await message.answer("Напиши об увлечениях в сообщении до 1000 символов.")
        return
    await state.update_data(hobby=message.text)
    await state.set_state(Form.gender)
    await message.answer("Укажи свой пол:", reply_markup=gender_kb())


@router.callback_query(Form.gender, F.message.chat.type == "private", F.data.in_({"gender_man", "gender_woman"}))
async def submit_registration(call: CallbackQuery, state: FSMContext, database: Database, settings: Settings):
    if not settings.registration_is_open():
        await state.clear()
        await call.answer("Регистрация закрыта.")
        return
    await call.answer()
    questionnaire = await state.get_data()
    username = call.from_user.username
    telegram_id = call.from_user.id
    gender = "Мужчина" if call.data == "gender_man" else "Женщина"
    async with database.sessions.begin() as session:
        if await get_santa_user_by_telegram(session, telegram_id):
            await state.clear()
            await call.message.answer("Анкета уже сохранена.")
            return
        applicant = SecretSantaUser(
            telegram_id=telegram_id,
            fio=questionnaire["name"],
            role=questionnaire["role"],
            team_id=questionnaire["team_id"],
            gender=gender,
            hobbies=questionnaire["hobby"],
        )
        session.add(applicant)
        await session.flush()
        session.add(PendingApplication(participant_id=applicant.id))
        if username:
            session.add(ParticipantTelegramProfile(participant_id=applicant.id, username=username))
        text = (
            f"📝 Новая заявка\n\nФИО: {applicant.fio}\nРоль: {applicant.role}\n"
            f"Команда: {applicant.team_id or 'без команды'}\nTelegram ID: {telegram_id}\n"
            f"Пол: {gender}\nУвлечения: {applicant.hobbies}"
        )
        await call.bot.send_message(settings.moderator_chat_id, text, reply_markup=moderation_kb(applicant.id))
    await state.clear()
    await call.message.answer("Анкета отправлена на модерацию.")


@router.callback_query(F.data.startswith(("application_approve_", "application_reject_", "approve_", "reject_")))
async def moderate_user(call: CallbackQuery, database: Database, settings: Settings):
    if not isinstance(call.message, Message) or call.message.chat.id != settings.moderator_chat_id:
        await call.answer()
        return
    if datetime.now(settings.distribution_at.tzinfo) >= settings.distribution_at:
        await call.answer("Модерация закрыта.")
        return
    action, _, raw_id = call.data.removeprefix("application_").partition("_")
    if not raw_id.isdecimal():
        await call.answer("Некорректная заявка.")
        return
    await call.answer()
    async with database.sessions.begin() as session:
        is_new_callback = call.data.startswith("application_")
        if is_new_callback:
            applicant = await session.get(SecretSantaUser, int(raw_id), with_for_update=True)
        else:
            applicant = await get_santa_user_by_telegram(session, int(raw_id))
        if applicant is None:
            await call.message.edit_reply_markup()
            return
        pending = await session.get(PendingApplication, applicant.id)
        if is_new_callback and pending is None:
            await call.message.edit_reply_markup()
            return
        telegram_id = applicant.telegram_id
        if action == "approve":
            if pending:
                await session.delete(pending)
            confirmation = "Анкета одобрена ✅"
        else:
            await session.delete(applicant)
            confirmation = "Заявка отклонена ❌"
    await call.message.edit_text(f"{call.message.text}\n\n{confirmation}")
    await call.bot.send_message(
        telegram_id,
        confirmation if action == "approve" else f"{confirmation}\nВведи /start заново.",
        reply_markup=delete_data_kb() if action == "approve" else None,
    )


@router.callback_query(F.data == "delete_me", F.message.chat.type == "private")
async def delete_me(call: CallbackQuery, database: Database, settings: Settings):
    if not settings.registration_is_open():
        await call.answer("Регистрация уже закрыта.")
        return
    async with database.sessions.begin() as session:
        user = await get_santa_user_by_telegram(session, call.from_user.id)
        if user:
            await session.delete(user)
    await call.answer("Удалено")
    await call.message.answer("Данные удалены. Введи /start заново.")
