"""
Scheduling strategies for workflow execution.

Provides the Strategy pattern for executing a WorkflowGraph:
  - SequentialStrategy: topological sort, one node at a time.
  - ParallelStrategy:  topological levels, concurrent nodes within each level.

Works with the INode / LeafNode / CompositeNode hierarchy from
``core.workflow.node`` and the WorkflowGraph from ``core.workflow.workflow_graph``.
"""

import threading
from abc import ABC, abstractmethod
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable, Optional

from core.agents.base_agent import AgentState
from core.workflow.workflow_graph import WorkflowGraph
from core.workflow.node import INode, LeafNode, CompositeNode
from utils.logger import setup_logger

logger = setup_logger(__name__)


# ---------------------------------------------------------------------------
# Scheduling strategies
# ---------------------------------------------------------------------------

class ISchedulingStrategy(ABC):
    """Abstract strategy for executing a WorkflowGraph."""

    @abstractmethod
    def execute(
        self,
        graph: WorkflowGraph,
        event_bus: "EventBus",  # noqa: F821
        progress_callback: Optional[Callable] = None,
        initial_input: Optional[dict] = None,
    ) -> dict:
        """Execute the workflow graph and return ``{node_id: result_dict}``.

        Parameters
        ----------
        graph :
            The workflow to execute.
        event_bus :
            Event bus for publishing per-node results on topics
            ``"node.<id>.finished"``.
        progress_callback :
            Optional ``(node_id, status, data: dict)`` invoked before, during,
            and after each node execution.  ``data`` contains ``message``
            (str), ``tokens`` (int), and ``elapsed`` (float).
        initial_input :
            Initial input dict fed to entry nodes (nodes with no upstream).
        """
        ...


class SequentialStrategy(ISchedulingStrategy):
    """Executes nodes one-by-one in topological order."""

    def execute(
        self,
        graph: WorkflowGraph,
        event_bus: "EventBus",  # noqa: F821
        progress_callback: Optional[Callable] = None,
        initial_input: Optional[dict] = None,
    ) -> dict:
        results: dict[str, dict] = {}
        failed_nodes: set[str] = set()

        order = graph.topological_sort()
        logger.info(
            "SequentialStrategy executing %d node(s), order: %s",
            len(order), order,
        )

        for node_id in order:
            node = graph.get_node(node_id)
            node_label = _node_label(node, node_id)

            # ---- Check upstream dependencies -------------------------------
            upstream = set(graph.get_upstream(node_id))
            upstream_failed = upstream & failed_nodes
            if upstream_failed:
                logger.warning(
                    "Skipping node '%s' because upstream node(s) failed: %s",
                    node_id, upstream_failed,
                )
                _set_node_state(node, "failed")
                failed_nodes.add(node_id)
                if progress_callback:
                    progress_callback(
                        node_id, "skipped",
                        _make_progress_data(f"Skipped: upstream {upstream_failed} failed"),
                    )
                results[node_id] = {
                    "status": "skipped",
                    "reason": f"Upstream nodes failed: {upstream_failed}",
                }
                continue

            # ---- Build input dict from upstream results --------------------
            inputs = self._collect_inputs(node_id, graph, results)
            # Merge initial_input for entry nodes (nodes with no upstream)
            if not upstream and initial_input:
                inputs = {**initial_input, **inputs}

            # ---- Check edge conditions (conditional branching) --------------
            if upstream:
                any_active = False
                for up_id in upstream:
                    cond = graph.get_edge_condition(up_id, node_id)
                    if _evaluate_condition(cond, inputs):
                        any_active = True
                        break
                if not any_active:
                    logger.info(
                        "Skipping node '%s' — all incoming edges blocked by conditions",
                        node_id,
                    )
                    _set_node_state(node, "skipped")
                    failed_nodes.add(node_id)
                    if progress_callback:
                        progress_callback(
                            node_id, "skipped",
                            _make_progress_data("Skipped: all incoming edge conditions evaluated to False"),
                        )
                    results[node_id] = {
                        "status": "skipped",
                        "reason": "All incoming edge conditions evaluated to False",
                    }
                    continue

            # ---- Notify WAITING --------------------------------------------
            _set_node_state(node, "waiting")
            logger.debug("Node '%s' -> WAITING", node_id)
            if progress_callback:
                progress_callback(node_id, "waiting",
                                  _make_progress_data(f"Waiting to execute {node_label}"))

            # ---- Execute ---------------------------------------------------
            try:
                _set_node_state(node, "running")
                logger.info("Node '%s' (%s) -> RUNNING", node_id, node_label)
                if progress_callback:
                    progress_callback(node_id, "running",
                                      _make_progress_data(f"Executing {node_label}..."))

                result = node.execute(inputs)

                _set_node_state(node, "completed")
                results[node_id] = result
                logger.info("Node '%s' (%s) -> COMPLETED", node_id, node_label)
                if progress_callback:
                    stats = _extract_agent_stats(node)
                    progress_callback(node_id, "completed",
                                      _make_progress_data(f"{node_label} completed",
                                                          tokens=stats["tokens"],
                                                          elapsed=stats["elapsed"]))

                # Publish result on event bus
                event_bus.publish(f"node.{node_id}.finished", result)

            except Exception as exc:
                _set_node_state(node, "failed")
                failed_nodes.add(node_id)
                error_result = {"status": "failed", "error": str(exc)}
                results[node_id] = error_result
                logger.error("Node '%s' (%s) -> FAILED: %s",
                             node_id, node_label, exc)
                if progress_callback:
                    stats = _extract_agent_stats(node)
                    progress_callback(node_id, "failed",
                                      _make_progress_data(f"{node_label} failed: {exc}",
                                                          tokens=stats["tokens"],
                                                          elapsed=stats["elapsed"]))
                event_bus.publish(f"node.{node_id}.finished", error_result)

        return results

    # ------------------------------------------------------------------

    @staticmethod
    def _collect_inputs(
        node_id: str,
        graph: WorkflowGraph,
        results: dict[str, dict],
    ) -> dict:
        """Collect outputs from ALL ancestor nodes transitively.

        Walks backward from *node_id* through the graph to gather every
        ancestor's output.  Status-only fields are excluded.  Closer
        ancestors override farther ones when keys collide.
        """
        from collections import deque

        ancestors: list[str] = []
        visited: set[str] = set()
        queue: deque[str] = deque([node_id])
        while queue:
            current = queue.popleft()
            for up_id in graph.get_upstream(current):
                if up_id not in visited:
                    visited.add(up_id)
                    ancestors.append(up_id)
                    queue.append(up_id)

        inputs: dict = {}
        for anc_id in ancestors:
            anc_result = results.get(anc_id, {})
            for key, value in anc_result.items():
                if key in ("status", "error", "reason"):
                    continue
                inputs[key] = value
        return inputs


class ParallelStrategy(ISchedulingStrategy):
    """Executes nodes level-by-level using a thread pool.

    Nodes within the same topological level have no mutual dependencies
    and are executed concurrently via ``ThreadPoolExecutor``.  All nodes
    in a level must finish (or fail) before the next level is started.
    """

    DEFAULT_MAX_WORKERS = 4

    def __init__(self, max_workers: int = DEFAULT_MAX_WORKERS):
        self.max_workers = max_workers

    def execute(
        self,
        graph: WorkflowGraph,
        event_bus: "EventBus",  # noqa: F821
        progress_callback: Optional[Callable] = None,
        initial_input: Optional[dict] = None,
    ) -> dict:
        results: dict[str, dict] = {}
        failed_nodes: set[str] = set()
        lock = threading.Lock()

        levels = graph.get_topological_levels()
        total_nodes = sum(len(lv) for lv in levels)
        logger.info(
            "ParallelStrategy executing %d node(s) across %d level(s), "
            "max_workers=%d",
            total_nodes, len(levels), self.max_workers,
        )

        for level_idx, level in enumerate(levels):
            logger.info(
                "Parallel level %d/%d (%d node(s)): %s",
                level_idx + 1, len(levels), len(level), level,
            )

            with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
                futures = {
                    executor.submit(
                        self._execute_node,
                        node_id, graph, event_bus, results,
                        failed_nodes, lock, progress_callback, initial_input,
                    ): node_id
                    for node_id in level
                }

                for future in as_completed(futures):
                    node_id = futures[future]
                    try:
                        node_result = future.result()
                    except Exception as exc:
                        logger.error(
                            "Unexpected error in worker thread for '%s': %s",
                            node_id, exc,
                        )
                        with lock:
                            failed_nodes.add(node_id)
                            results[node_id] = {
                                "status": "failed",
                                "error": f"Worker error: {exc}",
                            }
                    else:
                        with lock:
                            results[node_id] = node_result
                            if node_result.get("status") == "failed":
                                failed_nodes.add(node_id)

        return dict(results)

    # ------------------------------------------------------------------

    @staticmethod
    def _collect_inputs_threadsafe(
        node_id: str,
        graph: WorkflowGraph,
        results: dict[str, dict],
    ) -> dict:
        """Thread-safe wrapper around ``SequentialStrategy._collect_inputs``.
        The caller must hold the shared lock while invoking this method.
        """
        return SequentialStrategy._collect_inputs(node_id, graph, results)

    @classmethod
    def _execute_node(
        cls,
        node_id: str,
        graph: WorkflowGraph,
        event_bus: "EventBus",  # noqa: F821
        results: dict[str, dict],
        failed_nodes: set[str],
        lock: threading.Lock,
        progress_callback: Optional[Callable],
        initial_input: Optional[dict] = None,
    ) -> dict:
        """Execute a single node -- safe to call from a worker thread."""
        node = graph.get_node(node_id)
        node_label = _node_label(node, node_id)

        # -- Check upstream failures (thread-safe read) ----------------------
        with lock:
            upstream = set(graph.get_upstream(node_id))
            upstream_failed = upstream & failed_nodes

        if upstream_failed:
            _set_node_state(node, "failed")
            with lock:
                failed_nodes.add(node_id)
            if progress_callback:
                progress_callback(node_id, "skipped",
                                  _make_progress_data(f"Skipped: upstream {upstream_failed} failed"))
            logger.warning(
                "Skipping node '%s' because upstream node(s) failed: %s",
                node_id, upstream_failed,
            )
            return {
                "status": "skipped",
                "reason": f"Upstream nodes failed: {upstream_failed}",
            }

        # -- Build inputs (thread-safe) --------------------------------------
        with lock:
            inputs = cls._collect_inputs_threadsafe(node_id, graph, results)
            # Merge initial_input for entry nodes (nodes with no upstream)
            if not upstream and initial_input:
                inputs = {**initial_input, **inputs}

        # -- Check edge conditions (conditional branching) -------------------
        if upstream:
            any_active = False
            for up_id in upstream:
                cond = graph.get_edge_condition(up_id, node_id)
                if _evaluate_condition(cond, inputs):
                    any_active = True
                    break
            if not any_active:
                _set_node_state(node, "skipped")
                with lock:
                    failed_nodes.add(node_id)
                if progress_callback:
                    progress_callback(node_id, "skipped",
                                      _make_progress_data("Skipped: all incoming edge conditions evaluated to False"))
                logger.info(
                    "Skipping node '%s' — all incoming edges blocked by conditions",
                    node_id,
                )
                return {
                    "status": "skipped",
                    "reason": "All incoming edge conditions evaluated to False",
                }

        # -- Notify WAITING --------------------------------------------------
        _set_node_state(node, "waiting")
        if progress_callback:
            progress_callback(node_id, "waiting",
                              _make_progress_data(f"Waiting to execute {node_label}"))

        # -- Execute ---------------------------------------------------------
        try:
            _set_node_state(node, "running")
            if progress_callback:
                progress_callback(node_id, "running",
                                  _make_progress_data(f"Executing {node_label}..."))

            result = node.execute(inputs)

            _set_node_state(node, "completed")
            if progress_callback:
                stats = _extract_agent_stats(node)
                progress_callback(node_id, "completed",
                                  _make_progress_data(f"{node_label} completed",
                                                      tokens=stats["tokens"],
                                                      elapsed=stats["elapsed"]))
            event_bus.publish(f"node.{node_id}.finished", result)
            logger.info("Node '%s' (%s) -> COMPLETED", node_id, node_label)
            return result

        except Exception as exc:
            _set_node_state(node, "failed")
            error_result = {"status": "failed", "error": str(exc)}
            with lock:
                failed_nodes.add(node_id)
            if progress_callback:
                progress_callback(node_id, "failed",
                                  _make_progress_data(f"{node_label} failed: {exc}"))
            event_bus.publish(f"node.{node_id}.finished", error_result)
            logger.error("Node '%s' (%s) -> FAILED: %s",
                         node_id, node_label, exc)
            return error_result


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _evaluate_condition(condition: str, context: dict) -> bool:
    """Evaluate a condition string against a context dict.

    Returns True if the condition is empty or evaluates truthy.
    Returns False if the condition evaluates falsy or raises an exception.
    """
    if not condition or not condition.strip():
        return True
    try:
        return bool(eval(condition, {"__builtins__": {}}, context))
    except Exception as e:
        logger.warning("Condition evaluation failed: '%s' — %s", condition, e)
        return False


def _node_label(node: INode, fallback_id: str) -> str:
    """Return a human-readable label for *node*."""
    if isinstance(node, LeafNode):
        return node.agent.config.name
    if isinstance(node, CompositeNode):
        return node.name
    # Generic fallback
    return getattr(node, "name", fallback_id)


def _set_node_state(node: INode, state: str) -> None:
    """Set the ``state`` attribute on a node, handling both LeafNode and
    CompositeNode conventions.

    - **LeafNode**: delegates to ``agent.state`` (``AgentState`` enum).
    - **CompositeNode**: sets the plain ``state`` string directly.
    """
    if isinstance(node, LeafNode):
        try:
            node.agent.state = AgentState(state)
        except (ValueError, AttributeError):
            node.agent.state = AgentState.FAILED
    elif isinstance(node, CompositeNode):
        node.state = state
    else:
        # Fallback for any other INode implementation
        try:
            node.state = state
        except AttributeError:
            pass


def _extract_agent_stats(node: INode) -> dict:
    """Extract token usage and execution time from a node's agent."""
    if isinstance(node, LeafNode):
        agent = node.agent
        return {
            "tokens": agent.token_usage.get("total_tokens", 0),
            "elapsed": agent.execution_time,
        }
    return {"tokens": 0, "elapsed": 0.0}


def _make_progress_data(message: str, tokens: int = 0, elapsed: float = 0.0) -> dict:
    """Build a progress data dict for the progress_callback."""
    return {"message": message, "tokens": tokens, "elapsed": elapsed}
