"""Checkpointer wiring — Postgres (preferred), SQLite (local durable), memory."""

from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from langgraph.checkpoint.memory import InMemorySaver

DEFAULT_DATABASE_URL = "postgresql://agent:agent@localhost:5432/agentdb"
_DEFAULT_SQLITE = Path(__file__).resolve().parents[1] / "data" / "checkpoints.db"


def database_url() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)


def default_backend() -> str:
    # Prefer env; default sqlite for local lab (Compose sets postgres explicitly).
    return os.environ.get("CHECKPOINTER_BACKEND", "sqlite").strip().lower() or "sqlite"


@contextmanager
def open_checkpointer(*, backend: str | None = None) -> Iterator:
    backend = (backend or default_backend()).lower()

    if backend == "memory":
        yield InMemorySaver()
        return

    if backend == "sqlite":
        from langgraph.checkpoint.sqlite import SqliteSaver

        db_path = Path(os.environ.get("SQLITE_PATH", str(_DEFAULT_SQLITE)))
        db_path.parent.mkdir(parents=True, exist_ok=True)
        with SqliteSaver.from_conn_string(str(db_path)) as saver:
            saver.setup()
            yield saver
        return

    from langgraph.checkpoint.postgres import PostgresSaver

    with PostgresSaver.from_conn_string(database_url()) as saver:
        saver.setup()
        yield saver
