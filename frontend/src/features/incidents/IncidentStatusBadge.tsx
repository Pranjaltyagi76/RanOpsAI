import { Badge } from '@/components/ui/badge'
import type { IncidentStatus } from '@/types/incident'
import { INCIDENT_STATUS } from './presentation'

export function IncidentStatusBadge({ status }: { status: IncidentStatus }) {
  const { label, icon: Icon, className } = INCIDENT_STATUS[status]
  return (
    <Badge className={className}>
      <Icon aria-hidden />
      {label}
    </Badge>
  )
}
