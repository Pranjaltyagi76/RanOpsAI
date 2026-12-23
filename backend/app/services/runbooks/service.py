"""Seeded copies of the runbooks, for the public API."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.models.public import Runbook
from app.services.runbooks import catalogue


def seed(session: Session) -> None:
    """Add or update the current version of every runbook; older versions stay."""
    for fault_type, content in catalogue.contents().items():
        parsed = catalogue.runbooks()[fault_type]
        values = {"title": parsed.title, "content": content}
        session.execute(
            insert(Runbook)
            .values(fault_type=fault_type, version=parsed.version, **values)
            .on_conflict_do_update(
                index_elements=["fault_type", "version"],
                set_={**values, "updated_at": func.now()},
                where=Runbook.content != content,
            )
        )


def list_runbooks(session: Session) -> list[Runbook]:
    """The newest version per fault type."""
    return list(
        session.scalars(
            select(Runbook)
            .distinct(Runbook.fault_type)
            .order_by(Runbook.fault_type, Runbook.version.desc())
        )
    )


def get_runbook(session: Session, runbook_id: uuid.UUID) -> Runbook:
    runbook = session.get(Runbook, runbook_id)
    if runbook is None:
        raise NotFoundError("Runbook not found.", code="runbook_not_found")
    return runbook
