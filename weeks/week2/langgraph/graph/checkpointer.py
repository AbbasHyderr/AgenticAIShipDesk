"""Checkpointer wiring — Postgres (preferred), SQLite (local durable), memory (ephemeral)."""

from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from langgraph.checkpoint.memory import InMemorySaver

DEFAULT_DATABASE_URL = "postgresql://agent:agent@localhost:5432/agentdb"
_DEFAULT_SQLITE = Path(__file__).resolve().parents[1] / "checkpoints.db"


def database_url() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)


@contextmanager
def open_checkpointer(*, backend: str = "postgres") -> Iterator:
    """Yield a checkpointer. Durable backends keep connections for the `with` block."""
    if backend == "memory":
        yield InMemorySaver()
        return

    if backend == "sqlite":
        from langgraph.checkpoint.sqlite import SqliteSaver

        db_path = os.environ.get("SQLITE_PATH", str(_DEFAULT_SQLITE))
        with SqliteSaver.from_conn_string(db_path) as saver:
            saver.setup()
            yield saver
        return

    from langgraph.checkpoint.postgres import PostgresSaver

    with PostgresSaver.from_conn_string(database_url()) as saver:
        saver.setup()
        yield saver
