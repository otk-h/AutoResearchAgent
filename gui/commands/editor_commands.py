from PySide6.QtGui import QUndoCommand
from PySide6.QtCore import QPointF


class AddNodeCommand(QUndoCommand):
    def __init__(self, scene, node_id: str, agent_type: str,
                 position: QPointF, config: dict = None):
        super().__init__(f"Add {agent_type}")
        self.scene = scene
        self.node_id = node_id
        self.agent_type = agent_type
        self.position = position
        self.config = config or {}

    def redo(self):
        self.scene.add_node_item(self.node_id, self.agent_type, self.position, self.config)

    def undo(self):
        self.scene.remove_node_item(self.node_id)


class RemoveNodeCommand(QUndoCommand):
    def __init__(self, scene, node_id: str):
        item = scene.get_node_item(node_id)
        agent_type = item.agent_type if item else "Unknown"
        super().__init__(f"Remove {agent_type}")
        self.scene = scene
        self.node_id = node_id
        self.agent_type = agent_type
        self.position = item.pos() if item else QPointF(0, 0)
        self.config = dict(item.config) if item else {}
        self._connected_edges: list[dict] = []

    def redo(self):
        self._save_connected_edges()
        self.scene.remove_node_item(self.node_id)

    def undo(self):
        self.scene.add_node_item(self.node_id, self.agent_type, self.position, self.config)
        for edge_info in self._connected_edges:
            self.scene.add_edge_item(
                edge_info["id"], edge_info["source_id"], edge_info["target_id"],
                edge_info.get("source_port", 0), edge_info.get("target_port", 0),
            )

    def _save_connected_edges(self):
        self._connected_edges.clear()
        for eid, edge in self.scene._edge_items.items():
            if not edge.source_port or not edge.target_port:
                continue
            src_node = edge.source_port.parentItem()
            tgt_node = edge.target_port.parentItem()
            if hasattr(src_node, 'node_id') and hasattr(tgt_node, 'node_id'):
                if src_node.node_id == self.node_id or tgt_node.node_id == self.node_id:
                    self._connected_edges.append({
                        "id": eid,
                        "source_id": src_node.node_id,
                        "target_id": tgt_node.node_id,
                        "source_port": edge.source_port.port_index,
                        "target_port": edge.target_port.port_index,
                    })


class ConnectEdgeCommand(QUndoCommand):
    def __init__(self, scene, edge_id: str, source_id: str, target_id: str,
                 source_port: int = 0, target_port: int = 0):
        super().__init__(f"Connect {source_id} -> {target_id}")
        self.scene = scene
        self.edge_id = edge_id
        self.source_id = source_id
        self.target_id = target_id
        self.source_port = source_port
        self.target_port = target_port

    def redo(self):
        self.scene.add_edge_item(self.edge_id, self.source_id, self.target_id,
                                  self.source_port, self.target_port)

    def undo(self):
        self.scene.remove_edge_item(self.edge_id)


class DisconnectEdgeCommand(QUndoCommand):
    def __init__(self, scene, edge_id: str):
        super().__init__("Disconnect edge")
        self.scene = scene
        self.edge_id = edge_id
        self.source_id = ""
        self.target_id = ""
        self.source_port = 0
        self.target_port = 0

    def redo(self):
        edge = self.scene._edge_items.get(self.edge_id)
        if edge and edge.source_port and edge.target_port:
            src_node = edge.source_port.parentItem()
            tgt_node = edge.target_port.parentItem()
            if hasattr(src_node, 'node_id') and hasattr(tgt_node, 'node_id'):
                self.source_id = src_node.node_id
                self.target_id = tgt_node.node_id
                self.source_port = edge.source_port.port_index
                self.target_port = edge.target_port.port_index
        self.scene.remove_edge_item(self.edge_id)

    def undo(self):
        self.scene.add_edge_item(self.edge_id, self.source_id, self.target_id,
                                  self.source_port, self.target_port)


class MoveNodeCommand(QUndoCommand):
    def __init__(self, node_id: str, old_pos: QPointF, new_pos: QPointF,
                 apply_func, undo_func):
        super().__init__(f"Move {node_id}")
        self.node_id = node_id
        self.old_pos = old_pos
        self.new_pos = new_pos
        self._apply = apply_func
        self._undo = undo_func

    def redo(self):
        self._apply(self.node_id, self.new_pos)

    def undo(self):
        self._undo(self.node_id, self.old_pos)
