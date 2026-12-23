"""Directed topology graph; edges point downstream, towards the UEs (system_design.md §1.2)."""

from collections.abc import Hashable, Iterable

import networkx as nx


class TopologyGraph[NodeT: Hashable]:
    """Read-only traversal helpers. Nodes may be component keys or ids."""

    def __init__(self, nodes: Iterable[NodeT], edges: Iterable[tuple[NodeT, NodeT]]) -> None:
        graph: nx.DiGraph = nx.DiGraph()
        graph.add_nodes_from(nodes)
        graph.add_edges_from(edges)
        if not nx.is_directed_acyclic_graph(graph):
            raise ValueError("Topology edges must not form a cycle")
        self._graph = nx.freeze(graph)
        self._undirected = graph.to_undirected(as_view=True)

    def upstream(self, node: NodeT) -> dict[NodeT, int]:
        """All ancestors mapped to their distance in hops, nearest first."""
        return self._reachable(self._graph.reverse(copy=False), node)

    def downstream(self, node: NodeT) -> dict[NodeT, int]:
        """All descendants mapped to their distance in hops, nearest first."""
        return self._reachable(self._graph, node)

    def impact_set(self, node: NodeT) -> set[NodeT]:
        """The node itself plus everything downstream of it."""
        return {node, *self.downstream(node)}

    def hop_distance(self, a: NodeT, b: NodeT) -> int | None:
        """Hops between two nodes ignoring direction; None if they are not connected."""
        try:
            return nx.shortest_path_length(self._undirected, a, b)
        except nx.NetworkXNoPath:
            return None

    def on_one_path(self, a: NodeT, b: NodeT) -> bool:
        """Whether one node depends on the other: traffic to the UEs passes through both."""
        return nx.has_path(self._graph, a, b) or nx.has_path(self._graph, b, a)

    @staticmethod
    def _reachable(graph: nx.DiGraph, node: NodeT) -> dict[NodeT, int]:
        distances = dict(nx.single_source_shortest_path_length(graph, node))
        del distances[node]
        return distances
