from PySide6.QtWidgets import (
    QDockWidget, QWidget, QVBoxLayout, QLabel, QListWidget, QListWidgetItem,
)
from PySide6.QtCore import Qt, QMimeData, Signal
from PySide6.QtGui import QDrag, QIcon, QPixmap, QColor, QPainter


AGENT_TYPES = [
    {"type": "input", "label": "Input Node", "desc": "User input entry point"},
    {"type": "output", "label": "Output Node", "desc": "Result aggregation & export"},
    {"type": "router", "label": "Router Agent", "desc": "Intent analysis & routing"},
    {"type": "search", "label": "Search Agent", "desc": "Web search & knowledge retrieval"},
    {"type": "research", "label": "Research Agent", "desc": "Literature analysis & synthesis"},
    {"type": "writer", "label": "Writer Agent", "desc": "Report & article generation"},
    {"type": "coder", "label": "Coder Agent", "desc": "Python code generation"},
    {"type": "review", "label": "Review Agent", "desc": "Code & text quality review"},
]


class AgentPalette(QDockWidget):
    agent_drag_started = Signal(str)

    def __init__(self, parent=None):
        super().__init__("Agent Palette", parent)
        self.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)
        self.setMinimumWidth(200)

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(8, 8, 8, 8)

        title = QLabel("Available Agents")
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
                padding: 10px 8px;
                border-bottom: 1px solid #3A3A3A;
            }
            QListWidget::item:hover {
                background-color: #3A3A3A;
            }
            QListWidget::item:selected {
                background-color: #2980B9;
            }
        """)

        for agent in AGENT_TYPES:
            item = QListWidgetItem(f"{agent['label']}\n{agent['desc']}")
            item.setData(Qt.UserRole, agent["type"])
            item.setToolTip(f"Drag to canvas: {agent['desc']}")
            self.list_widget.addItem(item)

        layout.addWidget(self.list_widget)
        self.setWidget(container)

    def mousePressEvent(self, event):
        item = self.list_widget.currentItem()
        if item:
            agent_type = item.data(Qt.UserRole)
            self.agent_drag_started.emit(agent_type)
        super().mousePressEvent(event)
