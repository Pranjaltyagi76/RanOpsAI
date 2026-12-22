import { useQuery } from '@tanstack/react-query'
import { X } from 'lucide-react'

import { ErrorState } from '@/components/ErrorState'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import type { NetworkComponent, RelatedComponent } from '@/types/topology'
import { LINK_STYLE, STATUS_STYLE, TYPE_STYLE } from './presentation'
import { componentQuery } from './queries'

const METADATA_LABELS: Record<string, string> = {
  antenna_config: 'Antenna configuration',
  band: 'Band',
  bandwidth_mhz: 'Bandwidth (MHz)',
  capacity_gbps: 'Capacity (Gbps)',
  interface: 'Interface',
  network: 'Network',
  pci: 'Physical cell ID',
  service_profile: 'Service profile',
}

function RelatedList({
  title,
  empty,
  items,
  onSelect,
}: {
  title: string
  empty: string
  items: RelatedComponent[]
  onSelect: (componentKey: string) => void
}) {
  return (
    <section>
      <h3 className="mb-2 text-xs font-medium text-muted-foreground">
        {title} ({items.length})
      </h3>
      {items.length === 0 ? (
        <p className="text-xs text-muted-foreground">{empty}</p>
      ) : (
        <ul className="flex flex-wrap gap-1.5">
          {items.map((item) => (
            <li key={item.id}>
              <button
                type="button"
                title={`${item.name}, ${item.hops} ${item.hops === 1 ? 'hop' : 'hops'} away`}
                className="cursor-pointer rounded-md border px-2 py-1 font-mono text-xs outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring"
                onClick={() => onSelect(item.component_key)}
              >
                {item.component_key}
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

export function ComponentDetails({
  component,
  onSelect,
  onClose,
}: {
  component: NetworkComponent
  onSelect: (componentKey: string) => void
  onClose: () => void
}) {
  const detail = useQuery(componentQuery(component.id))
  const { icon: Icon, label, text } = TYPE_STYLE[component.component_type]
  const status = STATUS_STYLE[component.status]
  const metadata = Object.entries(component.metadata)

  return (
    <div className="space-y-5">
      <div className="flex items-start gap-3">
        <Icon className={cn('mt-0.5 size-5 shrink-0', text)} aria-hidden />
        <div className="min-w-0 flex-1 space-y-1.5">
          <h2 className="leading-tight font-semibold">{component.name}</h2>
          <p className="font-mono text-xs text-muted-foreground">{component.component_key}</p>
          <div className="flex flex-wrap gap-1.5">
            <Badge variant="secondary">
              {component.link_type ? LINK_STYLE[component.link_type].label : label}
            </Badge>
            <Badge variant="outline">
              <span className={cn('size-2 rounded-full', status.dot)} aria-hidden />
              {status.label}
            </Badge>
          </div>
        </div>
        <Button size="icon" variant="ghost" aria-label="Close details" onClick={onClose}>
          <X aria-hidden />
        </Button>
      </div>

      {metadata.length > 0 && (
        <dl className="text-sm">
          {metadata.map(([key, value]) => (
            <div key={key} className="flex justify-between gap-4 border-b py-1.5 last:border-0">
              <dt className="text-muted-foreground">{METADATA_LABELS[key] ?? key}</dt>
              <dd className="text-right font-medium">{String(value)}</dd>
            </div>
          ))}
        </dl>
      )}

      {detail.isPending && (
        <p role="status" className="text-xs text-muted-foreground">
          Loading relationships…
        </p>
      )}
      {detail.isError && (
        <ErrorState error={detail.error} onRetry={() => void detail.refetch()} />
      )}
      {detail.isSuccess && (
        <>
          <RelatedList
            title="Depends on"
            empty="Nothing upstream: this is the core."
            items={detail.data.upstream}
            onSelect={onSelect}
          />
          <RelatedList
            title="Affected if it fails"
            empty="Nothing downstream."
            items={detail.data.downstream}
            onSelect={onSelect}
          />
        </>
      )}
    </div>
  )
}
