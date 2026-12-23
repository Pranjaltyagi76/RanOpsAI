import {
  Cable,
  Cloud,
  Cpu,
  type LucideIcon,
  RadioTower,
  Server,
  Smartphone,
  Wifi,
} from 'lucide-react'

import type { ComponentStatus, ComponentType, LinkType } from '@/types/topology'

interface TypeStyle {
  label: string
  icon: LucideIcon
  /** Icon colour. Type is also always shown by icon and text, never by colour alone. */
  text: string
}

/** Listed from the core down to the UEs. */
export const TYPE_STYLE: Record<ComponentType, TypeStyle> = {
  core: { label: 'Core', icon: Cloud, text: 'text-violet-400' },
  transport_link: { label: 'Transport link', icon: Cable, text: 'text-slate-300' },
  cu: { label: 'Central Unit', icon: Server, text: 'text-sky-400' },
  du: { label: 'Distributed Unit', icon: Cpu, text: 'text-teal-400' },
  ru: { label: 'Radio Unit', icon: RadioTower, text: 'text-amber-400' },
  cell: { label: 'Cell', icon: Wifi, text: 'text-lime-400' },
  ue_group: { label: 'UE group', icon: Smartphone, text: 'text-pink-400' },
}

interface LinkStyle {
  label: string
  description: string
  color: string
  dash?: string
}

export const LINK_STYLE: Record<LinkType, LinkStyle> = {
  backhaul: { label: 'Backhaul', description: 'Core ↔ CU (NG)', color: '#c084fc' },
  midhaul: { label: 'Midhaul', description: 'CU ↔ DU (F1)', color: '#38bdf8', dash: '8 4' },
  fronthaul: { label: 'Fronthaul', description: 'DU ↔ RU (7.2x)', color: '#fbbf24', dash: '2 4' },
}

export const STATUS_STYLE: Record<
  ComponentStatus,
  { label: string; dot: string; /** Background of the node in the graph. */ node: string }
> = {
  normal: { label: 'Normal', dot: 'bg-success', node: 'bg-card' },
  degraded: {
    label: 'Degraded',
    dot: 'bg-warning',
    node: 'bg-[color-mix(in_oklab,var(--warning)_22%,var(--card))]',
  },
  critical: {
    label: 'Critical',
    dot: 'bg-destructive',
    node: 'bg-[color-mix(in_oklab,var(--destructive)_30%,var(--card))]',
  },
}

export const COMPONENT_TYPES = Object.keys(TYPE_STYLE) as ComponentType[]
export const LINK_TYPES = Object.keys(LINK_STYLE) as LinkType[]
export const STATUSES = Object.keys(STATUS_STYLE) as ComponentStatus[]
