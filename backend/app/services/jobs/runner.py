"""In-process job runner (ADR-04).

One worker thread: jobs run one at a time in submission order, and the event loop stays free.
Status lives in the database; anything lost in a restart is handled by `recovery`.
"""

import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from typing import Concatenate, Protocol

from sqlalchemy.orm import Session

from app.db.session import new_session

logger = logging.getLogger(__name__)


class JobRunner(Protocol):
    def submit[**P](
        self, job: Callable[Concatenate[Session, P], None], *args: P.args, **kwargs: P.kwargs
    ) -> None: ...


class ThreadJobRunner:
    def __init__(self) -> None:
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="job")

    def submit[**P](
        self, job: Callable[Concatenate[Session, P], None], *args: P.args, **kwargs: P.kwargs
    ) -> None:
        def run() -> None:
            try:
                with new_session() as session:
                    job(session, *args, **kwargs)
            except Exception:
                logger.exception("job crashed", extra={"job": job.__name__})

        self._executor.submit(run)

    def shutdown(self) -> None:
        """Drop queued jobs; the running one gets to finish."""
        self._executor.shutdown(wait=True, cancel_futures=True)


@lru_cache
def get_job_runner() -> ThreadJobRunner:
    """FastAPI dependency returning the process-wide runner."""
    return ThreadJobRunner()


def shutdown_job_runner() -> None:
    if get_job_runner.cache_info().currsize:
        get_job_runner().shutdown()
        get_job_runner.cache_clear()
