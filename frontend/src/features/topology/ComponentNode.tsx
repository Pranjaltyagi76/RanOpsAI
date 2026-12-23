import { Handle, type Node, type NodeProps, Position } from '@xyflow/react'

import { cn } from '@/lib/utils'
import type { NetworkComponent } from '@/types/topology'
import { LINK_STYLE, STATUS_STYLE, TYPE_STYLE } from './presentation'

export type ComponentNodeType = Node<
  { component: NetworkComponent; active: boolean; dimmed: boolean },
  'component'
>

const HANDLE_CLASS = 'pointer-events-none! opacity-0!'

export function ComponentNode({ data: { component, active, dimmed } }: NodeProps<ComponentNodeType>) {
  const { icon: Icon, label, text } = TYPE_STYLE[component.component_type]
  const status = STATUS_STYLE[component.status]
  const link = component.link_type ? LINK_STYLE[component.link_type] : null

  return (
    <>
      <Handle type="target" position={Position.Top} className={HANDLE_CLASS} />
      {/* A real button, so Tab and Enter work; its click bubbles to React Flow's onNodeClick. */}
      <button
        type="button"
        aria-pressed={active}
        aria-label={`${component.component_key}, ${link?.label ?? label}, ${status.label}`}
        style={link ? { borderColor: link.color } : undefined}
        className={cn(
          'flex size-full cursor-pointer items-center gap-2 border px-3 text-left shadow-sm transition-opacity outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-primary',
          link ? 'rounded-full' : 'rounded-lg',
          status.node,
          active && 'ring-2 ring-primary',
          dimmed && 'opacity-25',
        )}
      >
        <Icon
          className={cn('size-4 shrink-0', !link && text)}
          style={link ? { color: link.color } : undefined}
          aria-hidden
        />
        <span className="min-w-0 flex-1 leading-tight">
          <span className="block truncate text-xs font-semibold">{component.component_key}</span>
          <span className="block truncate text-[10px] text-muted-foreground">
            {link?.label ?? label}
          </span>
        </span>
        <span className={cn('size-2 shrink-0 rounded-full', status.dot)} title={status.label} />
      </button>
      <Handle type="source" position={Position.Bottom} className={HANDLE_CLASS} />
    </>
  )
}
