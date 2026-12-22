import type { TopologyGraph } from '@/types/topology'

export const NODE_WIDTH = 156
export const NODE_HEIGHT = 48
const COLUMN_GAP = 24
const ROW_GAP = 36

/**
 * Layered top-down tree layout: a component's row is its distance from the core, leaves are
 * spread evenly, and every parent is centred over its children.
 */
export function layoutTopology({
  nodes,
  edges,
}: Pick<TopologyGraph, 'nodes' | 'edges'>): Map<string, { x: number; y: number }> {
  const keyOf = new Map(nodes.map((node) => [node.id, node.component_key]))
  const children = new Map<string, string[]>(nodes.map((node) => [node.id, []]))
  const hasParent = new Set<string>()
  for (const { source, target } of edges) {
    children.get(source)?.push(target)
    hasParent.add(target)
  }

  const positions = new Map<string, { x: number; y: number }>()
  let nextLeaf = 0

  function place(id: string, row: number): number {
    const placed = positions.get(id)
    if (placed) return placed.x

    const xs = (children.get(id) ?? [])
      .toSorted((a, b) => (keyOf.get(a) ?? '').localeCompare(keyOf.get(b) ?? ''))
      .map((child) => place(child, row + 1))
    const x =
      xs.length > 0
        ? (Math.min(...xs) + Math.max(...xs)) / 2
        : nextLeaf++ * (NODE_WIDTH + COLUMN_GAP)
    positions.set(id, { x, y: row * (NODE_HEIGHT + ROW_GAP) })
    return x
  }

  for (const node of nodes) {
    if (!hasParent.has(node.id)) place(node.id, 0)
  }
  return positions
}
