from PySide6.QtWidgets import (
    QDockWidget, QWidget, QVBoxLayout, QTableWidget, QTableWidgetItem,
    QHeaderView, QLabel,
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor


class MonitorPanel(QDockWidget):
    def __init__(self, parent=None):
        super().__init__("Execution Monitor", parent)
        self.setAllowedAreas(Qt.BottomDockWidgetArea | Qt.TopDockWidgetArea)
        self.setMinimumHeight(180)

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(8, 8, 8, 8)

        title = QLabel("Agent Execution Status")
        title.setStyleSheet("font-weight: bold; font-size: 13px; color: #ECF0F1; padding: 4px;")
        layout.addWidget(title)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Node", "Status", "Tokens", "Time", "Message"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Fixed)
        self.table.setColumnWidth(0, 120)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Fixed)
        self.table.setColumnWidth(4, 200)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setStyleSheet("""
            QTableWidget {
                background-color: #1E1E1E;
                color: #ECF0F1;
                gridline-color: #3A3A3A;
                border: 1px solid #444;
                border-radius: 4px;
            }
            QHeaderView::section {
                background-color: #2C2C2C;
                color: #ECF0F1;
                padding: 4px;
                border: 1px solid #444;
                font-weight: bold;
            }
        """)

        layout.addWidget(self.table)
        self.setWidget(container)

    def update_node_status(self, node_id: str, status: str, data: dict = None):
        data = data or {}
        found = False
        for row in range(self.table.rowCount()):
            if self.table.item(row, 0).text() == node_id:
                found = True
                break

        if not found:
            row = self.table.rowCount()
            self.table.insertRow(row)
            self.table.setItem(row, 0, QTableWidgetItem(node_id))

        self.table.setItem(row, 1, QTableWidgetItem(status))
        self.table.setItem(row, 2, QTableWidgetItem(str(data.get("tokens", "-"))))
        self.table.setItem(row, 3, QTableWidgetItem(f"{data.get('elapsed', 0):.2f}s"))
        self.table.setItem(row, 4, QTableWidgetItem(data.get("message", "")))

        color_map = {
            "waiting": QColor("#F0E68C"),
            "running": QColor("#2ECC71"),
            "completed": QColor("#3498DB"),
            "failed": QColor("#E74C3C"),
        }
        if status in color_map:
            self.table.item(row, 1).setBackground(color_map[status])
            self.table.item(row, 1).setForeground(QColor("#1E1E1E"))

        self.table.scrollToBottom()

    def clear_all(self):
        self.table.setRowCount(0)
