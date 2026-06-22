from PySide6.QtWidgets import (
    QDockWidget, QWidget, QVBoxLayout, QLabel, QLineEdit,
    QPlainTextEdit, QDoubleSpinBox, QSpinBox, QFormLayout,
)
from PySide6.QtCore import Qt, Signal


class PropertyPanel(QDockWidget):
    config_changed = Signal(str, str, object)
    edge_config_changed = Signal(str, str)

    def __init__(self, parent=None):
        super().__init__("Properties", parent)
        self.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)
        self.setMinimumWidth(250)
        self._current_node_id = ""
        self._current_edge_id = ""

        container = QWidget()
        self._main_layout = QVBoxLayout(container)
        self._main_layout.setContentsMargins(8, 8, 8, 8)

        self.title_label = QLabel("No node selected")
        self.title_label.setStyleSheet("font-weight: bold; font-size: 13px; color: #ECF0F1; padding: 4px;")
        self._main_layout.addWidget(self.title_label)

        # -- Node properties form --
        self._node_form = QFormLayout()
        self._node_form.setSpacing(6)

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Agent name")
        self.name_edit.textChanged.connect(self._on_name_changed)
        self._node_form.addRow("Name:", self.name_edit)

        self.desc_edit = QLineEdit()
        self.desc_edit.setPlaceholderText("Description")
        self.desc_edit.textChanged.connect(self._on_desc_changed)
        self._node_form.addRow("Description:", self.desc_edit)

        self.prompt_edit = QPlainTextEdit()
        self.prompt_edit.setPlaceholderText("System prompt...")
        self.prompt_edit.setMaximumHeight(120)
        self.prompt_edit.textChanged.connect(self._on_prompt_changed)
        self._node_form.addRow("System Prompt:", self.prompt_edit)

        self.temp_spin = QDoubleSpinBox()
        self.temp_spin.setRange(0.0, 2.0)
        self.temp_spin.setSingleStep(0.1)
        self.temp_spin.setValue(0.7)
        self.temp_spin.valueChanged.connect(self._on_temp_changed)
        self._node_form.addRow("Temperature:", self.temp_spin)

        self.max_tokens_spin = QSpinBox()
        self.max_tokens_spin.setRange(64, 8192)
        self.max_tokens_spin.setValue(2048)
        self.max_tokens_spin.valueChanged.connect(self._on_max_tokens_changed)
        self._node_form.addRow("Max Tokens:", self.max_tokens_spin)

        self._main_layout.addLayout(self._node_form)

        # -- Edge properties form (shown when edge is selected) --
        self._edge_form = QFormLayout()
        self._edge_form.setSpacing(6)

        self.condition_edit = QLineEdit()
        self.condition_edit.setPlaceholderText("e.g. intent == 'code'")
        self.condition_edit.textChanged.connect(self._on_condition_changed)
        self._edge_form.addRow("Condition:", self.condition_edit)

        condition_hint = QLabel("Python expression. Uses upstream output keys as variables. Empty = always execute.")
        condition_hint.setStyleSheet("color: #7B8D8E; font-size: 10px; padding: 2px;")
        condition_hint.setWordWrap(True)
        self._edge_form.addRow(condition_hint)

        self._main_layout.addLayout(self._edge_form)
        self._set_edge_visible(False)

        self._main_layout.addStretch()

        self._set_style(self.name_edit)
        self._set_style(self.desc_edit)
        self._set_style(self.condition_edit)

        self.setWidget(container)

    def set_node(self, node_id: str, config: dict):
        self._current_node_id = node_id
        self._current_edge_id = ""
        self.title_label.setText(f"Node: {node_id}")
        self._set_edge_visible(False)

        self.name_edit.blockSignals(True)
        self.desc_edit.blockSignals(True)
        self.prompt_edit.blockSignals(True)
        self.temp_spin.blockSignals(True)
        self.max_tokens_spin.blockSignals(True)

        self.name_edit.setText(config.get("name", ""))
        self.desc_edit.setText(config.get("description", ""))
        self.prompt_edit.setPlainText(config.get("system_prompt", ""))
        self.temp_spin.setValue(config.get("temperature", 0.7))
        self.max_tokens_spin.setValue(config.get("max_tokens", 2048))

        self.name_edit.blockSignals(False)
        self.desc_edit.blockSignals(False)
        self.prompt_edit.blockSignals(False)
        self.temp_spin.blockSignals(False)
        self.max_tokens_spin.blockSignals(False)

    def clear_node(self):
        self._current_node_id = ""
        self.title_label.setText("No node selected")

    def set_edge(self, edge_id: str, condition: str):
        self._current_edge_id = edge_id
        self._current_node_id = ""
        self.title_label.setText(f"Edge: {edge_id}")
        self._set_edge_visible(True)
        self.condition_edit.blockSignals(True)
        self.condition_edit.setText(condition)
        self.condition_edit.blockSignals(False)

    def clear_edge(self):
        self._current_edge_id = ""
        self._set_edge_visible(False)

    def _set_edge_visible(self, visible: bool):
        self.condition_edit.setVisible(visible)
        # Toggle visibility of the edge form labels/fields
        for i in range(self._edge_form.rowCount()):
            item = self._edge_form.itemAt(i, QFormLayout.LabelRole)
            if item and item.widget():
                item.widget().setVisible(visible)
            item = self._edge_form.itemAt(i, QFormLayout.FieldRole)
            if item and item.widget():
                item.widget().setVisible(visible)

    def _on_condition_changed(self, text: str):
        if self._current_edge_id:
            self.edge_config_changed.emit(self._current_edge_id, text)

    def _on_name_changed(self, text: str):
        if self._current_node_id:
            self.config_changed.emit(self._current_node_id, "name", text)

    def _on_desc_changed(self, text: str):
        if self._current_node_id:
            self.config_changed.emit(self._current_node_id, "description", text)

    def _on_prompt_changed(self):
        if self._current_node_id:
            self.config_changed.emit(self._current_node_id, "system_prompt",
                                      self.prompt_edit.toPlainText())

    def _on_temp_changed(self, val: float):
        if self._current_node_id:
            self.config_changed.emit(self._current_node_id, "temperature", val)

    def _on_max_tokens_changed(self, val: int):
        if self._current_node_id:
            self.config_changed.emit(self._current_node_id, "max_tokens", val)

    @staticmethod
    def _set_style(widget):
        widget.setStyleSheet("""
            background-color: #2C2C2C;
            border: 1px solid #444;
            border-radius: 4px;
            color: #ECF0F1;
            padding: 4px;
        """)
