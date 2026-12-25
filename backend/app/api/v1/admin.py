"""Admin endpoints: not used by the frontend, and off unless ADMIN_TOKEN is set."""

import secrets
from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request

from app.api.deps import AppSettings, DbSession
from app.core.errors import AppError
from app.core.rate_limit import ADMIN_LIMIT, limiter
from app.schemas.admin import CleanupResponse
from app.services.jobs.cleanup import clean_up


def require_admin(
    settings: AppSettings, x_admin_token: Annotated[str | None, Header()] = None
) -> None:
    if not settings.admin_token:
        raise AppError(
            "Admin endpoints are off: ADMIN_TOKEN is not set.",
            code="admin_not_configured",
            status_code=503,
        )
    given = (x_admin_token or "").encode()
    if not secrets.compare_digest(given, settings.admin_token.encode()):
        raise AppError("Wrong or missing admin token.", code="admin_token_invalid", status_code=403)


router = APIRouter(
    prefix="/admin", tags=["admin"], include_in_schema=False, dependencies=[Depends(require_admin)]
)


@router.post("/cleanup", response_model=CleanupResponse)
@limiter.limit(ADMIN_LIMIT)
def run_cleanup(request: Request, session: DbSession) -> CleanupResponse:
    return CleanupResponse(**asdict(clean_up(session)))
