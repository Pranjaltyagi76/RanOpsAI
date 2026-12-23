"""Keyword retrieval: runbooks whose symptoms match what was observed."""

from collections.abc import Collection

from app.services.runbooks.catalogue import Runbook, Symptom, runbooks

MAX_RUNBOOKS = 4


def retrieve(observed: Collection[Symptom], limit: int = MAX_RUNBOOKS) -> list[Runbook]:
    """Best match first: most symptoms seen, then the largest share of its symptoms seen."""

    def rank(runbook: Runbook) -> tuple[int, float, str]:
        if runbook.fits_any_metric:  # it explains one change, not all of them
            return -1, -1 / len(observed), runbook.fault_type
        seen = sum(symptom in observed for symptom in runbook.symptoms)
        return -seen, -seen / max(1, len(runbook.symptoms)), runbook.fault_type

    matching = [r for r in runbooks().values() if any(s in observed for s in r.symptoms)]
    return sorted(matching, key=rank)[:limit]
