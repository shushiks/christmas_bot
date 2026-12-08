from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Text, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.schema import CreateSchema


class Base(DeclarativeBase):
    pass


class SecretSantaUser(Base):
    __tablename__ = "secret_santa_users"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    fio: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(Text)
    team_id: Mapped[int] = mapped_column(BigInteger)
    gender: Mapped[str] = mapped_column(Text)
    hobbies: Mapped[str] = mapped_column(Text)


class ParticipantTelegramProfile(Base):
    __tablename__ = "participant_telegram_profiles"

    participant_id: Mapped[int] = mapped_column(
        ForeignKey("secret_santa_users.id", ondelete="CASCADE"), primary_key=True,
    )
    username: Mapped[str] = mapped_column(Text)


class Distribution(Base):
    __tablename__ = "distribution"
    from_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    to_id: Mapped[int] = mapped_column(BigInteger)


class PendingApplication(Base):
    __tablename__ = "pending_santa_applications"

    participant_id: Mapped[int] = mapped_column(
        ForeignKey("secret_santa_users.id", ondelete="CASCADE"), primary_key=True,
    )


class GiftSubmission(Base):
    __tablename__ = "gift_submissions"

    participant_id: Mapped[int] = mapped_column(ForeignKey("secret_santa_users.id"), primary_key=True)
    photo_file_id: Mapped[str] = mapped_column(Text)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    staff_message_id: Mapped[int] = mapped_column(BigInteger)


class NotificationDelivery(Base):
    __tablename__ = "notification_deliveries"

    kind: Mapped[str] = mapped_column(Text, primary_key=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    processed: Mapped[bool] = mapped_column(Boolean, default=False)


class Database:
    def __init__(self, url, *, santa_schema="public"):
        self.santa_schema = santa_schema
        self.engine = create_async_engine(
            url,
            pool_pre_ping=True,
            execution_options={"schema_translate_map": {None: santa_schema}},
        )
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)

    async def initialize(self):
        async with self.engine.begin() as conn:
            if self.santa_schema != "public":
                await conn.execute(CreateSchema(self.santa_schema, if_not_exists=True))
            await conn.run_sync(Base.metadata.create_all)

    async def close(self):
        await self.engine.dispose()


async def get_santa_user_by_telegram(session: AsyncSession, telegram_id: int):
    result = await session.execute(select(SecretSantaUser).where(SecretSantaUser.telegram_id == telegram_id))
    return result.scalar_one_or_none()


async def get_assigned_participant(session: AsyncSession, telegram_id: int, *, for_update=False):
    query = (
        select(SecretSantaUser)
        .join(Distribution, Distribution.from_id == SecretSantaUser.id)
        .where(SecretSantaUser.telegram_id == telegram_id)
    )
    if for_update:
        query = query.with_for_update(of=SecretSantaUser)
    return await session.scalar(query)
