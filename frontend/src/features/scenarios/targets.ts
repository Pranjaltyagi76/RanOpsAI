import { COMPONENT_TYPES, LINK_STYLE, TYPE_STYLE } from '@/features/topology/presentation'
import type { Scenario } from '@/types/scenario'
import type { NetworkComponent } from '@/types/topology'

export const canTarget = (scenario: Scenario, component: NetworkComponent) =>
  scenario.target_component_types.includes(component.component_type) &&
  (scenario.target_link_types.length === 0 ||
    (component.link_type !== null && scenario.target_link_types.includes(component.link_type)))

export function describeTargets(scenario: Scenario): string {
  if (scenario.target_component_types.length === COMPONENT_TYPES.length) return 'Any component'
  if (scenario.target_link_types.length > 0) {
    const links = scenario.target_link_types.map((type) => LINK_STYLE[type].label).join(' or ')
    return `${links} link`
  }
  return scenario.target_component_types.map((type) => TYPE_STYLE[type].label).join(' or ')
}
