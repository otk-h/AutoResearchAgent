"""
Composite pattern implementation for workflow nodes.

LeafNode wraps a single BaseAgent. CompositeNode contains a sub-workflow
(WorkflowGraph) and exposes the exact same INode interface. This allows
arbitrary nesting — a sub-workflow can itself contain nested sub-workflows.
"""

from __future__ import annotations

import threading
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Optional

from utils.logger import setup_logger

if TYPE_CHECKING:
    from core.agents.base_agent import BaseAgent  # noqa: F401

logger = setup_logger("Workflow.Node")

# ---------------------------------------------------------------------------
# Global recursion guard: tracks CompositeNode nesting depth per thread.
# ---------------------------------------------------------------------------
_MAX_NESTING_DEPTH = 20
_depth_counter = threading.local()


def _enter_composite() -> int:
    """Increment the nesting counter for the current thread and return the new depth."""
    if not hasattr(_depth_counter, "value"):
        _depth_counter.value = 0
    _depth_counter.value += 1
    if _depth_counter.value > _MAX_NESTING_DEPTH:
        logger.error(
            "CompositeNode nesting depth exceeded %d — possible infinite recursion",
            _MAX_NESTING_DEPTH,
        )
        raise RecursionError(
            f"CompositeNode nesting depth exceeded {_MAX_NESTING_DEPTH}"
        )
    return _depth_counter.value


def _exit_composite() -> int:
    """Decrement the nesting counter for the current thread and return the new depth."""
    if not hasattr(_depth_counter, "value"):
        _depth_counter.value = 0
    _depth_counter.value = max(0, _depth_counter.value - 1)
    return _depth_counter.value


# ---------------------------------------------------------------------------
# Core classes
# ---------------------------------------------------------------------------


class INode(ABC):
    """Component interface — both LeafNode and CompositeNode expose this.

    This is the "Component" role in the Composite design pattern. Clients
    interact with INode instances without knowing whether they are dealing
    with a single agent or an entire sub-workflow.
    """

    @abstractmethod
    def execute(self, inputs: dict) -> dict:
        """Run this node and return its output dict.

        Args:
            inputs: Key-value inputs fed into the node (or sub-workflow).

        Returns:
            A dict of results produced by this node.
        """
        ...


class LeafNode(INode):
    """Wraps a single BaseAgent. The "Leaf" in the Composite pattern.

    Attributes:
        node_id: Unique identifier for this node within the workflow graph.
        agent: The BaseAgent instance this node delegates to.
        state: Mirror of the underlying agent's state (for convenience).
    """

    def __init__(self, node_id: str, agent: "BaseAgent"):
        self.node_id = node_id
        self.agent = agent
        self.state = agent.state
        self.logger = setup_logger(f"Workflow.LeafNode.{node_id}")

    def execute(self, inputs: dict) -> dict:
        """Delegate execution to the wrapped agent and sync state.

        Args:
            inputs: Forwarded to ``agent.execute()``.

        Returns:
            The agent's result dict.
        """
        self.logger.debug("LeafNode '%s' starting execution", self.node_id)
        result = self.agent.execute(inputs)
        self.state = self.agent.state
        self.logger.debug(
            "LeafNode '%s' finished — state=%s", self.node_id, self.state
        )
        return result

    def __repr__(self) -> str:
        return f"LeafNode(id={self.node_id!r}, agent={self.agent.config.name!r})"


class CompositeNode(INode):
    """Contains a sub-workflow (WorkflowGraph). The "Composite" in the pattern.

    A CompositeNode holds a complete WorkflowGraph and delegates its
    ``execute()`` to a WorkflowEngine (loaded lazily to avoid circular
    imports).  Because a CompositeNode *is* an INode, the engine treats it
    exactly like a LeafNode — enabling transparent nesting.

    Attributes:
        node_id: Unique identifier within the parent graph.
        name: Human-readable label (defaults to "SubWorkflow").
        state: Current execution state ("idle", "running", "completed", "failed").
    """

    def __init__(self, node_id: str, name: str = "SubWorkflow"):
        self.node_id = node_id
        self.name = name
        self.state: str = "idle"
        self._sub_workflow: Optional["WorkflowGraph"] = None  # noqa: F821
        self.logger = setup_logger(f"Workflow.CompositeNode.{node_id}")

    # ------------------------------------------------------------------
    # Sub-workflow wiring
    # ------------------------------------------------------------------

    @property
    def sub_workflow(self):
        return self._sub_workflow

    def set_workflow(self, workflow) -> None:
        """Attach a WorkflowGraph that will execute when this node runs.

        Args:
            workflow: A fully constructed ``WorkflowGraph`` instance.
        """
        if workflow is None:
            raise ValueError("Cannot set sub-workflow to None")
        self._sub_workflow = workflow
        self.logger.debug(
            "CompositeNode '%s': sub-workflow attached (%d nodes)",
            self.node_id,
            len(list(workflow.nodes)),
        )

    # ------------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------------

    def execute(self, inputs: dict) -> dict:
        """Run the sub-workflow via a WorkflowEngine.

        The WorkflowEngine is imported lazily here to avoid a circular
        dependency between the ``node``, ``workflow_graph``, and
        ``workflow_engine`` modules.  Nesting depth is tracked per-thread
        and guarded against infinite recursion.

        Args:
            inputs: Initial inputs passed to the sub-workflow engine.

        Returns:
            The aggregated output dict produced by the sub-workflow.

        Raises:
            ValueError: If no sub-workflow has been configured.
            RecursionError: If nesting depth exceeds ``_MAX_NESTING_DEPTH``.
        """
        if self._sub_workflow is None:
            raise ValueError(
                f"CompositeNode '{self.node_id}' has no sub-workflow attached. "
                "Call set_workflow() before execute()."
            )

        depth = _enter_composite()
        self.logger.debug(
            "CompositeNode '%s' entering (nesting depth=%d)", self.node_id, depth
        )
        self.state = "running"

        try:
            # Lazy import to break circular dependency:
            #   node -> workflow_graph -> [workflow_engine imports node]
            from core.workflow.workflow_engine import WorkflowEngine  # noqa: I001

            engine = WorkflowEngine(workflow=self._sub_workflow)
            result = engine.execute(inputs)
            self.state = "completed"
            self.logger.debug(
                "CompositeNode '%s' completed (nesting depth=%d)", self.node_id, depth
            )
            return result
        except Exception:
            self.state = "failed"
            self.logger.exception(
                "CompositeNode '%s' failed (nesting depth=%d)", self.node_id, depth
            )
            raise
        finally:
            _exit_composite()

    def __repr__(self) -> str:
        sub = (
            f"sub_workflow=({len(list(self._sub_workflow.nodes))} nodes)"
            if self._sub_workflow is not None
            else "sub_workflow=None"
        )
        return f"CompositeNode(id={self.node_id!r}, name={self.name!r}, {sub})"
