"""Printable HTML reports. They open in a browser tab, so errors are pages too."""

import uuid
from collections.abc import Callable

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

from app.api.deps import DbSession
from app.core.errors import AppError
from app.services.reports import rendering, service

router = APIRouter(prefix="/reports", tags=["reports"], default_response_class=HTMLResponse)


@router.get("/incidents/{incident_id}")
def incident_report(incident_id: uuid.UUID, session: DbSession) -> HTMLResponse:
    """Shows what was injected only if the run has been evaluated already."""
    return _page(lambda: service.incident_report(session, incident_id))


@router.get("/benchmarks/{benchmark_id}")
def benchmark_report(benchmark_id: uuid.UUID, session: DbSession) -> HTMLResponse:
    return _page(lambda: service.benchmark_report(session, benchmark_id))


def _page(render: Callable[[], str]) -> HTMLResponse:
    try:
        return HTMLResponse(render(), headers=rendering.HEADERS)
    except AppError as error:
        return HTMLResponse(
            rendering.render("error.html", message=error.message, code=error.code),
            status_code=error.status_code,
            headers=rendering.HEADERS,
        )
