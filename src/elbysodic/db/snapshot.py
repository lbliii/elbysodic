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
