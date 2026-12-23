"""Counts requests to AI providers, so that `AI_DAILY_CAP` is never exceeded."""

from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.public import AiUsage


def reserve(session: Session, provider: str, daily_cap: int) -> bool:
    """Count one request before it is made; False if today's are used up.

    A single statement, so that simultaneous requests cannot pass the cap together. It commits,
    which also gives the database connection back before the slow request starts.
    """
    if daily_cap < 1:
        return False
    count = session.scalar(
        insert(AiUsage)
        .values(usage_date=_today(), provider=provider, request_count=1)
        .on_conflict_do_update(
            index_elements=["usage_date", "provider"],
            set_={"request_count": AiUsage.request_count + 1},
            where=AiUsage.request_count < daily_cap,
        )
        .returning(AiUsage.request_count)
    )
    session.commit()
    return count is not None


def remaining(session: Session, provider: str, daily_cap: int) -> int:
    used = session.scalar(
        select(AiUsage.request_count).where(
            AiUsage.usage_date == _today(), AiUsage.provider == provider
        )
    )
    return max(0, daily_cap - (used or 0))


def _today() -> date:
    return datetime.now(UTC).date()
