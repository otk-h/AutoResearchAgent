from __future__ import annotations

import networkx as nx
from collections import deque
from typing import Iterator, Optional, TYPE_CHECKING

from utils.logger import setup_logger

if TYPE_CHECKING:
    from core.workflow.node import INode
    from core.agents.base_agent import BaseAgent

logger = setup_logger("Workflow.Graph")


class WorkflowGraph:
    def __init__(self):
        self._graph = nx.DiGraph()
        self._node_map: dict[str, "INode"] = {}
        self._edge_conditions: dict[tuple[str, str], str] = {}
        self.node_configs: dict[str, "BaseAgent"] = {}
        self.composites: dict[str, "WorkflowGraph"] = {}

    # -- Node / edge management --------------------------------------------

    def add_node(self, node: "INode"):
        nid = node.node_id
        if self._graph.has_node(nid):
            raise ValueError(f"Node '{nid}' already exists")
        self._graph.add_node(nid)
        self._node_map[nid] = node
        logger.debug("Added node '%s' (%s)", nid, type(node).__name__)

    def add_edge(self, source_id: str, target_id: str, condition: str = ""):
        for nid in (source_id, target_id):
            if not self._graph.has_node(nid):
                raise ValueError(f"Node '{nid}' not found — add it first")
        self._graph.add_edge(source_id, target_id)
        if condition and condition.strip():
            self._edge_conditions[(source_id, target_id)] = condition.strip()
        logger.debug("Added edge: %s -> %s%s", source_id, target_id,
                     f" [condition: {condition}]" if condition else "")

    # -- Validation --------------------------------------------------------

    def validate(self) -> bool:
        if self._graph.number_of_nodes() == 0:
            raise ValueError("WorkflowGraph is empty")
        if not nx.is_directed_acyclic_graph(self._graph):
            try:
                cycle = nx.find_cycle(self._graph)
                cycle_str = " -> ".join(u for u, v in cycle) + " -> " + cycle[0][0]
            except nx.NetworkXNoCycle:
                cycle_str = "<unknown>"
            raise ValueError(f"WorkflowGraph contains a cycle: {cycle_str}")
        return True

    # -- Topological -------------------------------------------------------

    def topological_sort(self) -> list[str]:
        self.validate()
        return list(nx.topological_sort(self._graph))

    def get_topological_levels(self) -> list[list[str]]:
        self.validate()
        levels: dict[str, int] = {}
        for nid in nx.topological_sort(self._graph):
            preds = list(self._graph.predecessors(nid))
            levels[nid] = 0 if not preds else 1 + max(levels[p] for p in preds)
        max_lvl = max(levels.values()) if levels else 0
        result: list[list[str]] = [[] for _ in range(max_lvl + 1)]
        for nid, lvl in levels.items():
            result[lvl].append(nid)
        return result

    # -- Neighbour queries -------------------------------------------------

    def get_upstream(self, node_id: str) -> list[str]:
        return list(self._graph.predecessors(node_id))

    def get_downstream(self, node_id: str) -> list[str]:
        return list(self._graph.successors(node_id))

    def input_nodes(self) -> list[str]:
        return [n for n in self._graph.nodes if self._graph.in_degree(n) == 0]

    def output_nodes(self) -> list[str]:
        return [n for n in self._graph.nodes if self._graph.out_degree(n) == 0]

    # -- Accessors ---------------------------------------------------------

    def get_node(self, node_id: str) -> "INode":
        if node_id not in self._node_map:
            raise KeyError(f"Node '{node_id}' not found")
        return self._node_map[node_id]

    def has_path(self, source: str, target: str) -> bool:
        try:
            return nx.has_path(self._graph, source, target)
        except nx.NodeNotFound:
            return False

    @property
    def nodes(self) -> Iterator[tuple[str, "INode"]]:
        yield from self._node_map.items()

    def get_edge_condition(self, source_id: str, target_id: str) -> str:
        return self._edge_conditions.get((source_id, target_id), "")

    @property
    def edges(self) -> Iterator[tuple[str, str]]:
        yield from self._graph.edges()

    def __len__(self) -> int:
        return self._graph.number_of_nodes()

    def __contains__(self, node_id: str) -> bool:
        return node_id in self._node_map

    def __repr__(self) -> str:
        return f"WorkflowGraph(nodes={self._graph.number_of_nodes()}, edges={self._graph.number_of_edges()})"
