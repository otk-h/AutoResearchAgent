from typing import Callable, Optional
import threading

from core.workflow.workflow_graph import WorkflowGraph
from core.workflow.scheduler import ISchedulingStrategy, SequentialStrategy
from core.workflow.event_bus import EventBus
from utils.logger import setup_logger

logger = setup_logger(__name__)


class WorkflowEngine:
    def __init__(self, workflow: WorkflowGraph,
                 strategy: Optional[ISchedulingStrategy] = None,
                 event_bus: Optional[EventBus] = None):
        self.graph = workflow
        self.strategy = strategy or SequentialStrategy()
        self.event_bus = event_bus or EventBus()
        self._is_running = False
        self._progress: dict[str, str] = {}

    @property
    def is_running(self) -> bool:
        return self._is_running

    def set_strategy(self, strategy: ISchedulingStrategy):
        self.strategy = strategy
        logger.info("Strategy switched to %s", type(strategy).__name__)

    def run(self, initial_input: dict, progress_callback: Optional[Callable] = None) -> dict:
        if self._is_running:
            raise RuntimeError("WorkflowEngine is already running")

        try:
            self.graph.validate()
        except ValueError as e:
            raise ValueError(f"Invalid workflow: {e}")

        entry_nodes = self.graph.input_nodes()
        exit_nodes = self.graph.output_nodes()

        if not entry_nodes:
            raise ValueError("No input nodes found — at least one entry point required")

        logger.info("Engine starting: %d nodes, inputs=%s, outputs=%s",
                     len(self.graph), entry_nodes, exit_nodes)

        for nid in entry_nodes:
            self.event_bus.publish(f"node.{nid}.input", initial_input)

        self._is_running = True
        self._progress.clear()

        try:
            results = self.strategy.execute(
                graph=self.graph,
                event_bus=self.event_bus,
                progress_callback=self._wrap_callback(progress_callback),
                initial_input=initial_input,
            )
        except Exception:
            logger.exception("Workflow execution failed")
            raise
        finally:
            self._is_running = False

        all_ok = all(
            results.get(nid, {}).get("status") != "failed"
            for nid, _ in self.graph.nodes
        )
        results["__meta__"] = {
            "success": all_ok,
            "total_nodes": len(self.graph),
            "entry_nodes": entry_nodes,
            "exit_nodes": exit_nodes,
            "strategy": type(self.strategy).__name__,
        }

        logger.info("Engine finished. success=%s", all_ok)
        return results

    def execute(self, inputs: dict) -> dict:
        return self.run(inputs)

    def run_async(
        self,
        initial_input: dict,
        on_completed: Optional[Callable[[dict], None]] = None,
        on_error: Optional[Callable[[str], None]] = None,
        progress_callback: Optional[Callable] = None,
    ) -> threading.Thread:
        """Execute the workflow asynchronously in a daemon thread.

        Returns the Thread handle immediately.  The caller may ``join()`` or
        check ``is_alive()`` — it is not required to do either.

        Args:
            initial_input: Input dict fed to entry nodes.
            on_completed: Called with the full results dict on success.
            on_error: Called with the error message string on failure.
            progress_callback: Forwarded to the scheduling strategy.

        Returns:
            The running ``threading.Thread``.
        """
        self.graph.validate()

        def _target():
            try:
                results = self.run(initial_input, progress_callback)
                if on_completed:
                    try:
                        on_completed(results)
                    except Exception:
                        logger.exception("on_completed callback raised")
            except Exception as exc:
                logger.exception("Async workflow execution failed")
                if on_error:
                    try:
                        on_error(str(exc))
                    except Exception:
                        logger.exception("on_error callback raised")

        thread = threading.Thread(target=_target, daemon=True)
        thread.start()
        logger.info("Async workflow started in thread %s", thread.name)
        return thread

    def get_progress(self) -> dict[str, str]:
        return dict(self._progress)

    def _wrap_callback(self, user_callback: Optional[Callable]) -> Callable:
        def wrapper(node_id: str, status: str, data: dict):
            self._progress[node_id] = status
            if user_callback:
                try:
                    user_callback(node_id, status, data)
                except Exception:
                    logger.exception("User callback raised for '%s'", node_id)
        return wrapper
