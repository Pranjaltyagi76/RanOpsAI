"""Per-IP rate limits, kept in memory: enough for a single instance."""

from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from limits import RateLimitItem, parse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded

from app.core.errors import error_body

SIMULATION_LIMIT = "10/hour"
DETECTION_LIMIT = "30/hour"
BENCHMARK_LIMIT = "3/hour"
AI_LIMIT = "5/hour"

ADMIN_LIMIT = "10/hour"


def forwarded_for(request: Request) -> list[str]:
    return [
        entry.strip()
        for header in request.headers.getlist("x-forwarded-for")
        for entry in header.split(",")
        if entry.strip()
    ]


def client_address(request: Request) -> str:
    """The address the nearest trusted proxy saw.

    Not uvicorn's `--forwarded-allow-ips='*'`: that takes the leftmost entry of X-Forwarded-For,
    which the client writes itself, so anybody could escape the limits by sending a new one.
    """
    hops = getattr(request.app.state, "trusted_proxy_hops", 0)
    entries = forwarded_for(request) if hops else []
    if len(entries) >= hops > 0:
        return entries[-hops]
    return request.client.host if request.client else "unknown"


# Decorate a route with `@limiter.limit(...)` for a limit stricter than the default.
limiter = Limiter(key_func=client_address)

# Host health probes are frequent and cost nothing.
_EXEMPT_PATHS = frozenset({"/health"})


class LimitReachedError(Exception):
    def __init__(self, limit: RateLimitItem) -> None:
        super().__init__(str(limit))
        self.limit = limit


def enforce_limit(request: Request, limit: str, name: str) -> None:
    """For limits that depend on the request body, which decorators cannot see."""
    item = parse(limit)
    if not limiter.limiter.hit(item, name, client_address(request)):
        raise LimitReachedError(item)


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


async def _limit_reached_handler(_: Request, exc: LimitReachedError) -> JSONResponse:
    return _too_many_requests(exc.limit)


def register_rate_limits(app: FastAPI, default_limit: str, trusted_proxy_hops: int) -> None:
    """Apply `default_limit` to every request, plus the per-route limits.

    slowapi's own middleware finds the route by scanning `app.routes`. FastAPI nests included
    routers there, so it would find nothing and silently skip the limit; hence this one.
    """
    app.state.limiter = limiter
    app.state.trusted_proxy_hops = trusted_proxy_hops
    app.add_exception_handler(RateLimitExceeded, _route_limit_handler)
    app.add_exception_handler(LimitReachedError, _limit_reached_handler)
    default = parse(default_limit)

    @app.middleware("http")
    async def enforce_default_limit(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        exempt = request.url.path in _EXEMPT_PATHS
        if not exempt and not limiter.limiter.hit(default, "default", client_address(request)):
            return _too_many_requests(default)
        return await call_next(request)
