from PySide6.QtWidgets import QGraphicsScene, QGraphicsView, QGraphicsLineItem
from PySide6.QtCore import Qt, QPointF, Signal, QRectF, QLineF
from PySide6.QtGui import QPainter, QColor, QPen, QBrush, QFont

from .node_item import NodeItem, PortItem
from .edge_item import EdgeItem
from utils.id_generator import generate_id

GRID_COLOR = QColor("#2A2A2A")
BG_COLOR = QColor("#1E1E1E")


class WorkflowScene(QGraphicsScene):
    node_added = Signal(str, str, dict)
    edge_created = Signal(str, str, str)
    edge_removed = Signal(str)
    edge_selected = Signal(str, str)
    node_removed = Signal(str)
    node_selected = Signal(str, dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSceneRect(-5000, -5000, 10000, 10000)
        self._node_items: dict[str, NodeItem] = {}
        self._edge_items: dict[str, EdgeItem] = {}
        self._temp_line: QGraphicsLineItem | None = None
        self._drawing_edge = False
        self._start_port: PortItem | None = None

    def drawBackground(self, painter: QPainter, rect: QRectF):
        painter.fillRect(rect, BG_COLOR)
        grid_size = 30
        painter.setPen(QPen(GRID_COLOR, 0.5))
        left = int(rect.left()) - (int(rect.left()) % grid_size)
        top = int(rect.top()) - (int(rect.top()) % grid_size)
        lines = []
        for x in range(int(left), int(rect.right()), grid_size):
            lines.append((x, rect.top(), x, rect.bottom()))
        for y in range(int(top), int(rect.bottom()), grid_size):
            lines.append((rect.left(), y, rect.right(), y))
        for lx1, ly1, lx2, ly2 in lines:
            painter.drawLine(int(lx1), int(ly1), int(lx2), int(ly2))

    def add_node_item(self, node_id: str, agent_type: str, position: QPointF, config: dict = None) -> NodeItem:
        item = NodeItem(node_id, agent_type, config)
        item.setPos(position)
        item.position_changed.connect(self._on_node_moved)
        item.node_selected.connect(lambda nid: self.node_selected.emit(nid, item.config))
        self.addItem(item)
        self._node_items[node_id] = item
        self.node_added.emit(node_id, agent_type, config or {})
        return item

    def remove_node_item(self, node_id: str):
        item = self._node_items.pop(node_id, None)
        if item is None:
            return

        edges_to_remove = [eid for eid, edge in self._edge_items.items()
                           if edge.source_port and edge.source_port.parentItem() == item
                           or edge.target_port and edge.target_port.parentItem() == item]
        for eid in edges_to_remove:
            self.remove_edge_item(eid)

        self.removeItem(item)
        self.node_removed.emit(node_id)

    def add_edge_item(self, edge_id: str, source_node_id: str, target_node_id: str,
                      source_port_idx: int = 0, target_port_idx: int = 0,
                      condition: str = "") -> EdgeItem:
        src_item = self._node_items.get(source_node_id)
        tgt_item = self._node_items.get(target_node_id)
        if not src_item or not tgt_item:
            return None

        src_pos = src_item.get_output_port_pos(source_port_idx)
        tgt_pos = tgt_item.get_input_port_pos(target_port_idx)
        src_port = src_item.output_ports[source_port_idx] if source_port_idx < len(src_item.output_ports) else None
        tgt_port = tgt_item.input_ports[target_port_idx] if target_port_idx < len(tgt_item.input_ports) else None

        edge = EdgeItem(src_pos, tgt_pos, src_port, tgt_port)
        edge.edge_id = edge_id
        if condition:
            edge.condition = condition
            edge._update_style()
        self.addItem(edge)
        self._edge_items[edge_id] = edge
        self.edge_created.emit(edge_id, source_node_id, target_node_id)
        return edge

    def remove_edge_item(self, edge_id: str):
        edge = self._edge_items.pop(edge_id, None)
        if edge:
            self.removeItem(edge)
            self.edge_removed.emit(edge_id)

    def get_node_item(self, node_id: str) -> NodeItem | None:
        return self._node_items.get(node_id)

    def update_edge_positions(self, node_id: str):
        for eid, edge in self._edge_items.items():
            if not edge.source_port or not edge.target_port:
                continue
            src_node = edge.source_port.parentItem()
            tgt_node = edge.target_port.parentItem()
            if isinstance(src_node, NodeItem) and src_node.node_id == node_id:
                edge.update_positions(
                    edge.source_port.scene_position(),
                    edge.target_port.scene_position(),
                )
            if isinstance(tgt_node, NodeItem) and tgt_node.node_id == node_id:
                edge.update_positions(
                    edge.source_port.scene_position(),
                    edge.target_port.scene_position(),
                )

    def _on_node_moved(self, node_id: str, pos: QPointF):
        self.update_edge_positions(node_id)

    def update_node_status(self, node_id: str, status: str, tokens: int = 0, elapsed: float = 0.0):
        item = self._node_items.get(node_id)
        if item:
            item.update_status(status, tokens, elapsed)

    # -- Interactive edge drawing ------------------------------------------

    def _port_at(self, pos: QPointF) -> PortItem | None:
        for item in self.items(pos, Qt.IntersectsItemShape, Qt.DescendingOrder):
            if isinstance(item, PortItem):
                return item
        return None

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            port = self._port_at(event.scenePos())
            if port is not None and not port.is_input:
                self._drawing_edge = True
                self._start_port = port
                start_pos = port.scene_position()
                self._temp_line = QGraphicsLineItem(QLineF(start_pos, event.scenePos()))
                self._temp_line.setPen(QPen(QColor("#E67E22"), 2, Qt.DashLine))
                self._temp_line.setZValue(10)
                self.addItem(self._temp_line)
                event.accept()
                return

            # Check if an edge was clicked → select it and emit edge_selected
            clicked_edge = None
            for item in self.items(event.scenePos(), Qt.IntersectsItemShape, Qt.DescendingOrder):
                if isinstance(item, EdgeItem):
                    clicked_edge = item
                    break
                if isinstance(item, (NodeItem, PortItem)):
                    break

            if clicked_edge is not None:
                self.clearSelection()
                clicked_edge.setSelected(True)
                src = clicked_edge.source_port.parentItem() if clicked_edge.source_port else None
                tgt = clicked_edge.target_port.parentItem() if clicked_edge.target_port else None
                src_id = src.node_id if isinstance(src, NodeItem) else ""
                tgt_id = tgt.node_id if isinstance(tgt, NodeItem) else ""
                self.edge_selected.emit(clicked_edge.edge_id, clicked_edge.condition)
                event.accept()
                return

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drawing_edge and self._temp_line is not None:
            start = self._start_port.scene_position()
            self._temp_line.setLine(QLineF(start, event.scenePos()))
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._drawing_edge and event.button() == Qt.LeftButton:
            self._drawing_edge = False
            if self._temp_line is not None:
                self.removeItem(self._temp_line)
                self._temp_line = None

            end_port = self._port_at(event.scenePos())
            if end_port is not None and end_port.is_input and self._start_port is not None:
                src_node = self._start_port.parentItem()
                tgt_node = end_port.parentItem()
                if (isinstance(src_node, NodeItem) and isinstance(tgt_node, NodeItem)
                        and src_node.node_id != tgt_node.node_id):
                    eid = generate_id("edge")
                    self.add_edge_item(
                        eid, src_node.node_id, tgt_node.node_id,
                        self._start_port.port_index, end_port.port_index,
                    )

            self._start_port = None
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def clear_all(self):
        for eid in list(self._edge_items.keys()):
            self.remove_edge_item(eid)
        for nid in list(self._node_items.keys()):
            self.remove_node_item(nid)
        self._node_items.clear()
        self._edge_items.clear()

    def to_workflow_dict(self) -> dict:
        nodes = []
        for nid, item in self._node_items.items():
            nodes.append({
                "id": nid,
                "type": item.agent_type,
                "position": [item.pos().x(), item.pos().y()],
                "config": item.config,
            })

        edges = []
        for eid, edge in self._edge_items.items():
            if edge.source_port and edge.target_port:
                src_node = edge.source_port.parentItem()
                tgt_node = edge.target_port.parentItem()
                if isinstance(src_node, NodeItem) and isinstance(tgt_node, NodeItem):
                    edge_dict = {
                        "id": eid,
                        "source_id": src_node.node_id,
                        "target_id": tgt_node.node_id,
                        "source_port": edge.source_port.port_index,
                        "target_port": edge.target_port.port_index,
                    }
                    if edge.condition:
                        edge_dict["condition"] = edge.condition
                    edges.append(edge_dict)

        return {"nodes": nodes, "edges": edges}


class WorkflowView(QGraphicsView):
    def __init__(self, scene: WorkflowScene, parent=None):
        super().__init__(scene, parent)
        self.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self.setViewportUpdateMode(QGraphicsView.FullViewportUpdate)
        self.setDragMode(QGraphicsView.RubberBandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setMinimumSize(600, 400)
        self._zoom = 1.0

    def wheelEvent(self, event):
        factor = 1.15
        if event.angleDelta().y() > 0:
            self._zoom *= factor
            self.scale(factor, factor)
        else:
            self._zoom /= factor
            self.scale(1 / factor, 1 / factor)

    def center_on(self, x: float, y: float):
        self.centerOn(QPointF(x, y))
