import os
from uuid import uuid4

from dotenv import load_dotenv
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy import BigInteger, Text, select, UUID, JSON, Boolean
load_dotenv()
DB_URL = os.getenv("DB_URL")

class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    telegram_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    telegram_username: Mapped[str] = mapped_column(Text)
    fio: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(Text)
    team_id: Mapped[int] = mapped_column(BigInteger)
    current_question: Mapped[int] = mapped_column(BigInteger)
    quiz_teams_score: Mapped[dict] = mapped_column(JSON)
    score: Mapped[int] = mapped_column(BigInteger)
    qr_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True))
    link: Mapped[str] = mapped_column(Text)
    is_block: Mapped[bool] = mapped_column(Boolean)
    is_accepted: Mapped[bool] = mapped_column(Boolean)
    event_id: Mapped[int] = mapped_column(BigInteger)

mock_user_objects = [
    User(
        telegram_id=1345468186,
        telegram_username="user_admin",
        fio="Админов Админ Админович",
        role="admin",
        team_id=0,
        current_question=None,
        quiz_teams_score={},
        score=0,
        qr_id=uuid4(),
        link="https://t.me/user_admin",
        is_block=False,
        is_accepted=True,
        event_id=100,
    ),
    User(
        telegram_id=1037494822,
        telegram_username="user_bac",
        fio="Бакалавров Бакалавр Бакалаврович",
        role="bacalor",
        team_id=1,
        current_question=2,
        quiz_teams_score={"teamA": 5},
        score=12,
        qr_id=uuid4(),
        link="https://t.me/user_bac",
        is_block=False,
        is_accepted=True,
        event_id=100,
    ),
User(
        telegram_id=756579469,
        telegram_username="user_bc",
        fio="АВРАВ РАВ ваво",
        role="bacalor",
        team_id=3,
        current_question=2,
        quiz_teams_score={"teamA": 5},
        score=12,
        qr_id=uuid4(),
        link="https://t.me/user_bac",
        is_block=False,
        is_accepted=True,
        event_id=100,
    ),
]

# Новая таблица Secret Santa
class SecretSantaUser(Base):
    __tablename__ = "secret_santa_users"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    fio: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(Text)
    team_id: Mapped[int] = mapped_column(BigInteger)
    gender: Mapped[str] = mapped_column(Text)
    hobbies: Mapped[str] = mapped_column(Text)

class Distribution(Base):
    __tablename__ = "distribution"
    from_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    to_id: Mapped[int] = mapped_column(BigInteger)

# Подключение
engine = create_async_engine(DB_URL, echo=False)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)

async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

async def get_santa_user_by_telegram(session: AsyncSession, telegram_id: int):
    result = await session.execute(select(SecretSantaUser).where(SecretSantaUser.telegram_id == telegram_id))
    return result.scalars().first()

async def get_santa_user_by_telegram_mock(session, telegram_id: int):
    for user in mock_user_objects:
        if user.telegram_id == telegram_id:
            return user
    return None

async def get_user_by_telegram_mock(session, telegram_id: int):
    for user in mock_user_objects:
        if user.telegram_id == telegram_id:
            return user
    return None

async def get_all_santa_users_mock(session):
    return mock_user_objects

async def add_or_update_santa_user_mock(session, telegram_id, fio, role, team_id, gender, hobbies):
    # Можно просто обновить объект в списке, либо добавить нового
    for user in mock_user_objects:
        if user.telegram_id == telegram_id:
            user.gender = gender
            user.hobbies = hobbies
            return
    # Если пользователя нет, создаём нового
    mock_user_objects.append(User(
        telegram_id=telegram_id,
        telegram_username="new_user",
        fio=fio,
        role=role,
        team_id=team_id,
        current_question=None,
        quiz_teams_score={},
        score=0,
        qr_id=uuid4(),
        link="",
        is_block=False,
        is_accepted=True,
        event_id=0,
        gender=gender,
        hobbies=hobbies
    ))

async def delete_santa_user_mock(session, telegram_id):
    global mock_user_objects
    mock_user_objects = [u for u in mock_user_objects if u.telegram_id != telegram_id]

async def get_user_by_telegram(session: AsyncSession, telegram_id: int):
    result = await session.execute(select(User).where(User.telegram_id == telegram_id))
    return result.scalars().first()

async def add_or_update_santa_user(session: AsyncSession, telegram_id: int, fio: str, role: str, team_id: int, gender: str, hobbies: str):
    user = await get_santa_user_by_telegram(session, telegram_id)
    if user:
        user.gender = gender
        user.hobbies = hobbies
        user.fio = fio
        user.role = role
        user.team_id = team_id
    else:
        user = SecretSantaUser(
            telegram_id=telegram_id, fio=fio, role=role, team_id=team_id, gender=gender, hobbies=hobbies
        )
        session.add(user)
    await session.commit()

async def delete_santa_user(session: AsyncSession, telegram_id: int):
    user = await get_santa_user_by_telegram(session, telegram_id)
    if user:
        await session.delete(user)
        await session.commit()

async def get_all_santa_users(session: AsyncSession):
    result = await session.execute(select(SecretSantaUser).order_by(SecretSantaUser.id))
    return result.scalars().all()