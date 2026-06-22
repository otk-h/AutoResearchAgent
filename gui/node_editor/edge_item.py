from PySide6.QtWidgets import QGraphicsPathItem
from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import QPainterPath, QColor, QPen

EDGE_COLOR = QColor("#7B8D8E")
EDGE_COLOR_ACTIVE = QColor("#2ECC71")
EDGE_WIDTH = 2.5


class EdgeItem(QGraphicsPathItem):
    def __init__(self, source_port_pos: QPointF, target_port_pos: QPointF,
                 source_port=None, target_port=None, parent=None):
        super().__init__(parent)
        self.source_port = source_port
        self.target_port = target_port
        self.source_pos = source_port_pos
        self.target_pos = target_port_pos
        self.edge_id = ""
        self.condition: str = ""

        self.setZValue(-1)
        self.setAcceptHoverEvents(True)
        self.setFlag(QGraphicsPathItem.ItemIsSelectable, True)

        self._update_style()

    def _update_style(self):
        if self.condition and self.condition.strip():
            pen = QPen(QColor("#E67E22"), EDGE_WIDTH, Qt.DashLine)
        else:
            pen = QPen(EDGE_COLOR, EDGE_WIDTH, Qt.SolidLine)
        self.setPen(pen)

    def _update_path(self):
        path = QPainterPath()
        path.moveTo(self.source_pos)
        dx = abs(self.target_pos.x() - self.source_pos.x()) * 0.5
        ctrl1 = QPointF(self.source_pos.x() + dx, self.source_pos.y())
        ctrl2 = QPointF(self.target_pos.x() - dx, self.target_pos.y())
        path.cubicTo(ctrl1, ctrl2, self.target_pos)
        self.setPath(path)

    def update_positions(self, source_pos: QPointF, target_pos: QPointF):
        self.source_pos = source_pos
        self.target_pos = target_pos
        self._update_path()

    def set_active(self, active: bool):
        if active:
            pen = QPen(EDGE_COLOR_ACTIVE, EDGE_WIDTH + 1)
            self.setPen(pen)
        else:
            self._update_style()

    def hoverEnterEvent(self, event):
        pen = QPen(EDGE_COLOR_ACTIVE, EDGE_WIDTH + 1)
        self.setPen(pen)
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event):
        self._update_style()
        super().hoverLeaveEvent(event)
