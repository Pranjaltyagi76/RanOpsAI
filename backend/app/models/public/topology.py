"""Topology tables. Written only by the seed script; read-only everywhere else."""

import uuid
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.enums import ComponentType, LinkType
from app.db.base import Base
from app.models.columns import CreatedAt, UuidPk, one_of


class Topology(Base):
    __tablename__ = "topologies"

    id: Mapped[UuidPk]
    key: Mapped[str] = mapped_column(Text, unique=True)
    name: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    version: Mapped[int]
    created_at: Mapped[CreatedAt]


class NetworkComponent(Base):
    __tablename__ = "network_components"
    __table_args__ = (
        UniqueConstraint("topology_id", "component_key"),
        one_of("component_type", ComponentType),
        one_of("link_type", LinkType),
        CheckConstraint(
            "(component_type = 'transport_link') = (link_type IS NOT NULL)",
            name="link_type_only_on_links",
        ),
    )

    id: Mapped[UuidPk]
    topology_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("topologies.id", ondelete="CASCADE"))
    component_key: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    component_type: Mapped[str] = mapped_column(Text)
    link_type: Mapped[str | None] = mapped_column(Text)
    # `metadata` is reserved on declarative classes, so only the column carries that name.
    attributes: Mapped[dict[str, Any]] = mapped_column("metadata", JSONB, default=dict)


class TopologyEdge(Base):
    """Directed edge pointing downstream (towards the UEs)."""

    __tablename__ = "topology_edges"
    __table_args__ = (
        UniqueConstraint("topology_id", "source_component_id", "target_component_id"),
        CheckConstraint("source_component_id <> target_component_id", name="no_self_loop"),
    )

    id: Mapped[UuidPk]
    topology_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("topologies.id", ondelete="CASCADE"))
    source_component_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("network_components.id", ondelete="CASCADE")
    )
    target_component_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("network_components.id", ondelete="CASCADE")
    )
    attributes: Mapped[dict[str, Any]] = mapped_column("metadata", JSONB, default=dict)
