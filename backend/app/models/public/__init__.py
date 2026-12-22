"""Tables in the `public` schema. Importing this package registers all of them on `Base`."""

from app.models.public.benchmark import BenchmarkCaseResult, BenchmarkRun, EvaluationResult
from app.models.public.incident import DetectionResult, Incident
from app.models.public.investigation import AiUsage, Investigation, Runbook
from app.models.public.simulation import ScenarioDefinition, SimulationRun, TelemetrySeries
from app.models.public.topology import NetworkComponent, Topology, TopologyEdge

__all__ = [
    "AiUsage",
    "BenchmarkCaseResult",
    "BenchmarkRun",
    "DetectionResult",
    "EvaluationResult",
    "Incident",
    "Investigation",
    "NetworkComponent",
    "Runbook",
    "ScenarioDefinition",
    "SimulationRun",
    "TelemetrySeries",
    "Topology",
    "TopologyEdge",
]
