"""Scores of a run against the truth, which they reveal (context/architecture.md §3)."""

import uuid

from fastapi import APIRouter

from app.api.deps import DbSession
from app.schemas.evaluation import EvaluationResponse
from app.services.evaluation import service

router = APIRouter(prefix="/simulations", tags=["evaluation"])


@router.post("/{run_id}/evaluate", response_model=EvaluationResponse)
def evaluate(run_id: uuid.UUID, session: DbSession) -> EvaluationResponse:
    """Runs at once. Every incident of the run has to be investigated first."""
    return EvaluationResponse.model_validate(service.evaluate(session, run_id))


@router.get("/{run_id}/evaluation", response_model=EvaluationResponse)
def get_evaluation(run_id: uuid.UUID, session: DbSession) -> EvaluationResponse:
    return EvaluationResponse.model_validate(service.get_evaluation(session, run_id))
