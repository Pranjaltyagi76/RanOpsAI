"""Investigations, the runbooks they consult, and AI quota tracking."""

import uuid
from datetime import date
from typing import Any

from sqlalchemy import CheckConstraint, Float, ForeignKey, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.columns import CreatedAt, UuidPk


class Investigation(Base):
    """The unique key doubles as the cache key for repeated investigations."""

    __tablename__ = "investigations"
    __table_args__ = (
        UniqueConstraint("incident_id", "agent_version", "provider"),
        CheckConstraint("confidence BETWEEN 0 AND 1", name="confidence_range"),
    )

    id: Mapped[UuidPk]
    incident_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("incidents.id", ondelete="CASCADE"))
    agent_version: Mapped[str] = mapped_column(Text)
    provider: Mapped[str] = mapped_column(Text)
    is_fallback: Mapped[bool] = mapped_column(default=False)
    diagnosis: Mapped[dict[str, Any]] = mapped_column(JSONB)
    confidence: Mapped[float] = mapped_column(Float)
    abstained: Mapped[bool]
    created_at: Mapped[CreatedAt]


class Runbook(Base):
    __tablename__ = "runbooks"
    __table_args__ = (UniqueConstraint("fault_type", "version"),)

    id: Mapped[UuidPk]
    fault_type: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text)
    version: Mapped[int]
    updated_at: Mapped[CreatedAt] = mapped_column(onupdate=func.now())


class AiUsage(Base):
    """Per-day request counter enforcing `AI_DAILY_CAP`."""

    __tablename__ = "ai_usage"

    usage_date: Mapped[date] = mapped_column(primary_key=True)
    provider: Mapped[str] = mapped_column(Text, primary_key=True)
    request_count: Mapped[int] = mapped_column(default=0)
