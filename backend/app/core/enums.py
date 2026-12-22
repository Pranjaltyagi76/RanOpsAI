"""Domain vocabularies shared by models, services, and API schemas (context/system_design.md §1)."""

from enum import StrEnum


class ComponentType(StrEnum):
    CORE = "core"
    TRANSPORT_LINK = "transport_link"
    CU = "cu"
    DU = "du"
    RU = "ru"
    CELL = "cell"
    UE_GROUP = "ue_group"


class LinkType(StrEnum):
    BACKHAUL = "backhaul"
    MIDHAUL = "midhaul"
    FRONTHAUL = "fronthaul"


class ComponentStatus(StrEnum):
    """Derived at read time from open incidents; never stored."""

    NORMAL = "normal"
    DEGRADED = "degraded"
    CRITICAL = "critical"


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class FaultSeverity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class IncidentSeverity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class IncidentStatus(StrEnum):
    OPEN = "open"
    INVESTIGATING = "investigating"
    RESOLVED = "resolved"
