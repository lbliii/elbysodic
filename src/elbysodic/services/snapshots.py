"""Volume-local, verified SQLite snapshots for the single-replica Railway service."""

import logging
import os
import shutil
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Event, Thread

from elbysodic.db.migrations import CURRENT_SCHEMA_VERSION
from elbysodic.db.snapshot import snapshot_metadata
from elbysodic.services import archives

logger = logging.getLogger(__name__)
type Backup = Callable[[Path, Path], Path]
RESERVE = 64 * 1024 * 1024


def snapshot_directory(db: Path) -> Path | None:
    mount = os.environ.get("RAILWAY_VOLUME_MOUNT_PATH", "")
    if not mount or not db.resolve().is_relative_to(Path(mount).resolve()):
        return None
    return db.parent / ("." + db.name + "-snapshots")


def _copy(db: Path, target: Path, backup: Backup) -> None:
    # Account for committed pages still in WAL and reserve room for live writes.
    _, size = snapshot_metadata(db)
    if shutil.disk_usage(db.parent).free < size + max(RESERVE, size):
        raise OSError("Insufficient reserve on SQLite volume")
    backup(db, target)
    logger.warning("Verified SQLite snapshot %s", target.name)


def before_upgrade(db: Path, backup: Backup) -> None:
    directory = snapshot_directory(db)
    if directory is None or not db.is_file() or not db.stat().st_size:
        return
    version, _ = snapshot_metadata(db)
    if version < CURRENT_SCHEMA_VERSION:
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%f")
        _copy(db, directory / f"before-v{CURRENT_SCHEMA_VERSION}-{stamp}.sqlite3", backup)


def _recent(directory: Path, kind: str) -> list[Path]:
    return sorted(
        (
            p
            for p in directory.glob(f"{kind}-????????.sqlite3")
            if p.stem[len(kind) + 1 :].isdecimal() and not p.is_symlink() and p.is_file()
        ),
        reverse=True,
    )


def run_due(db: Path, backup: Backup, now: datetime) -> None:
    directory = snapshot_directory(db)
    if directory is None:
        return
    today = now.astimezone(UTC).date()
    monday = today - timedelta(days=today.weekday())
    # On an upgrade preserve older restore points and immediately capture the
    # new schema, even if today's scheduled files were made before migration.
    if os.getenv("ELB_BACKUP_PUBLIC_KEY"):
        upgraded = directory / f"after-v{CURRENT_SCHEMA_VERSION}-{today:%Y%m%d}.sqlite3"
        if not any(directory.glob(f"after-v{CURRENT_SCHEMA_VERSION}-*.sqlite3")):
            _copy(db, upgraded, backup)
    for kind, date, retain in (("daily", today, 4), ("weekly", monday, 2)):
        target = directory / f"{kind}-{date:%Y%m%d}.sqlite3"
        if not target.exists():
            _copy(db, target, backup)
            for expired in _recent(directory, kind)[retain:]:
                expired.unlink()


def snapshot_summary(db: Path | None) -> str:
    directory = snapshot_directory(db) if db else None
    if not directory:
        return "Volume schedule unavailable"
    daily = _recent(directory, "daily")
    weekly = _recent(directory, "weekly")
    if not daily or not weekly:
        return "Daily or weekly copy pending. Check the service logs."
    latest = datetime.fromtimestamp(daily[0].stat().st_mtime, UTC)
    stale = datetime.now(UTC) - latest > timedelta(hours=26) or datetime.now(
        UTC
    ) - datetime.fromtimestamp(weekly[0].stat().st_mtime, UTC) > timedelta(days=8)
    return (
        ("Overdue · " if stale else "")
        + f"Last daily copy {latest:%Y-%m-%d %H:%M} UTC · {len(daily)} daily and {len(weekly)} weekly · same volume · {archives.status(directory)}"
    )


@contextmanager
def schedule(db: Path, backup: Backup) -> Iterator[None]:
    if snapshot_directory(db) is None:
        yield
        return
    stop = Event()

    def run() -> None:
        while not stop.is_set():
            try:
                run_due(db, backup, datetime.now(UTC))
            except OSError, sqlite3.Error, RuntimeError, ValueError:
                logger.exception("SQLite snapshot failed. Check volume space and integrity.")
            else:
                directory = snapshot_directory(db)
                if directory:
                    try:
                        archives.sync(directory)
                    except Exception as exc:
                        # SDK exceptions can include URLs. Keep sensitive details out of logs.
                        logger.log(
                            logging.ERROR,
                            "Encrypted SQLite backup failed (%s). Retrying in 30 minutes.",
                            type(exc).__name__,
                        )
            stop.wait(1800)

    worker = Thread(target=run, name="sqlite-snapshots", daemon=True)
    worker.start()
    try:
        yield
    finally:
        stop.set()
        worker.join(timeout=5)
