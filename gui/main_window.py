from PySide6.QtWidgets import (
    QMainWindow, QToolBar, QStatusBar, QMessageBox, QInputDialog,
    QMenuBar, QMenu, QDockWidget,
)
from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import QAction, QKeySequence, QUndoStack

from gui.node_editor.canvas import WorkflowScene, WorkflowView
from gui.node_editor.agent_palette import AgentPalette
from gui.node_editor.node_item import NodeItem
from gui.commands.editor_commands import (
    AddNodeCommand, RemoveNodeCommand, ConnectEdgeCommand, DisconnectEdgeCommand,
)
from gui.panels.property_panel import PropertyPanel
from gui.panels.monitor_panel import MonitorPanel
from gui.panels.result_panel import ResultPanel
from gui.panels.history_panel import HistoryPanel
from gui.workflow_thread import WorkflowExecutionThread
from core.llm import DeepSeekAdapter
from core.workflow import WorkflowSerializer, WorkflowEngine, SequentialStrategy, ParallelStrategy
from core.workflow.execution_history import ExecutionHistory, ExecutionRecord
from utils.id_generator import generate_id
from utils.logger import setup_logger

logger = setup_logger("MainWindow")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("AutoResearch — Multi-Agent Workflow Orchestration")
        self.setMinimumSize(1200, 800)
        self.setStyleSheet("QMainWindow { background-color: #1E1E1E; }")

        self.llm_provider = DeepSeekAdapter()
        self.undo_stack = QUndoStack(self)
        self.exec_thread = None
        self.execution_history = ExecutionHistory()

        self._setup_scene()
        self._setup_docks()
        self._setup_menu()
        self._setup_toolbar()
        self._setup_statusbar()
        self._setup_connections()

        self._create_default_workflow()
        self.history_panel.load_records(self.execution_history.records)

    # -- Scene ---------------------------------------------------------------

    def _setup_scene(self):
        self.scene = WorkflowScene()
        self.view = WorkflowView(self.scene)
        self.view.setFocusPolicy(Qt.StrongFocus)
        self.setCentralWidget(self.view)

    # -- Docks ---------------------------------------------------------------

    def _setup_docks(self):
        self.palette = AgentPalette()
        self.palette.agent_drag_started.connect(self._on_agent_drag)
        self.addDockWidget(Qt.LeftDockWidgetArea, self.palette)

        self.property_panel = PropertyPanel()
        self.property_panel.config_changed.connect(self._on_config_changed)
        self.addDockWidget(Qt.RightDockWidgetArea, self.property_panel)

        self.monitor_panel = MonitorPanel()
        self.addDockWidget(Qt.BottomDockWidgetArea, self.monitor_panel)

        self.result_panel = ResultPanel()
        self.addDockWidget(Qt.BottomDockWidgetArea, self.result_panel)

        self.history_panel = HistoryPanel()
        self.addDockWidget(Qt.RightDockWidgetArea, self.history_panel)

    # -- Menu ----------------------------------------------------------------

    def _setup_menu(self):
        menubar = self.menuBar()
        menubar.setStyleSheet("QMenuBar { background-color: #2C2C2C; color: #ECF0F1; }")

        file_menu = menubar.addMenu("&File")
        new_action = QAction("New Workflow", self)
        new_action.setShortcut(QKeySequence.New)
        new_action.triggered.connect(self._new_workflow)
        file_menu.addAction(new_action)

        save_action = QAction("Export Workflow JSON", self)
        save_action.triggered.connect(self._export_workflow)
        file_menu.addAction(save_action)

        file_menu.addSeparator()
        quit_action = QAction("Quit", self)
        quit_action.setShortcut(QKeySequence.Quit)
        quit_action.triggered.connect(self.close)
        file_menu.addAction(quit_action)

        edit_menu = menubar.addMenu("&Edit")
        undo_action = self.undo_stack.createUndoAction(self, "Undo")
        undo_action.setShortcut(QKeySequence.Undo)
        edit_menu.addAction(undo_action)

        redo_action = self.undo_stack.createRedoAction(self, "Redo")
        redo_action.setShortcut(QKeySequence.Redo)
        edit_menu.addAction(redo_action)

        edit_menu.addSeparator()
        del_action = QAction("Delete Selected", self)
        del_action.setShortcut(QKeySequence.Delete)
        del_action.triggered.connect(self._delete_selected)
        edit_menu.addAction(del_action)

    # -- Toolbar -------------------------------------------------------------

    def _setup_toolbar(self):
        toolbar = QToolBar("Main")
        toolbar.setMovable(False)
        toolbar.setStyleSheet("QToolBar { background-color: #2C2C2C; spacing: 4px; padding: 4px; }")
        self.addToolBar(Qt.TopToolBarArea, toolbar)

        run_btn = QAction("Run", self)
        run_btn.setShortcut(QKeySequence("F5"))
        run_btn.triggered.connect(self._on_run)
        toolbar.addAction(run_btn)

        stop_btn = QAction("Stop", self)
        stop_btn.triggered.connect(self._on_stop)
        toolbar.addAction(stop_btn)

        toolbar.addSeparator()

        add_input_btn = QAction("+Input", self)
        add_input_btn.triggered.connect(lambda: self._add_node_at_center("input"))
        toolbar.addAction(add_input_btn)

        add_output_btn = QAction("+Output", self)
        add_output_btn.triggered.connect(lambda: self._add_node_at_center("output"))
        toolbar.addAction(add_output_btn)

        add_router_btn = QAction("+Router", self)
        add_router_btn.triggered.connect(lambda: self._add_node_at_center("router"))
        toolbar.addAction(add_router_btn)

        add_search_btn = QAction("+Search", self)
        add_search_btn.triggered.connect(lambda: self._add_node_at_center("search"))
        toolbar.addAction(add_search_btn)

        add_writer_btn = QAction("+Writer", self)
        add_writer_btn.triggered.connect(lambda: self._add_node_at_center("writer"))
        toolbar.addAction(add_writer_btn)

        add_coder_btn = QAction("+Coder", self)
        add_coder_btn.triggered.connect(lambda: self._add_node_at_center("coder"))
        toolbar.addAction(add_coder_btn)

        add_review_btn = QAction("+Review", self)
        add_review_btn.triggered.connect(lambda: self._add_node_at_center("review"))
        toolbar.addAction(add_review_btn)

        add_research_btn = QAction("+Research", self)
        add_research_btn.triggered.connect(lambda: self._add_node_at_center("research"))
        toolbar.addAction(add_research_btn)

    # -- Status bar ----------------------------------------------------------

    def _setup_statusbar(self):
        self.status_bar = QStatusBar()
        self.status_bar.setStyleSheet("QStatusBar { background-color: #2C2C2C; color: #ECF0F1; }")
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("Ready — Drag agents from palette or use toolbar buttons")

    # -- Connections ---------------------------------------------------------

    def _setup_connections(self):
        self.scene.node_added.connect(self._on_scene_node_added)
        self.scene.edge_created.connect(self._on_scene_edge_created)
        self.scene.node_removed.connect(self._on_scene_node_removed)
        self.scene.node_selected.connect(self._on_scene_node_selected)
        self.scene.edge_selected.connect(self._on_scene_edge_selected)
        self.property_panel.edge_config_changed.connect(self._on_edge_config_changed)
        self.history_panel.re_run_requested.connect(self._on_history_re_run)

    # -- Node management -----------------------------------------------------

    def _on_agent_drag(self, agent_type: str):
        center = self.view.mapToScene(self.view.viewport().rect().center())
        self._add_node(agent_type, center)

    def _add_node_at_center(self, agent_type: str):
        center = self.view.mapToScene(self.view.viewport().rect().center())
        self._add_node(agent_type, center)

    def _add_node(self, agent_type: str, position: QPointF):
        node_id = generate_id(agent_type)
        config = {"name": agent_type.capitalize()}
        cmd = AddNodeCommand(self.scene, node_id, agent_type, position, config)
        self.undo_stack.push(cmd)
        self.status_bar.showMessage(f"Added {agent_type} node")

    def _delete_selected(self):
        for item in self.scene.selectedItems():
            if isinstance(item, NodeItem):
                cmd = RemoveNodeCommand(self.scene, item.node_id)
                self.undo_stack.push(cmd)

    # -- Execution -----------------------------------------------------------

    def _on_run(self):
        if self.exec_thread and self.exec_thread.isRunning():
            QMessageBox.warning(self, "Busy", "A workflow is already running.")
            return

        query, ok = QInputDialog.getText(self, "Research Query", "Enter research topic:")
        if not ok or not query.strip():
            return

        self._run_with_query(query.strip())

    def _run_with_query(self, query: str):
        if self.exec_thread and self.exec_thread.isRunning():
            QMessageBox.warning(self, "Busy", "A workflow is already running.")
            return

        self._last_query = query
        workflow_dict = self.scene.to_workflow_dict()
        self._last_workflow_dict = workflow_dict

        if not workflow_dict.get("nodes"):
            QMessageBox.warning(self, "Empty Canvas", "Add at least one node before running.")
            return

        try:
            graph = WorkflowSerializer.deserialize(workflow_dict, self.llm_provider)
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to build workflow: {e}")
            return

        engine = WorkflowEngine(graph, SequentialStrategy())
        self.monitor_panel.clear_all()
        self.result_panel.clear_result()

        self.exec_thread = WorkflowExecutionThread(engine, {"query": query})
        self.exec_thread.node_status_changed.connect(self._on_node_status)
        self.exec_thread.execution_completed.connect(self._on_execution_done)
        self.exec_thread.execution_failed.connect(self._on_execution_error)
        self.exec_thread.start()

        self.status_bar.showMessage("Workflow running...")

    def _on_stop(self):
        if self.exec_thread and self.exec_thread.isRunning():
            self.exec_thread.terminate()
            self.exec_thread.wait()
            self.status_bar.showMessage("Workflow stopped.")

    def _on_node_status(self, node_id: str, status: str, data: dict):
        tokens = data.get("tokens", 0)
        elapsed = data.get("elapsed", 0.0)
        self.scene.update_node_status(node_id, status, tokens, elapsed)
        self.monitor_panel.update_node_status(node_id, status, data)

    def _on_execution_done(self, results: dict):
        self.status_bar.showMessage("Workflow completed.")
        results.pop("__meta__", {})

        # Flatten node_id-keyed results into flat key-value pairs for aggregation
        flat: dict = {}
        for node_id, node_result in results.items():
            if isinstance(node_result, dict):
                for k, v in node_result.items():
                    if k not in ("status", "error", "reason", "_sub_results"):
                        flat[k] = v

        from enhancements.aggregator import ResultAggregator
        from enhancements.post_processor import FormatHandler, SanitizeHandler

        # Build multi-level post-processing chain: Format → Sanitize
        formatter = FormatHandler()
        sanitizer = SanitizeHandler(["password", "secret_key", "api_key"])
        formatter.set_next(sanitizer)

        template = self.result_panel.get_template()
        aggregator = ResultAggregator(template=template, post_processor=formatter)
        output = aggregator.aggregate(flat)
        self.result_panel.set_result(output)
        self.result_panel._last_flat = flat
        self.result_panel._last_aggregator = aggregator

        # Save execution record to history
        from utils.id_generator import generate_id
        record = ExecutionRecord(
            record_id=generate_id("exec"),
            timestamp=__import__("time").time(),
            query=self._last_query,
            workflow_dict=self._last_workflow_dict,
            node_count=len(self._last_workflow_dict.get("nodes", [])),
            edge_count=len(self._last_workflow_dict.get("edges", [])),
            success=results.get("__meta__", {}).get("success", True),
            summary=output[:200],
        )
        self.execution_history.add(record)
        self.history_panel.add_record(record)

    def _on_execution_error(self, error: str):
        self.status_bar.showMessage(f"Workflow failed: {error}")
        QMessageBox.critical(self, "Execution Error", error)

    # -- Config changes ------------------------------------------------------

    def _on_config_changed(self, node_id: str, key: str, value):
        item = self.scene.get_node_item(node_id)
        if item and item.config is not None:
            item.config[key] = value
            item.update()

    def _on_scene_node_added(self, node_id: str, agent_type: str, config: dict):
        pass

    def _on_scene_edge_created(self, edge_id: str, source_id: str, target_id: str):
        pass

    def _on_scene_node_removed(self, node_id: str):
        pass

    def _on_scene_node_selected(self, node_id: str, config: dict):
        self.property_panel.set_node(node_id, config or {})

    def _on_scene_edge_selected(self, edge_id: str, condition: str):
        self.property_panel.set_edge(edge_id, condition)

    def _on_edge_config_changed(self, edge_id: str, condition: str):
        edge = self.scene._edge_items.get(edge_id)
        if edge:
            edge.condition = condition
            edge._update_style()

    def _on_history_re_run(self, query: str, workflow_dict: dict):
        """Re-run a historical execution with its original query and workflow."""
        # Clear the canvas and load the historical workflow
        self.scene.clear_all()
        self.undo_stack.clear()

        node_ids: dict[str, str] = {}
        for node_entry in workflow_dict.get("nodes", []):
            nid = node_entry.get("id", generate_id(node_entry.get("type", "unknown")))
            pos_x, pos_y = node_entry.get("position", [0, 0])
            config = node_entry.get("config", {})
            self.scene.add_node_item(nid, node_entry.get("type", ""),
                                     QPointF(pos_x, pos_y), config)
            node_ids[nid] = nid

        for edge_entry in workflow_dict.get("edges", []):
            src = edge_entry.get("source_id", "")
            tgt = edge_entry.get("target_id", "")
            condition = edge_entry.get("condition", "")
            if src and tgt:
                eid = generate_id("edge")
                self.scene.add_edge_item(eid, src, tgt,
                                         edge_entry.get("source_port", 0),
                                         edge_entry.get("target_port", 0),
                                         condition)

        self.status_bar.showMessage(f"Loaded historical workflow — running with: {query[:60]}")
        # Trigger execution with the historical query
        self._run_with_query(query)

    # -- Workflow template ---------------------------------------------------

    def _create_default_workflow(self):
        positions = [
            ("input", QPointF(-300, 0)),
            ("router", QPointF(-100, 0)),
            ("search", QPointF(100, -100)),
            ("writer", QPointF(300, -100)),
            ("coder", QPointF(100, 100)),
            ("review", QPointF(300, 100)),
            ("output", QPointF(500, 0)),
        ]

        node_ids = {}
        for agent_type, pos in positions:
            nid = generate_id(agent_type)
            config = {"name": agent_type.capitalize()}
            self.scene.add_node_item(nid, agent_type, pos, config)
            node_ids[agent_type] = nid

        edges = [
            ("input", "router"),
            ("router", "search"),
            ("router", "coder"),
            ("search", "writer"),
            ("coder", "review"),
            ("writer", "output"),
            ("review", "output"),
        ]

        for src, tgt in edges:
            if src in node_ids and tgt in node_ids:
                eid = generate_id("edge")
                self.scene.add_edge_item(eid, node_ids[src], node_ids[tgt])

        self.view.center_on(0, 0)

    # -- File operations -----------------------------------------------------

    def _new_workflow(self):
        reply = QMessageBox.question(self, "New Workflow",
                                      "Clear the current workflow?",
                                      QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            self.scene.clear_all()
            self.undo_stack.clear()
            self.monitor_panel.clear_all()
            self.result_panel.clear_result()

    def _export_workflow(self):
        import json
        from PySide6.QtWidgets import QFileDialog

        workflow_dict = self.scene.to_workflow_dict()
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Workflow", "workflow.json",
            "JSON (*.json);;All (*.*)",
        )
        if path:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(workflow_dict, f, ensure_ascii=False, indent=2)
            self.status_bar.showMessage(f"Workflow exported to {path}")
