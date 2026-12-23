"""Per-IP rate limits, kept in memory: enough for a single instance."""

from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from limits import RateLimitItem, parse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.core.errors import error_body

SIMULATION_LIMIT = "10/hour"
DETECTION_LIMIT = "30/hour"
BENCHMARK_LIMIT = "3/hour"

# Decorate a route with `@limiter.limit(...)` for a limit stricter than the default.
limiter = Limiter(key_func=get_remote_address)

# Host health probes are frequent and cost nothing.
_EXEMPT_PATHS = frozenset({"/health"})


def _too_many_requests(limit: RateLimitItem) -> JSONResponse:
    return JSONResponse(
        error_body(
            "rate_limited", f"Too many requests: the limit is {limit}. Please try again later."
        ),
        status_code=429,
        headers={"Retry-After": str(limit.get_expiry())},
    )


async def _route_limit_handler(_: Request, exc: RateLimitExceeded) -> JSONResponse:
    return _too_many_requests(exc.limit.limit)


def register_rate_limits(app: FastAPI, default_limit: str) -> None:
    """Apply `default_limit` to every request, plus the per-route limits.

    slowapi's own middleware finds the route by scanning `app.routes`. FastAPI nests included
    routers there, so it would find nothing and silently skip the limit; hence this one.
    """
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _route_limit_handler)
    default = parse(default_limit)

    @app.middleware("http")
    async def enforce_default_limit(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        exempt = request.url.path in _EXEMPT_PATHS
        if not exempt and not limiter.limiter.hit(default, "default", get_remote_address(request)):
            return _too_many_requests(default)
        return await call_next(request)
