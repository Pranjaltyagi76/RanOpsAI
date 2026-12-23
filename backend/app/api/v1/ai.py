"""Whether visitors can ask an AI, and how often today."""

from fastapi import APIRouter
from pydantic import BaseModel

from app.api.deps import AppSettings, DbSession
from app.services.investigation import llm, quota

router = APIRouter(tags=["ai"])


class AiStatusResponse(BaseModel):
    # False: no provider is set up, and everything else works without one.
    enabled: bool
    provider: str
    model: str | None
    daily_cap: int
    remaining_today: int


@router.get("/ai", response_model=AiStatusResponse)
def get_ai_status(session: DbSession, settings: AppSettings) -> AiStatusResponse:
    provider = settings.active_ai_provider
    if provider == "demo":
        return AiStatusResponse(
            enabled=False, provider=provider, model=None, daily_cap=0, remaining_today=0
        )
    return AiStatusResponse(
        enabled=True,
        provider=provider,
        model=llm.model_of(settings),
        daily_cap=settings.ai_daily_cap,
        remaining_today=quota.remaining(session, provider, settings.ai_daily_cap),
    )
