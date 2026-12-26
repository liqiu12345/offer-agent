"""SQLite 会话检查点。

持久化落在独立的数据库文件，不写入业务库 offer_agent.db。
图运行时仍使用 LangGraph 的 InMemorySaver 语义，每次写入同步刷到 SQLite，
重新打开同一个文件可以恢复中断中的计划确认。
"""

from __future__ import annotations

import pickle
import sqlite3
import threading
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from langchain_core.runnables import RunnableConfig

from langgraph.checkpoint.base import ChannelVersions, Checkpoint, CheckpointMetadata
from langgraph.checkpoint.memory import InMemorySaver

from app.core.config import DATA_DIR


def default_checkpoint_path() -> Path:
    return DATA_DIR / "v3_session_checkpoints.db"


class SqliteSessionSaver(InMemorySaver):
    def __init__(self, path: str | Path) -> None:
        super().__init__()
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS checkpoint_threads (
                    thread_id TEXT PRIMARY KEY,
                    payload BLOB NOT NULL
                )
                """
            )
        self._load_threads()

    def close(self) -> None:
        return None

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path)

    def __enter__(self) -> SqliteSessionSaver:
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()

    def put(
        self,
        config: RunnableConfig,
        checkpoint: Checkpoint,
        metadata: CheckpointMetadata,
        new_versions: ChannelVersions,
    ) -> RunnableConfig:
        saved = super().put(config, checkpoint, metadata, new_versions)
        self._persist_thread(config["configurable"]["thread_id"])
        return saved

    def put_writes(
        self,
        config: RunnableConfig,
        writes: Sequence[tuple[str, Any]],
        task_id: str,
        task_path: str = "",
    ) -> None:
        super().put_writes(config, writes, task_id, task_path)
        self._persist_thread(config["configurable"]["thread_id"])

    def delete_thread(self, thread_id: str) -> None:
        super().delete_thread(thread_id)
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM checkpoint_threads WHERE thread_id = ?", (thread_id,))

    def _load_threads(self) -> None:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT thread_id, payload FROM checkpoint_threads").fetchall()
        for thread_id, payload in rows:
            data = pickle.loads(payload)
            restored: dict[str, dict] = defaultdict(dict)
            for namespace, checkpoints in data["storage"].items():
                restored[namespace] = dict(checkpoints)
            self.storage[thread_id] = restored
            for key, value in data["writes"].items():
                self.writes[key] = value
            for key, value in data["blobs"].items():
                self.blobs[key] = value

    def _persist_thread(self, thread_id: str) -> None:
        namespaces = self.storage.get(thread_id, {})
        storage = {namespace: dict(checkpoints) for namespace, checkpoints in namespaces.items()}
        writes = {key: value for key, value in self.writes.items() if key[0] == thread_id}
        blobs = {key: value for key, value in self.blobs.items() if key[0] == thread_id}
        payload = pickle.dumps({"storage": storage, "writes": writes, "blobs": blobs})
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO checkpoint_threads (thread_id, payload)
                VALUES (?, ?)
                ON CONFLICT(thread_id) DO UPDATE SET payload = excluded.payload
                """,
                (thread_id, sqlite3.Binary(payload)),
            )
