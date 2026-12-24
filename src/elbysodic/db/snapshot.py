"""Read the schema version and logical database size, including WAL pages."""

import sqlite3
from contextlib import closing
from pathlib import Path


def snapshot_metadata(path: Path) -> tuple[int, int]:
    with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)) as source:
        version = source.execute("PRAGMA user_version").fetchone()[0]
        pages = source.execute("PRAGMA page_count").fetchone()[0]
        size = source.execute("PRAGMA page_size").fetchone()[0]
    return version, pages * size


def verify_copy(path: Path) -> None:
    """Read a private, authenticated, standalone SQLite file without mutating it."""
    uri = f"{path.resolve().as_uri()}?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        if (
            db.execute("PRAGMA integrity_check").fetchone() != ("ok",)
            or db.execute("PRAGMA foreign_key_check").fetchone() is not None
            or db.execute("SELECT 1 FROM sqlite_schema WHERE type='table'").fetchone() is None
        ):
            raise RuntimeError("Recovered SQLite database failed verification")
