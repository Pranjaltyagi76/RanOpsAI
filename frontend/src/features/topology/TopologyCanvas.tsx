import '@xyflow/react/dist/style.css'

import { Background, Controls, type Edge, ReactFlow } from '@xyflow/react'
import { useMemo } from 'react'

import type { NetworkComponent, TopologyGraph } from '@/types/topology'
import { ComponentNode, type ComponentNodeType } from './ComponentNode'
import { layoutTopology, NODE_HEIGHT, NODE_WIDTH } from './layout'
import { LINK_STYLE } from './presentation'

const nodeTypes = { component: ComponentNode }

export function TopologyCanvas({
  graph,
  selectedId,
  matches,
  onSelect,
}: {
  graph: TopologyGraph
  selectedId: string | null
  matches: (component: NetworkComponent) => boolean
  onSelect: (component: NetworkComponent | null) => void
}) {
  const positions = useMemo(() => layoutTopology(graph), [graph])

  const nodes = useMemo<ComponentNodeType[]>(
    () =>
      graph.nodes.map((component) => ({
        id: component.id,
        type: 'component',
        position: positions.get(component.id) ?? { x: 0, y: 0 },
        width: NODE_WIDTH,
        height: NODE_HEIGHT,
        data: {
          component,
          active: component.id === selectedId,
          dimmed: !matches(component),
        },
      })),
    [graph, positions, selectedId, matches],
  )

  const edges = useMemo<Edge[]>(() => {
    const byId = new Map(graph.nodes.map((node) => [node.id, node]))
    return graph.edges.map(({ id, source, target }) => {
      const from = byId.get(source)
      const to = byId.get(target)
      const linkType = from?.link_type ?? to?.link_type
      const link = linkType ? LINK_STYLE[linkType] : null
      const dimmed = !from || !to || !matches(from) || !matches(to)
      return {
        id,
        source,
        target,
        type: 'smoothstep',
        style: {
          stroke: link?.color ?? 'var(--muted-foreground)',
          strokeWidth: link ? 2 : 1.25,
          strokeDasharray: link?.dash,
          opacity: dimmed ? 0.2 : 0.9,
        },
      }
    })
  }, [graph, matches])

  return (
    <ReactFlow
      nodes={nodes}
      edges={edges}
      nodeTypes={nodeTypes}
      forceColorMode="dark"
      fitView
      fitViewOptions={{ padding: '24px' }}
      minZoom={0.3}
      maxZoom={1.75}
      nodesDraggable={false}
      nodesConnectable={false}
      nodesFocusable={false}
      edgesFocusable={false}
      elementsSelectable={false}
      zoomOnScroll={false}
      preventScrolling={false}
      onNodeClick={(_, node) => onSelect(node.data.component)}
      onPaneClick={() => onSelect(null)}
      style={{ background: 'transparent' }}
    >
      <Background gap={24} bgColor="transparent" />
      <Controls showInteractive={false} />
    </ReactFlow>
  )
}
