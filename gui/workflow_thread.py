from PySide6.QtCore import QThread, Signal

from core.workflow import WorkflowEngine


class WorkflowExecutionThread(QThread):
    node_status_changed = Signal(str, str, dict)
    execution_completed = Signal(dict)
    execution_failed = Signal(str)
    log_message = Signal(str, str)

    def __init__(self, engine: WorkflowEngine, initial_input: dict, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.initial_input = initial_input

    def run(self):
        try:
            def progress_callback(node_id: str, status: str, data: dict):
                self.node_status_changed.emit(node_id, status, data)

            results = self.engine.run(self.initial_input, progress_callback)
            self.execution_completed.emit(results)
        except Exception as e:
            self.execution_failed.emit(str(e))
