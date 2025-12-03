import os
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy import BigInteger, Text, Enum, select
from sqlalchemy.dialects.postgresql import ENUM
from sqlalchemy import Column
from enum import Enum as PyEnum

DB_URL = os.getenv("DB_URL")

# Старая роль enum
user_roles = ('default','bach24','bach25','masters','design','teacher','pointer','admin')

class Base(DeclarativeBase):
    pass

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

# Подключение
engine = create_async_engine(DB_URL, echo=False)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)

async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

async def get_santa_user_by_telegram(session: AsyncSession, telegram_id: int):
    result = await session.execute(select(SecretSantaUser).where(SecretSantaUser.telegram_id == telegram_id))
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