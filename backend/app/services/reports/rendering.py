"""Turns templates into HTML pages (context/system_design.md §9)."""

import base64
import hashlib
from collections.abc import Mapping
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from jinja2 import Environment

ACRONYMS = {"du", "kpi", "ru"}
NOTHING = "\N{EN DASH}"
# The only script of a report. Its hash is in the policy below, so nothing else can run.
PRINT_SCRIPT = "document.getElementById('print').onclick = () => window.print()"
_HASH = base64.b64encode(hashlib.sha256(PRINT_SCRIPT.encode()).digest()).decode()
HEADERS: Mapping[str, str] = {
    "Content-Security-Policy": (
        "default-src 'none'; style-src 'unsafe-inline'; "
        f"script-src 'sha256-{_HASH}'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


def render(template: str, **values: Any) -> str:
    return (
        _environment()
        .get_template(template)
        .render(**values, print_script=PRINT_SCRIPT, generated_at=datetime.now(UTC))
    )


def share(value: float | None) -> str:
    return NOTHING if value is None else f"{value * 100:.1f}".removesuffix(".0") + " %"


def number(value: float | None) -> str:
    """Like in the app: five significant digits, three below one."""
    if value is None:
        return NOTHING
    text = f"{value:,.{_decimals(value)}f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def _decimals(value: float) -> int:
    if value == 0:
        return 0
    significant = 5 if abs(value) >= 1 else 3
    exponent = int(f"{abs(value):e}".split("e")[1])
    return max(0, significant - 1 - exponent)


def measure(value: float | None, kind: str) -> str:
    """A benchmark metric. One point is one simulated minute."""
    if value is None:
        return NOTHING
    if kind == "share":
        return share(value)
    return f"{number(value)} min" if kind == "points" else number(value)


def readable(name: str) -> str:
    """`ru_failure` → `RU failure`"""
    words = " ".join(w.upper() if w in ACRONYMS else w for w in name.split("_"))
    return words[:1].upper() + words[1:]


def answer(value: bool | None) -> str:
    return "Not judged" if value is None else "Yes" if value else "No"


def date_time(value: datetime | None) -> str:
    return NOTHING if value is None else f"{value.astimezone(UTC):%d %b %Y, %H:%M} UTC"


def sim_time(value: datetime | None) -> str:
    return NOTHING if value is None else f"{value.astimezone(UTC):%H:%M}"


@lru_cache
def _environment() -> "Environment":
    # Here and not at the top: most backend starts never render a report.
    from jinja2 import Environment, FileSystemLoader, StrictUndefined

    environment = Environment(
        loader=FileSystemLoader(Path(__file__).parent / "templates"),
        autoescape=True,
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    environment.filters |= {
        f.__name__: f for f in (share, number, measure, readable, answer, date_time, sim_time)
    }
    return environment
