from PySide6.QtWidgets import (
    QGraphicsItem, QGraphicsObject, QGraphicsTextItem, QStyleOptionGraphicsItem, QWidget,
)
from PySide6.QtCore import Qt, QRectF, QPointF, Signal
from PySide6.QtGui import (
    QPainter, QColor, QPen, QBrush, QFont, QPainterPath, QLinearGradient,
)

NODE_WIDTH = 140
NODE_HEIGHT = 70
PORT_RADIUS = 6.0

STATUS_COLORS = {
    "idle": QColor("#555555"),
    "waiting": QColor("#F0E68C"),
    "running": QColor("#2ECC71"),
    "completed": QColor("#3498DB"),
    "failed": QColor("#E74C3C"),
    "skipped": QColor("#95A5A6"),
}


class PortItem(QGraphicsItem):
    def __init__(self, is_input: bool, port_index: int, parent=None):
        super().__init__(parent)
        self.is_input = is_input
        self.port_index = port_index
        self.radius = PORT_RADIUS
        self.setAcceptHoverEvents(True)
        self.setFlag(QGraphicsItem.ItemSendsScenePositionChanges, True)

    def boundingRect(self) -> QRectF:
        r = self.radius + 4
        return QRectF(-r, -r, r * 2, r * 2)

    def paint(self, painter: QPainter, option: QStyleOptionGraphicsItem, widget=None):
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor("#FFFFFF"), 1.5))
        painter.setBrush(QBrush(QColor("#4A90D9") if self.is_input else QColor("#E67E22")))
        painter.drawEllipse(QPointF(0, 0), self.radius, self.radius)

    def scene_position(self) -> QPointF:
        return self.scenePos()


class NodeItem(QGraphicsObject):
    position_changed = Signal(str, QPointF)
    node_selected = Signal(str)

    def __init__(self, node_id: str, agent_type: str, config: dict = None, parent=None):
        super().__init__(parent)
        self.node_id = node_id
        self.agent_type = agent_type
        self.config = config or {}
        self._status = "idle"
        self.token_count = 0
        self.elapsed_time = 0.0

        self.setFlag(QGraphicsItem.ItemIsMovable, True)
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.setFlag(QGraphicsItem.ItemSendsGeometryChanges, True)
        self.setAcceptHoverEvents(True)
        self.setZValue(1)

        self.input_ports: list[PortItem] = []
        self.output_ports: list[PortItem] = []

        self._setup_ports()

    def _setup_ports(self):
        in_port = PortItem(True, 0, self)
        in_port.setPos(NODE_WIDTH * 0.3, 0)
        self.input_ports.append(in_port)

        out_port = PortItem(False, 0, self)
        out_port.setPos(NODE_WIDTH * 0.7, NODE_HEIGHT)
        self.output_ports.append(out_port)

    @property
    def status(self):
        return self._status

    @status.setter
    def status(self, value: str):
        self._status = value
        self.update()

    def boundingRect(self) -> QRectF:
        return QRectF(0, -PORT_RADIUS - 2, NODE_WIDTH, NODE_HEIGHT + PORT_RADIUS * 2 + 4)

    def paint(self, painter: QPainter, option: QStyleOptionGraphicsItem, widget=None):
        painter.setRenderHint(QPainter.Antialiasing)

        body = QRectF(0, 0, NODE_WIDTH, NODE_HEIGHT)
        border_color = STATUS_COLORS.get(self._status, QColor("#555555"))

        # Shadow
        shadow_path = QPainterPath()
        shadow_rect = body.translated(3, 3)
        shadow_path.addRoundedRect(shadow_rect, 10, 10)
        painter.fillPath(shadow_path, QColor(0, 0, 0, 60))

        # Gradient body
        path = QPainterPath()
        path.addRoundedRect(body, 10, 10)
        gradient = QLinearGradient(0, 0, 0, NODE_HEIGHT)
        gradient.setColorAt(0, QColor("#3C3C3C"))
        gradient.setColorAt(1, QColor("#2C2C2C"))
        painter.fillPath(path, gradient)

        # Border
        if self.isSelected():
            painter.setPen(QPen(border_color.lighter(150), 3))
        else:
            painter.setPen(QPen(border_color, 2.5))
        painter.drawPath(path)

        # Header bar
        header = QRectF(0, 0, NODE_WIDTH, 24)
        header_path = QPainterPath()
        header_path.addRoundedRect(header, 10, 10)
        painter.setClipPath(path)
        painter.fillPath(header_path, QColor(border_color.darker(120)))

        # Status dot
        dot_r = 4
        dot_x = NODE_WIDTH - 16
        dot_y = 12
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(border_color))
        painter.drawEllipse(QPointF(dot_x, dot_y), dot_r, dot_r)

        # Agent type label
        painter.setPen(QPen(QColor("#FFFFFF"), 1))
        font = QFont("Segoe UI", 9, QFont.Bold)
        painter.setFont(font)
        painter.drawText(QRectF(8, 2, NODE_WIDTH - 28, 20), Qt.AlignLeft | Qt.AlignVCenter,
                         self.agent_type.replace("_", " ").title())

        # Name
        font2 = QFont("Segoe UI", 8)
        painter.setFont(font2)
        name = self.config.get("name", self.agent_type)
        painter.setPen(QPen(QColor("#CCCCCC"), 1))
        painter.drawText(QRectF(8, 24, NODE_WIDTH - 16, 20), Qt.AlignLeft | Qt.AlignVCenter, name)

        # Stats line
        stats = ""
        if self.elapsed_time > 0:
            stats += f"{self.elapsed_time:.1f}s"
        if self.token_count > 0:
            stats += f"  |  {self.token_count}tok"
        if stats:
            painter.setPen(QPen(QColor("#AAAAAA"), 1))
            font3 = QFont("Consolas", 7)
            painter.setFont(font3)
            painter.drawText(QRectF(8, 44, NODE_WIDTH - 16, 20), Qt.AlignLeft | Qt.AlignVCenter, stats.strip())

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemPositionHasChanged:
            self.position_changed.emit(self.node_id, value)
        elif change == QGraphicsItem.ItemSelectedHasChanged and value:
            self.node_selected.emit(self.node_id)
        return super().itemChange(change, value)

    def get_input_port_pos(self, port_index: int = 0) -> QPointF:
        if port_index < len(self.input_ports):
            return self.input_ports[port_index].scene_position()
        return self.scenePos()

    def get_output_port_pos(self, port_index: int = 0) -> QPointF:
        if port_index < len(self.output_ports):
            return self.output_ports[port_index].scene_position()
        return self.scenePos()

    def update_status(self, status: str, token_count: int = 0, elapsed: float = 0.0):
        self.status = status
        self.token_count = token_count
        self.elapsed_time = elapsed
        self.update()
