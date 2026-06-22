"""Execution history manager — persists workflow run records as command-like objects."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from utils.config import BASE_DIR
from utils.logger import setup_logger

logger = setup_logger(__name__)

HISTORY_FILE = BASE_DIR / "execution_history.json"
MAX_RECORDS = 50


@dataclass
class ExecutionRecord:
    """Encapsulates one workflow execution as a replayable command object."""
    record_id: str
    timestamp: float
    query: str
    workflow_dict: dict
    node_count: int
    edge_count: int
    success: bool
    summary: str = ""

    def to_dict(self) -> dict:
        return {
            "record_id": self.record_id,
            "timestamp": self.timestamp,
            "query": self.query,
            "workflow_dict": self.workflow_dict,
            "node_count": self.node_count,
            "edge_count": self.edge_count,
            "success": self.success,
            "summary": self.summary,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "ExecutionRecord":
        return cls(
            record_id=d["record_id"],
            timestamp=d["timestamp"],
            query=d["query"],
            workflow_dict=d["workflow_dict"],
            node_count=d.get("node_count", 0),
            edge_count=d.get("edge_count", 0),
            success=d.get("success", True),
            summary=d.get("summary", ""),
        )


class ExecutionHistory:
    """Manages a persistent stack of execution records.

    Each record captures the workflow graph, query, and result summary,
    enabling users to revisit and re-run any historical execution.
    """

    def __init__(self, path: Optional[Path] = None):
        self._path = path or HISTORY_FILE
        self._records: list[ExecutionRecord] = []
        self._load()

    def __len__(self) -> int:
        return len(self._records)

    def __iter__(self):
        return iter(self._records)

    def __getitem__(self, index: int) -> ExecutionRecord:
        return self._records[index]

    @property
    def records(self) -> list[ExecutionRecord]:
        return list(self._records)

    def add(self, record: ExecutionRecord) -> None:
        self._records.append(record)
        if len(self._records) > MAX_RECORDS:
            self._records = self._records[-MAX_RECORDS:]
        self._save()

    def get(self, record_id: str) -> Optional[ExecutionRecord]:
        for r in self._records:
            if r.record_id == record_id:
                return r
        return None

    def clear(self) -> None:
        self._records.clear()
        self._save()

    def _load(self) -> None:
        if not self._path.exists():
            return
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
            self._records = [ExecutionRecord.from_dict(d) for d in data]
            logger.info("Loaded %d execution record(s)", len(self._records))
        except Exception:
            logger.exception("Failed to load execution history")

    def _save(self) -> None:
        try:
            data = [r.to_dict() for r in self._records]
            self._path.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                                  encoding="utf-8")
        except Exception:
            logger.exception("Failed to save execution history")
