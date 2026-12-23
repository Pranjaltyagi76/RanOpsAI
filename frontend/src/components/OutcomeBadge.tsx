import { CircleCheck, CircleHelp, CircleX, type LucideIcon } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import type { Outcome } from '@/types/evaluation'

const STYLE: Record<Outcome, { label: string; icon: LucideIcon; className: string }> = {
  right: { label: 'Right', icon: CircleCheck, className: 'bg-success/15 text-success' },
  wrong: { label: 'Wrong', icon: CircleX, className: 'bg-destructive/15 text-destructive' },
  unsure: { label: 'Not sure', icon: CircleHelp, className: 'bg-warning/15 text-warning' },
}

export function OutcomeBadge({ outcome }: { outcome: Outcome }) {
  const { label, icon: Icon, className } = STYLE[outcome]
  return (
    <Badge className={className}>
      <Icon aria-hidden />
      {label}
    </Badge>
  )
}
