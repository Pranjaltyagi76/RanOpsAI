"""Optional AI providers (context/system_design.md §6.6).

The model only names explanations to test, from a fixed list, and where the cause would be. The
rules then verify them like any others, and nothing the model writes is ever shown.
"""

import json
import logging
from collections.abc import Callable, Sequence
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError

from app.core.config import Settings
from app.core.versions import AGENT_LLM_VERSION
from app.services.investigation.providers import ProviderFailedError
from app.services.investigation.reasoning import Observations, Proposal, TopologyFinding
from app.services.runbooks.catalogue import NO_FAULT, Runbook, runbooks

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 12.0
MAX_RETRIES = 2
MAX_HYPOTHESES = 4

DEFAULT_MODELS = {"gemini": "gemini-3.5-flash-lite", "groq": "openai/gpt-oss-20b"}

INSTRUCTIONS = (
    "You help to find the cause of an incident in a simulated 5G network. All data is synthetic. "
    "You get the lasting changes around the incident, the affected components, the connections "
    "between components (from the core towards the users), and the known fault types. Name the "
    f"fault types worth testing, most likely first, at most {MAX_HYPOTHESES}. Give each one the "
    "component where the fault would be, and prefer one cause upstream that explains everything "
    f"over several separate ones. If nothing seems to be broken, answer with {NO_FAULT} and an "
    "empty component."
)


class _Item(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fault_type: str
    component: str


class _Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hypotheses: list[_Item]


class _RetryableError(Exception):
    """Trying again may help."""


class LlmInvestigationProvider:
    """Asks a hosted model; `reserve` has to allow every single request."""

    def __init__(self, name: str, api_key: str, model: str, reserve: Callable[[], bool]) -> None:
        self.name = name
        self.agent_version = f"{AGENT_LLM_VERSION} ({model})"
        self._api_key = api_key
        self._model = model
        self._reserve = reserve

    def generate_hypotheses(
        self, seen: Observations, retrieved: Sequence[Runbook], finding: TopologyFinding
    ) -> list[Proposal]:
        prompt = json.dumps(describe(seen, finding))
        for attempt in range(1 + MAX_RETRIES):
            if not self._reserve():
                raise ProviderFailedError("daily cap reached")
            try:
                return parse_answer(self._ask(prompt), seen)
            except _RetryableError as error:
                logger.warning(
                    "ai request failed",
                    extra={"provider": self.name, "attempt": attempt + 1, "reason": str(error)},
                )
        raise ProviderFailedError("no usable answer")

    def _ask(self, prompt: str) -> str:
        # Here and not at the top: most visitors never use it.
        import httpx

        url, headers, body = _REQUESTS[self.name](self._api_key, self._model, prompt)
        try:
            response = httpx.post(url, headers=headers, json=body, timeout=TIMEOUT_SECONDS)
        except httpx.HTTPError as error:
            raise _RetryableError(type(error).__name__) from error
        if response.status_code >= 500:
            raise _RetryableError(f"status {response.status_code}")
        if response.status_code != 200:
            # A wrong key or a used-up quota: asking again would only cost more requests.
            raise ProviderFailedError(f"status {response.status_code}")
        try:
            return _ANSWERS[self.name](response.json())
        except (ValueError, LookupError, TypeError) as error:
            raise _RetryableError("unexpected response") from error


def from_settings(settings: Settings, reserve: Callable[[], bool]) -> LlmInvestigationProvider:
    """Only for settings with an active AI provider."""
    name = settings.active_ai_provider
    return LlmInvestigationProvider(name, settings.ai_api_key or "", model_of(settings), reserve)


def model_of(settings: Settings) -> str:
    return settings.ai_model or DEFAULT_MODELS[settings.active_ai_provider]


def describe(seen: Observations, finding: TopologyFinding) -> dict[str, Any]:
    """All that the model gets to see: synthetic observations and the public runbooks."""
    return {
        "affected_components": list(seen.context.incident.component_keys),
        "topology_finding": finding.text,
        "lasting_changes": [
            {
                "component": s.component_key,
                "component_type": seen.types[s.component_key],
                "metric": s.metric,
                "change": s.change,
                "before": _round(s.baseline),
                "during": _round(s.typical),
            }
            for s in seen.lasting_changes()
        ],
        "connections": [list(edge) for edge in seen.context.edges],
        "fault_types": [
            {
                "fault_type": r.fault_type,
                "component_type": r.component_type or "any",
                "description": r.summary,
                "typical_signs": list(r.symptom_tags),
            }
            for r in runbooks().values()
        ],
    }


def parse_answer(text: str, seen: Observations) -> list[Proposal]:
    """Keeps only known fault types on components that exist and can have them."""
    try:
        answer = _Answer.model_validate_json(text)
    except ValidationError as error:
        raise _RetryableError("invalid answer") from error

    candidates: dict[str, dict[str, None]] = {}
    healthy = False
    for item in answer.hypotheses[:MAX_HYPOTHESES]:
        runbook = runbooks().get(item.fault_type)
        if runbook is None:
            continue
        if runbook.fault_type == NO_FAULT:
            healthy = True
        elif (type_ := seen.types.get(item.component)) and runbook.component_type in (None, type_):
            candidates.setdefault(runbook.fault_type, {})[item.component] = None
    if not candidates and not healthy:
        raise _RetryableError("no usable hypothesis")
    return [
        *(Proposal(runbooks()[name], tuple(keys)) for name, keys in candidates.items()),
        Proposal(runbooks()[NO_FAULT], ()),
    ]


def _round(value: float | None) -> float | None:
    return None if value is None else float(f"{value:.4g}")


def _schema() -> dict[str, Any]:
    """Both providers accept this subset of JSON Schema in strict mode."""
    item = {
        "type": "object",
        "properties": {
            "fault_type": {"type": "string", "enum": sorted(runbooks())},
            "component": {"type": "string"},
        },
        "required": ["fault_type", "component"],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {"hypotheses": {"type": "array", "items": item}},
        "required": ["hypotheses"],
        "additionalProperties": False,
    }


Request = tuple[str, dict[str, str], dict[str, Any]]


def _gemini_request(api_key: str, model: str, prompt: str) -> Request:
    return (
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        {"x-goog-api-key": api_key},
        {
            "systemInstruction": {"parts": [{"text": INSTRUCTIONS}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseFormat": {"text": {"mimeType": "APPLICATION_JSON", "schema": _schema()}}
            },
        },
    )


def _groq_request(api_key: str, model: str, prompt: str) -> Request:
    return (
        "https://api.groq.com/openai/v1/chat/completions",
        {"Authorization": f"Bearer {api_key}"},
        {
            "model": model,
            "messages": [
                {"role": "system", "content": INSTRUCTIONS},
                {"role": "user", "content": prompt},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "hypotheses", "strict": True, "schema": _schema()},
            },
        },
    )


def _gemini_answer(body: Any) -> str:
    parts = body["candidates"][0]["content"]["parts"]
    return "".join(part.get("text", "") for part in parts if not part.get("thought"))


def _groq_answer(body: Any) -> str:
    return body["choices"][0]["message"]["content"]


_REQUESTS = {"gemini": _gemini_request, "groq": _groq_request}
_ANSWERS = {"gemini": _gemini_answer, "groq": _groq_answer}
