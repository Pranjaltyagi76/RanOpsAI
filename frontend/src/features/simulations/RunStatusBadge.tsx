import { CheckCircle2, CircleX, Clock, LoaderCircle, type LucideIcon } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import type { JobStatus } from '@/types/simulation'

const STYLE: Record<JobStatus, { label: string; icon: LucideIcon; className: string }> = {
  queued: { label: 'Queued', icon: Clock, className: 'bg-secondary text-secondary-foreground' },
  running: {
    label: 'Running',
    icon: LoaderCircle,
    className: 'bg-info/15 text-info [&>svg]:animate-spin',
  },
  completed: { label: 'Completed', icon: CheckCircle2, className: 'bg-success/15 text-success' },
  failed: { label: 'Failed', icon: CircleX, className: 'bg-destructive/15 text-destructive' },
}

export function RunStatusBadge({ status }: { status: JobStatus }) {
  const { label, icon: Icon, className } = STYLE[status]
  return (
    <Badge className={className}>
      <Icon aria-hidden />
      {label}
    </Badge>
  )
}
