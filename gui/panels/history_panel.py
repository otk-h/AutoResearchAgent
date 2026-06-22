from datetime import datetime

from PySide6.QtWidgets import (
    QDockWidget, QWidget, QVBoxLayout, QListWidget, QListWidgetItem,
    QPushButton, QHBoxLayout, QLabel,
)
from PySide6.QtCore import Qt, Signal

from core.workflow.execution_history import ExecutionRecord


class HistoryPanel(QDockWidget):
    """Displays past execution records and allows re-running any historical version."""

    re_run_requested = Signal(str, dict)  # (query, workflow_dict)

    def __init__(self, parent=None):
        super().__init__("Execution History", parent)
        self.setAllowedAreas(Qt.BottomDockWidgetArea | Qt.TopDockWidgetArea | Qt.RightDockWidgetArea)
        self.setMinimumHeight(160)

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(8, 8, 8, 8)

        title = QLabel("Past Executions")
        title.setStyleSheet("font-weight: bold; font-size: 13px; color: #ECF0F1; padding: 4px;")
        layout.addWidget(title)

        self.list_widget = QListWidget()
        self.list_widget.setStyleSheet("""
            QListWidget {
                background-color: #2C2C2C;
                border: 1px solid #444;
                border-radius: 6px;
                color: #ECF0F1;
            }
            QListWidget::item {
                padding: 8px;
                border-bottom: 1px solid #3A3A3A;
            }
            QListWidget::item:hover { background-color: #3A3A3A; }
            QListWidget::item:selected { background-color: #2980B9; }
        """)
        layout.addWidget(self.list_widget)

        btn_layout = QHBoxLayout()
        re_run_btn = QPushButton("Re-run Selected")
        re_run_btn.setStyleSheet("""
            QPushButton {
                background-color: #2980B9;
                color: white;
                border: none;
                padding: 6px 16px;
                border-radius: 4px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #3498DB; }
        """)
        re_run_btn.clicked.connect(self._on_re_run)
        btn_layout.addWidget(re_run_btn)

        clear_btn = QPushButton("Clear History")
        clear_btn.setStyleSheet("""
            QPushButton {
                background-color: #444;
                color: #ECF0F1;
                border: none;
                padding: 6px 16px;
                border-radius: 4px;
            }
            QPushButton:hover { background-color: #555; }
        """)
        clear_btn.clicked.connect(self.clear_all)
        btn_layout.addWidget(clear_btn)
        layout.addLayout(btn_layout)

        self.setWidget(container)
        self._records: list[ExecutionRecord] = []

    def load_records(self, records: list[ExecutionRecord]) -> None:
        self._records = records
        self.list_widget.clear()
        for r in reversed(records):
            ts = datetime.fromtimestamp(r.timestamp).strftime("%m-%d %H:%M")
            status = "OK" if r.success else "FAIL"
            text = f"[{ts}] {status} | {r.node_count} nodes | {r.query[:80]}"
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, r.record_id)
            self.list_widget.addItem(item)

    def add_record(self, record: ExecutionRecord) -> None:
        self._records.append(record)
        ts = datetime.fromtimestamp(record.timestamp).strftime("%m-%d %H:%M")
        status = "OK" if record.success else "FAIL"
        text = f"[{ts}] {status} | {record.node_count} nodes | {record.query[:80]}"
        item = QListWidgetItem(text)
        item.setData(Qt.UserRole, record.record_id)
        self.list_widget.insertItem(0, item)

    def clear_all(self) -> None:
        self.list_widget.clear()
        self._records.clear()

    def _on_re_run(self) -> None:
        item = self.list_widget.currentItem()
        if not item:
            return
        record_id = item.data(Qt.UserRole)
        for r in self._records:
            if r.record_id == record_id:
                self.re_run_requested.emit(r.query, r.workflow_dict)
                return
