import { CircleAlert, CircleCheck, type LucideIcon, Search } from 'lucide-react'

import type { IncidentSeverity } from '@/types/detection'
import type { IncidentStatus } from '@/types/incident'

export const INCIDENT_STATUS: Record<
  IncidentStatus,
  { label: string; icon: LucideIcon; className: string }
> = {
  open: { label: 'Open', icon: CircleAlert, className: 'bg-warning/15 text-warning' },
  investigating: { label: 'Investigating', icon: Search, className: 'bg-info/15 text-info' },
  resolved: { label: 'Resolved', icon: CircleCheck, className: 'bg-success/15 text-success' },
}

export const SEVERITY: Record<IncidentSeverity, { label: string; bar: string }> = {
  low: { label: 'Low', bar: 'bg-muted-foreground' },
  medium: { label: 'Medium', bar: 'bg-warning' },
  high: { label: 'High', bar: 'bg-destructive' },
  critical: { label: 'Critical', bar: 'bg-destructive' },
}
