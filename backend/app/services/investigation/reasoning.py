"""The deterministic steps between context and diagnosis (context/system_design.md §6.2, §6.3)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from app.core.enums import ComponentType
from app.core.metrics import METRICS
from app.services.detection.types import format_value
from app.services.investigation.context import InvestigationContext
from app.services.investigation.diagnosis import (
    CheckResult,
    Confidence,
    Evidence,
    Hypothesis,
)
from app.services.investigation.summaries import SeriesKey, SeriesSummary
from app.services.runbooks.catalogue import (
    NO_FAULT,
    IncidentRule,
    MetricRule,
    Runbook,
    Symptom,
    runbooks,
)
from app.services.topology.graph import TopologyGraph

SHORT_INCIDENT_POINTS = 10
USER_HARM = {("latency_ms", "up"), ("packet_loss_pct", "up"), ("throughput_mbps", "down")}
MIN_LEAD = 0.1  # abstain when the runner-up is closer than this
FULL_LEAD = 0.5
HALF_CONFIRMED = 0.5

Summaries = Mapping[SeriesKey, SeriesSummary]


@dataclass(frozen=True)
class TopologyFinding:
    component_key: str
    text: str


@dataclass(frozen=True)
class Proposal:
    """A runbook to test, and the components that could be the cause."""

    runbook: Runbook
    component_keys: tuple[str, ...]


@dataclass(frozen=True)
class Verdict:
    confidence: float
    parts: Confidence
    abstain_reason: str | None


class Observations:
    """A context with its summaries, and the questions the rules ask about them."""

    def __init__(self, context: InvestigationContext, summaries: Summaries) -> None:
        self.context = context
        self.summaries = summaries
        self.graph: TopologyGraph[str] = context.graph()
        self.types = {c.key: c.component_type for c in context.components}

    def depth(self, key: str) -> int:
        return len(self.graph.upstream(key))

    def symptoms(self) -> dict[Symptom, list[SeriesSummary]]:
        """Lasting changes by what changed."""
        found: dict[Symptom, list[SeriesSummary]] = {}
        for (key, metric), summary in self.summaries.items():
            if summary.change is not None:
                found.setdefault((self.types[key], metric, summary.change), []).append(summary)
        return found

    def users_below(self, key: str) -> list[str]:
        below = self.graph.downstream(key)
        return sorted(k for k in below if self.types[k] == ComponentType.UE_GROUP)


def inspect_topology(seen: Observations) -> TopologyFinding:
    """The most upstream affected component, or else the nearest one all affected ones share."""
    affected = sorted(seen.context.incident.component_keys, key=lambda k: (seen.depth(k), k))
    first, others = affected[0], affected[1:]
    if not others:
        return TopologyFinding(first, f"{first} is the only component with anomalies.")
    if all(key in seen.graph.downstream(first) for key in others):
        count = "the other affected component" if len(others) == 1 else f"all {len(others)} others"
        return TopologyFinding(first, f"{first} is affected and lies upstream of {count}.")
    # Every node is reachable from the core, so there is always a shared ancestor.
    shared = set.intersection(*({key, *seen.graph.upstream(key)} for key in affected))
    nearest = max(shared, key=lambda key: (seen.depth(key), key))
    return TopologyFinding(
        nearest,
        f"The {len(affected)} affected components share {nearest} upstream, "
        "which shows no anomaly itself.",
    )


def propose(
    seen: Observations, retrieved: Sequence[Runbook], finding: TopologyFinding
) -> list[Proposal]:
    """One proposal per retrieved runbook, and always the possibility that nothing is wrong."""
    symptoms = seen.symptoms()
    proposals = []
    for runbook in retrieved:
        candidates = {
            summary.component_key
            for symptom in runbook.symptoms
            if symptom[0] == runbook.component_type
            for summary in symptoms.get(symptom, ())
        }
        ordered = sorted(candidates, key=lambda k: (k != finding.component_key, seen.depth(k), k))
        proposals.append(Proposal(runbook, tuple(ordered)))
    return [*proposals, Proposal(runbooks()[NO_FAULT], ())]


def verify(seen: Observations, proposals: Sequence[Proposal]) -> list[Hypothesis]:
    """Test every proposal against the summaries; best supported first.

    On equal support "no fault" comes first: a fault needs more evidence than its absence.
    """
    hypotheses = []
    for proposal in proposals:
        # max() keeps the first of equals, so the order of the candidates breaks ties.
        hypotheses.append(
            max(
                (_test(seen, proposal.runbook, key) for key in proposal.component_keys or (None,)),
                key=lambda h: h.score,
            )
        )
    order = {p.runbook.fault_type: index for index, p in enumerate(proposals)}
    return sorted(
        hypotheses,
        key=lambda h: (-h.score, h.hypothesis != NO_FAULT, order[h.hypothesis]),
    )


def _test(seen: Observations, runbook: Runbook, root: str | None) -> Hypothesis:
    checks = []
    for check in runbook.confirmation_checks:
        if isinstance(check.rule, IncidentRule):
            satisfied, detail = _check_incident(seen, check.rule)
        elif root is None:
            satisfied, detail = False, "No component of this kind changed."
        elif check.rule.at == "root":
            satisfied, detail = _check_root(seen, check.rule, root)
        else:
            satisfied, detail = _check_users(seen, check.rule, root)
        checks.append(
            CheckResult(
                check_id=check.id, expects=check.expects, satisfied=satisfied, detail=detail
            )
        )
    return Hypothesis(
        hypothesis=runbook.fault_type,
        title=runbook.title,
        summary=runbook.summary,
        runbook_version=runbook.version,
        root_component=root,
        score=sum(c.satisfied for c in checks) / len(checks),
        checks=checks,
    )


def _holds(rule: MetricRule, summary: SeriesSummary) -> bool:
    return summary.change == rule.change and (
        rule.at_least is None or summary.typical >= rule.at_least
    )


def _check_root(seen: Observations, rule: MetricRule, root: str) -> tuple[bool, str]:
    summary = seen.summaries.get((root, rule.metric))
    if summary is None or summary.typical is None:
        return False, f"{root} reported no data."
    unit = METRICS[rule.metric].unit
    return _holds(rule, summary), (
        f"{root}: typically {format_value(summary.typical, unit)} during the incident, "
        f"{format_value(summary.baseline, unit)} before."
    )


def _check_users(seen: Observations, rule: MetricRule, root: str) -> tuple[bool, str]:
    summaries = [seen.summaries.get((key, rule.metric)) for key in seen.users_below(root)]
    known = [s for s in summaries if s is not None and s.typical is not None]
    if not known:
        return False, "The user groups reported no data."
    hit = sum(_holds(rule, summary) for summary in known)
    groups = "user group" if len(known) == 1 else "user groups"
    return hit * 2 > len(known), f"Seen in {hit} of {len(known)} {groups} behind {root}."


def _check_incident(seen: Observations, rule: IncidentRule) -> tuple[bool, str]:
    incident = seen.context.incident
    match rule.incident:
        case "short_lived":
            points = incident.end - incident.start + 1
            minutes = points * seen.context.interval_seconds / 60
            return points < SHORT_INCIDENT_POINTS, f"It lasted {minutes:g} minutes."
        case "no_lasting_change":
            changed = [s for s in seen.summaries.values() if s.change is not None]
            what = "lasting change was" if len(changed) == 1 else "lasting changes were"
            return not changed, f"{len(changed) or 'No'} {what} found."
        case "users_unaffected":
            harmed = {
                s.component_key
                for s in seen.summaries.values()
                if seen.types[s.component_key] == ComponentType.UE_GROUP
                and (s.metric, s.change) in USER_HARM
            }
            groups = "user group" if len(harmed) == 1 else "user groups"
            return not harmed, f"{len(harmed) or 'No'} {groups} had worse service."


def collect_evidence(seen: Observations, primary: Hypothesis) -> list[Evidence]:
    """Stored observations behind the primary hypothesis, nearest to the core first."""
    if primary.hypothesis == NO_FAULT:
        # Nothing lasting to show, so show what raised the alarm.
        keys = {(d.component_key, d.metrics[0]) for d in seen.context.incident.detections}
        chosen = [seen.summaries[key] for key in keys]
    else:
        root = primary.root_component
        area = seen.graph.impact_set(root) if root else set()
        chosen = [
            summary
            for symptom, summaries in seen.symptoms().items()
            if symptom in runbooks()[primary.hypothesis].symptoms
            for summary in summaries
            if summary.component_key in area
        ]
    chosen.sort(key=lambda s: (seen.depth(s.component_key), s.component_key, s.metric))
    return [
        Evidence(
            component_key=s.component_key,
            metric=s.metric,
            metric_label=METRICS[s.metric].label,
            unit=METRICS[s.metric].unit,
            at=seen.context.time_at(s.peak_point),
            observed_value=s.peak,
            baseline_value=s.baseline,
            observation=s.observation,
        )
        for s in chosen
        if s.peak is not None
    ]


def judge(
    seen: Observations,
    hypotheses: Sequence[Hypothesis],
    evidence: Sequence[Evidence],
    abstain_threshold: float,
) -> Verdict:
    """Confidence and abstention, agent v1 (§6.3)."""
    primary = hypotheses[0]
    runner_up = hypotheses[1] if len(hypotheses) > 1 else None
    lead = primary.score - (runner_up.score if runner_up else 0)
    used = [seen.summaries[e.component_key, e.metric].missing_ratio for e in evidence]
    parts = Confidence(
        coverage=primary.score,
        margin=min(1, lead / FULL_LEAD),
        completeness=1 - sum(used) / len(used) if used else 0,
        abstain_threshold=abstain_threshold,
    )
    confidence = round(0.6 * parts.coverage + 0.3 * parts.margin + 0.1 * parts.completeness, 4)

    met = sum(c.satisfied for c in primary.checks)
    reason = None
    if confidence < abstain_threshold:
        reason = (
            f"The evidence is too weak: {met} of {len(primary.checks)} checks of the best "
            "explanation are met."
        )
    elif runner_up and primary.hypothesis == NO_FAULT:
        # It may win a tie, but not give the all-clear while a fault is half confirmed.
        if runner_up.score >= HALF_CONFIRMED:
            reason = f"Much of the evidence also fits “{runner_up.title}”."
    elif runner_up and lead < MIN_LEAD - 1e-9:
        reason = f"“{runner_up.title}” is almost as well supported."
    return Verdict(confidence, parts, reason)
