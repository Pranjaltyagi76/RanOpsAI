import { cn } from '@/lib/utils'
import {
  COMPONENT_TYPES,
  LINK_STYLE,
  LINK_TYPES,
  STATUS_STYLE,
  STATUSES,
  TYPE_STYLE,
} from './presentation'

const HEADING_CLASS = 'mb-2 text-xs font-medium text-muted-foreground'

export function TopologyLegend() {
  return (
    <div className="grid gap-5 text-xs sm:grid-cols-3 lg:grid-cols-1">
      <section>
        <h3 className={HEADING_CLASS}>Transport links</h3>
        <ul className="space-y-1.5">
          {LINK_TYPES.map((type) => {
            const { label, description, color, dash } = LINK_STYLE[type]
            return (
              <li key={type} className="flex items-center gap-2">
                <svg width="28" height="4" aria-hidden className="shrink-0">
                  <line
                    x1="0"
                    x2="28"
                    y1="2"
                    y2="2"
                    stroke={color}
                    strokeWidth="2"
                    strokeDasharray={dash}
                  />
                </svg>
                {label}
                <span className="text-muted-foreground">{description}</span>
              </li>
            )
          })}
        </ul>
      </section>

      <section>
        <h3 className={HEADING_CLASS}>Components</h3>
        <ul className="grid grid-cols-2 gap-1.5 sm:grid-cols-1 lg:grid-cols-2">
          {COMPONENT_TYPES.filter((type) => type !== 'transport_link').map((type) => {
            const { icon: Icon, label, text } = TYPE_STYLE[type]
            return (
              <li key={type} className="flex items-center gap-2">
                <Icon className={cn('size-3.5 shrink-0', text)} aria-hidden />
                {label}
              </li>
            )
          })}
        </ul>
      </section>

      <section>
        <h3 className={HEADING_CLASS}>Status</h3>
        <ul className="flex flex-wrap gap-x-4 gap-y-1.5">
          {STATUSES.map((status) => (
            <li key={status} className="flex items-center gap-2">
              <span className={cn('size-2 rounded-full', STATUS_STYLE[status].dot)} aria-hidden />
              {STATUS_STYLE[status].label}
            </li>
          ))}
        </ul>
        <p className="mt-2 text-muted-foreground">
          Comes from the unresolved incidents of one simulation. Without a simulation every
          component is normal.
        </p>
      </section>
    </div>
  )
}
