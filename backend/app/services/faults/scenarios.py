"""Public part of the ten scenario definitions (context/system_design.md §4.2).

These are the only scenario facts shown to users. Injection magnitudes, expected symptoms, and
expected checks are hidden data: they live in `templates.py` and `evaluation.scenario_hidden`.
"""

from dataclasses import dataclass

from app.core.enums import ComponentType, FaultSeverity, LinkType


@dataclass(frozen=True)
class ScenarioDefinition:
    id: str
    name: str
    fault_type: str
    description: str
    target_types: tuple[ComponentType, ...]
    target_link_types: tuple[LinkType, ...] = ()
    severity_options: tuple[FaultSeverity, ...] = tuple(FaultSeverity)
    version: int = 1

    def accepts(self, component_type: ComponentType, link_type: LinkType | None) -> bool:
        """Whether this scenario can be injected into such a component."""
        return component_type in self.target_types and (
            not self.target_link_types or link_type in self.target_link_types
        )

    @property
    def target_requirements(self) -> dict[str, list[str]]:
        requirements = {"component_types": [t.value for t in self.target_types]}
        if self.target_link_types:
            requirements["link_types"] = [t.value for t in self.target_link_types]
        return requirements


SCENARIOS: tuple[ScenarioDefinition, ...] = (
    ScenarioDefinition(
        id="backhaul_degradation",
        name="Backhaul degradation",
        fault_type="transport_link_degradation",
        description=(
            "A backhaul or midhaul link becomes slow and lossy, "
            "degrading service for every user group behind it."
        ),
        target_types=(ComponentType.TRANSPORT_LINK,),
        target_link_types=(LinkType.BACKHAUL, LinkType.MIDHAUL),
    ),
    ScenarioDefinition(
        id="cell_congestion",
        name="Cell congestion",
        fault_type="cell_congestion",
        description="Offered traffic outgrows a cell's radio resources and user throughput drops.",
        target_types=(ComponentType.CELL,),
    ),
    ScenarioDefinition(
        id="ru_failure",
        name="Radio Unit failure",
        fault_type="radio_unit_failure",
        description="A Radio Unit loses availability or stops reporting, taking its cell with it.",
        target_types=(ComponentType.RU,),
    ),
    ScenarioDefinition(
        id="handover_failure_spike",
        name="Handover failure spike",
        fault_type="handover_failure",
        description="Handovers out of a cell start failing far more often than usual.",
        target_types=(ComponentType.CELL,),
    ),
    ScenarioDefinition(
        id="radio_interference",
        name="Radio interference",
        fault_type="radio_interference",
        description="Interference lowers a cell's signal quality and the throughput it can carry.",
        target_types=(ComponentType.CELL,),
    ),
    ScenarioDefinition(
        id="traffic_surge",
        name="Traffic surge",
        fault_type="traffic_surge",
        description="Many more users than usual become active at once. No equipment is faulty.",
        target_types=(ComponentType.UE_GROUP,),
    ),
    ScenarioDefinition(
        id="du_saturation",
        name="DU saturation",
        fault_type="du_saturation",
        description="A Distributed Unit runs out of compute and slows down all of its cells.",
        target_types=(ComponentType.DU,),
    ),
    ScenarioDefinition(
        id="cell_outage",
        name="Cell outage",
        fault_type="cell_outage",
        description="A cell goes off air and its users move to neighbouring cells.",
        target_types=(ComponentType.CELL,),
        severity_options=(FaultSeverity.HIGH,),
    ),
    ScenarioDefinition(
        id="kpi_drift",
        name="KPI drift",
        fault_type="kpi_drift",
        description="One metric slowly drifts away from its baseline instead of jumping.",
        target_types=tuple(ComponentType),
    ),
    ScenarioDefinition(
        id="normal_variation",
        name="Normal variation",
        fault_type="no_fault",
        description="A control case: a harmless spike or load swell with nothing actually wrong.",
        target_types=tuple(ComponentType),
    ),
)

SCENARIOS_BY_ID = {scenario.id: scenario for scenario in SCENARIOS}
