"""Scheduled clean-up (`POST /admin/cleanup`, called daily by `.github/workflows/cleanup.yml`)."""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.models.public import AiUsage
from app.services.simulation.runs import delete_expired_runs

logger = logging.getLogger(__name__)

# The daily AI counters are needed for today only; a month is kept to look back on.
AI_USAGE_DAYS = 30


@dataclass(frozen=True)
class CleanupResult:
    runs_deleted: int
    ai_usage_rows_deleted: int


def clean_up(session: Session) -> CleanupResult:
    """Expired visitor runs with all they own; showcase runs never expire."""
    runs = delete_expired_runs(session)
    oldest = datetime.now(UTC).date() - timedelta(days=AI_USAGE_DAYS)
    usage = session.execute(delete(AiUsage).where(AiUsage.usage_date < oldest)).rowcount
    session.commit()
    result = CleanupResult(runs_deleted=runs, ai_usage_rows_deleted=usage)
    logger.info("clean-up", extra=vars(result))
    return result
