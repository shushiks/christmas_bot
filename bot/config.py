from dataclasses import dataclass
from datetime import datetime, timedelta
from os import environ
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from sqlalchemy import URL


@dataclass(frozen=True)
class Settings:
    bot_token: str
    database_url: str | URL
    moderator_chat_id: int
    gift_chat_id: int
    export_admin_ids: frozenset[int]
    close_registration_at: datetime
    distribution_at: datetime
    gift_deadline: datetime | None
    reminder_at: datetime | None
    santa_db_schema: str = "public"

    @classmethod
    def from_env(cls):
        load_dotenv()
        timezone = ZoneInfo(environ.get("BOT_TIMEZONE", "Europe/Moscow"))
        close_at = _date("CLOSE_REGISTRATION", timezone)
        distribution_at = _date("DISTRIBUTION_DATETIME", timezone)
        if close_at >= distribution_at:
            raise ValueError("CLOSE_REGISTRATION must be before DISTRIBUTION_DATETIME")

        gift_deadline = reminder_at = None
        if environ.get("GIFT_DEADLINE"):
            gift_deadline = _date("GIFT_DEADLINE", timezone)
            days = int(environ.get("REMINDER_DAYS_BEFORE", "3"))
            if days < 1:
                raise ValueError("REMINDER_DAYS_BEFORE must be positive")
            reminder_at = gift_deadline - timedelta(days=days)
            if reminder_at <= distribution_at:
                raise ValueError("The gift reminder must be scheduled after distribution")

        moderator_chat_id = _chat_id("MODERATOR_CHAT_ID")
        gift_chat_id = _chat_id("GIFT_CHAT_ID")
        if moderator_chat_id == gift_chat_id:
            raise ValueError("MODERATOR_CHAT_ID and GIFT_CHAT_ID must be different")
        admin_ids = frozenset(int(value.strip()) for value in _required("EXPORT_ADMIN_IDS").split(","))
        if any(user_id <= 0 for user_id in admin_ids):
            raise ValueError("EXPORT_ADMIN_IDS must contain positive Telegram user IDs")

        return cls(
            _required("BOT_TOKEN"),
            _database_url(),
            moderator_chat_id,
            gift_chat_id,
            admin_ids,
            close_at,
            distribution_at,
            gift_deadline,
            reminder_at,
            environ.get("SANTA_DB_SCHEMA", "public").strip() or "public",
        )

    def registration_is_open(self, now: datetime | None = None) -> bool:
        if now is None:
            now = datetime.now(self.close_registration_at.tzinfo)
        return now < self.close_registration_at


def _required(name: str) -> str:
    value = environ.get(name, "").strip()
    if not value:
        raise ValueError(f"{name} is required")
    return value


def _date(name: str, timezone: ZoneInfo) -> datetime:
    return datetime.strptime(_required(name), "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone)


def _chat_id(name: str) -> int:
    chat_id = int(_required(name))
    if chat_id >= 0:
        raise ValueError(f"{name} must be a Telegram group or channel ID")
    return chat_id


def _database_url() -> str | URL:
    url = environ.get("DB_URL", "").strip()
    if url:
        return url
    return URL.create(
        "postgresql+asyncpg",
        username=environ.get("POSTGRES_USER", "santa"),
        password=_required("POSTGRES_PASSWORD"),
        host=environ.get("POSTGRES_HOST", "db"),
        port=int(environ.get("POSTGRES_PORT", "5432")),
        database=environ.get("POSTGRES_DB", "santa"),
    )
