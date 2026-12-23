"""The eight-step investigation as a LangGraph workflow (context/system_design.md §6.2).

Import this module inside functions only: LangGraph is slow to import and uses much memory.
"""

import logging
from collections.abc import Callable
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from app.services.investigation import reasoning
from app.services.investigation.context import InvestigationContext
from app.services.investigation.diagnosis import (
    Diagnosis,
    Evidence,
    Hypothesis,
    RecommendedCheck,
)
from app.services.investigation.providers import (
    DemoInvestigationProvider,
    InvestigationProvider,
    ProviderFailedError,
)
from app.services.investigation.summaries import summarize
from app.services.runbooks.catalogue import NO_FAULT, Runbook, runbooks
from app.services.runbooks.retrieval import retrieve

logger = logging.getLogger(__name__)


class State(TypedDict, total=False):
    context: InvestigationContext
    observations: reasoning.Observations
    finding: reasoning.TopologyFinding
    retrieved: list[Runbook]
    proposals: list[reasoning.Proposal]
    is_fallback: bool
    hypotheses: list[Hypothesis]
    evidence: list[Evidence]
    verdict: reasoning.Verdict
    diagnosis: Diagnosis


def investigate(
    load_context: Callable[[], InvestigationContext],
    provider: InvestigationProvider,
    abstain_threshold: float,
) -> State:
    """Run all steps; the final state holds the context and the diagnosis."""

    def load_incident(_: State) -> State:
        return {"context": load_context()}

    def summarize_telemetry(state: State) -> State:
        context = state["context"]
        return {"observations": reasoning.Observations(context, summarize(context))}

    def inspect_topology(state: State) -> State:
        return {"finding": reasoning.inspect_topology(state["observations"])}

    def retrieve_runbook(state: State) -> State:
        return {"retrieved": retrieve(state["observations"].symptoms().keys())}

    def generate_hypotheses(state: State) -> State:
        given = state["observations"], state["retrieved"], state["finding"]
        try:
            return {"proposals": provider.generate_hypotheses(*given), "is_fallback": False}
        except ProviderFailedError as error:
            logger.warning(
                "fell back to the rules", extra={"provider": provider.name, "reason": str(error)}
            )
            rules = DemoInvestigationProvider()
            return {"proposals": rules.generate_hypotheses(*given), "is_fallback": True}

    def verify_evidence(state: State) -> State:
        hypotheses = reasoning.verify(state["observations"], state["proposals"])
        evidence = reasoning.collect_evidence(state["observations"], hypotheses[0])
        return {"hypotheses": hypotheses, "evidence": evidence}

    def check_confidence(state: State) -> State:
        return {
            "verdict": reasoning.judge(
                state["observations"], state["hypotheses"], state["evidence"], abstain_threshold
            )
        }

    def format_diagnosis(state: State) -> State:
        return {"diagnosis": _diagnosis(state, provider)}

    steps = (
        load_incident,
        summarize_telemetry,
        inspect_topology,
        retrieve_runbook,
        generate_hypotheses,
        verify_evidence,
        check_confidence,
        format_diagnosis,
    )
    workflow = StateGraph(State)
    workflow.add_sequence(steps)
    workflow.add_edge(START, steps[0].__name__)
    workflow.add_edge(steps[-1].__name__, END)
    return workflow.compile().invoke({})


def _diagnosis(state: State, provider: InvestigationProvider) -> Diagnosis:
    primary, *others = state["hypotheses"]
    verdict = state["verdict"]
    abstained = verdict.abstain_reason is not None
    found = primary.hypothesis != NO_FAULT

    # When unsure, also suggest what would confirm the runner-up.
    unsure_between = [primary, *others[:1]] if abstained else [primary]
    recommended = {
        check.id: check.text
        for hypothesis in unsure_between
        for check in runbooks()[hypothesis.hypothesis].safe_next_checks
    }
    tested = {h.hypothesis for h in state["hypotheses"]}
    untested = [name for name in runbooks()[primary.hypothesis].alternatives if name not in tested]
    # The evidence is already ordered from the core outwards.
    affected = dict.fromkeys(e.component_key for e in state["evidence"]) if found else ()
    return Diagnosis(
        incident_id=state["context"].incident.display_id,
        headline=_headline(primary, abstained),
        primary_hypothesis=primary.hypothesis,
        root_component=primary.root_component,
        affected_components=list(affected),
        topology_finding=state["finding"].text,
        evidence=state["evidence"],
        alternative_hypotheses=[h.hypothesis for h in others if h.score > 0] + untested,
        recommended_checks=[
            RecommendedCheck(check_id=id_, text=text) for id_, text in recommended.items()
        ],
        hypotheses=state["hypotheses"],
        confidence=verdict.confidence,
        confidence_parts=verdict.parts,
        abstained=abstained,
        abstain_reason=verdict.abstain_reason,
        provider=provider.name,
        is_fallback=state["is_fallback"],
        agent_version=provider.agent_version,
    )


def _headline(primary: Hypothesis, abstained: bool) -> str:
    if primary.hypothesis == NO_FAULT:
        name = "No fault detected"
    else:
        name = f"{primary.title} on {primary.root_component}"
    return f"Not sure. Best match: {name[0].lower()}{name[1:]}" if abstained else name
