"""Who proposes explanations. Verification and scoring are the same for every provider."""

from collections.abc import Sequence
from typing import Protocol

from app.core.versions import AGENT_DEMO_VERSION
from app.services.investigation.reasoning import (
    Observations,
    Proposal,
    TopologyFinding,
    propose,
)
from app.services.runbooks.catalogue import Runbook


class ProviderFailedError(Exception):
    """The provider has no answer; the rules have to do."""


class InvestigationProvider(Protocol):
    """May raise `ProviderFailedError`."""

    name: str
    agent_version: str

    def generate_hypotheses(
        self, seen: Observations, retrieved: Sequence[Runbook], finding: TopologyFinding
    ) -> list[Proposal]: ...


class DemoInvestigationProvider:
    """Rules only: no API key, no network, the same answer every time."""

    name = "demo"
    agent_version = AGENT_DEMO_VERSION

    def generate_hypotheses(
        self, seen: Observations, retrieved: Sequence[Runbook], finding: TopologyFinding
    ) -> list[Proposal]:
        return propose(seen, retrieved, finding)
