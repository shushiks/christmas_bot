import csv
from io import StringIO

from sqlalchemy import select
from sqlalchemy.orm import aliased

from bot.db import (
    Database, Distribution, GiftSubmission, ParticipantTelegramProfile, PendingApplication, SecretSantaUser,
)


async def export_participants(database: Database) -> bytes:
    receiver = aliased(SecretSantaUser)
    query = (
        select(
            SecretSantaUser, ParticipantTelegramProfile.username, PendingApplication.participant_id,
            Distribution.to_id, receiver.telegram_id, receiver.fio, GiftSubmission.submitted_at,
        )
        .outerjoin(ParticipantTelegramProfile, ParticipantTelegramProfile.participant_id == SecretSantaUser.id)
        .outerjoin(PendingApplication, PendingApplication.participant_id == SecretSantaUser.id)
        .outerjoin(Distribution, Distribution.from_id == SecretSantaUser.id)
        .outerjoin(receiver, receiver.id == Distribution.to_id)
        .outerjoin(GiftSubmission, GiftSubmission.participant_id == SecretSantaUser.id)
        .order_by(SecretSantaUser.id)
    )
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow((
        "participant_id", "telegram_id", "username", "name", "role", "team_id", "gender", "hobbies",
        "application_status", "receiver_id", "receiver_telegram_id", "receiver_name",
        "gift_submitted", "gift_submitted_at",
    ))
    async with database.sessions() as session:
        for user, username, pending_id, receiver_id, receiver_tg, receiver_name, submitted_at in (
            await session.execute(query)
        ):
            writer.writerow((
                user.id, user.telegram_id, _safe_cell(username), _safe_cell(user.fio),
                _safe_cell(user.role), user.team_id or None, _safe_cell(user.gender), _safe_cell(user.hobbies),
                "pending" if pending_id is not None else "eligible",
                receiver_id, receiver_tg, _safe_cell(receiver_name),
                "yes" if submitted_at else "no", submitted_at.isoformat() if submitted_at else "",
            ))
    return output.getvalue().encode("utf-8-sig")


def _safe_cell(value: str | None) -> str:
    if value is None:
        return ""
    if value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value
