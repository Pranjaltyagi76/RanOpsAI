import { Badge } from '@/components/ui/badge'
import type { IncidentSeverity } from '@/types/detection'

const STYLE: Record<IncidentSeverity, { label: string; className: string }> = {
  low: { label: 'Low', className: 'bg-secondary text-secondary-foreground' },
  medium: { label: 'Medium', className: 'bg-warning/15 text-warning' },
  high: { label: 'High', className: 'bg-destructive/15 text-destructive' },
  critical: { label: 'Critical', className: 'bg-destructive text-white' },
}

export function SeverityBadge({ severity }: { severity: IncidentSeverity }) {
  const { label, className } = STYLE[severity]
  return <Badge className={className}>{label}</Badge>
}
