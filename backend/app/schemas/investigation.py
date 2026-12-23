"""Investigation and runbook API contract."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.services.investigation.diagnosis import Diagnosis


class InvestigateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: Literal["demo", "llm"] = Field(
        default="demo", description="demo: fixed rules. llm: the AI set up on this server."
    )


class InvestigationResponse(BaseModel):
    id: uuid.UUID
    incident_id: uuid.UUID
    created_at: datetime
    diagnosis: Diagnosis


class RunbookResponse(BaseModel):
    id: uuid.UUID
    fault_type: str
    title: str
    version: int
    content: str  # Markdown with YAML front matter
    updated_at: datetime


class RunbookListResponse(BaseModel):
    items: list[RunbookResponse]
