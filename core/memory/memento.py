from copy import deepcopy
from enum import Enum
from typing import Optional


class AgentMemento:
    """Immutable snapshot of an agent's state (Memento pattern)."""

    def __init__(self, state, config, chat_history, token_usage):
        self.state = deepcopy(state)
        self.config = deepcopy(config)
        self.chat_history = deepcopy(chat_history)
        self.token_usage = deepcopy(token_usage)


class MementoCaretaker:
    """Manages a history of mementos per agent for save/restore operations."""

    def __init__(self, max_history: int = 50):
        self._snapshots: dict[str, list[AgentMemento]] = {}
        self.max_history = max_history

    def save(self, agent_id: str, memento: AgentMemento):
        if agent_id not in self._snapshots:
            self._snapshots[agent_id] = []
        self._snapshots[agent_id].append(memento)
        if len(self._snapshots[agent_id]) > self.max_history:
            self._snapshots[agent_id].pop(0)

    def restore(self, agent_id: str, index: int = -1) -> Optional[AgentMemento]:
        snapshots = self._snapshots.get(agent_id, [])
        if not snapshots:
            return None
        return snapshots[index]

    def get_history(self, agent_id: str) -> list[AgentMemento]:
        return self._snapshots.get(agent_id, [])

    def clear(self, agent_id: str = ""):
        if agent_id:
            self._snapshots.pop(agent_id, None)
        else:
            self._snapshots.clear()

    def snapshot_count(self, agent_id: str) -> int:
        return len(self._snapshots.get(agent_id, []))
