"""Versioned API: one router per domain."""

from fastapi import APIRouter

from app.api.v1.admin import router as admin_router
from app.api.v1.ai import router as ai_router
from app.api.v1.benchmarks import router as benchmarks_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.detections import router as detections_router
from app.api.v1.evaluation import router as evaluation_router
from app.api.v1.incidents import router as incidents_router
from app.api.v1.investigations import router as investigations_router
from app.api.v1.reports import router as reports_router
from app.api.v1.scenarios import router as scenarios_router
from app.api.v1.simulations import router as simulations_router
from app.api.v1.topologies import router as topologies_router

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(dashboard_router)
api_router.include_router(topologies_router)
api_router.include_router(scenarios_router)
api_router.include_router(simulations_router)
api_router.include_router(detections_router)
api_router.include_router(incidents_router)
api_router.include_router(investigations_router)
api_router.include_router(ai_router)
api_router.include_router(evaluation_router)
api_router.include_router(benchmarks_router)
api_router.include_router(reports_router)
api_router.include_router(admin_router)
