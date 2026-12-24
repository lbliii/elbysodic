"""Scoped draft storage. Mutations run under the service's immediate transaction."""

import json
from dataclasses import dataclass
from datetime import UTC, datetime

from elbysodic.db.repository import ForumRepository

type Key = tuple[int, int, str, int, int]


@dataclass(frozen=True, slots=True)
class Draft:
    version: int
    payload: dict[str, object] | None


def read(repo: ForumRepository, key: Key) -> Draft:
    row = repo.connection.execute(
        """SELECT version,payload FROM writing_drafts WHERE community_id=? AND editor_id=?
           AND kind=? AND target_id=? AND character_id=?""",
        key,
    ).fetchone()
    if not row:
        return Draft(0, None)
    return Draft(row["version"], json.loads(row["payload"]) if row["payload"] else None)


def recent_face(repo: ForumRepository, key: Key) -> int | None:
    row = repo.connection.execute(
        """SELECT character_id FROM writing_drafts WHERE community_id=? AND editor_id=?
           AND kind=? AND target_id=? AND payload<>'' ORDER BY updated_at DESC LIMIT 1""",
        key[:4],
    ).fetchone()
    return row["character_id"] if row else None


def write(
    repo: ForumRepository, key: Key, version: int, payload: dict[str, object] | None
) -> Draft:
    now = datetime.now(UTC).isoformat(timespec="microseconds")
    encoded = json.dumps(payload, ensure_ascii=False) if payload is not None else ""
    if version == 0:
        repo.connection.execute(
            """INSERT INTO writing_drafts
               (community_id,editor_id,kind,target_id,character_id,version,payload,updated_at)
               VALUES (?,?,?,?,?,1,?,?) ON CONFLICT DO NOTHING""",
            (*key, encoded, now),
        )
    else:
        repo.connection.execute(
            """UPDATE writing_drafts SET payload=?, version=version+1,updated_at=?
               WHERE community_id=? AND editor_id=? AND kind=? AND target_id=?
               AND character_id=? AND version=?""",
            (encoded, now, *key, version),
        )
    return read(repo, key)


def recent_starts(repo: ForumRepository, cid: int, editor: int) -> list[tuple[str, int, int]]:
    """Only routing metadata for the current writer. Never select their prose."""
    rows = repo.connection.execute(
        """SELECT kind, target_id, character_id FROM writing_drafts
        WHERE community_id=? AND editor_id=? AND kind IN ('thread','reply')
          AND payload<>'' AND (length(trim(json_extract(payload,'$.body')))>0
          OR length(trim(json_extract(payload,'$.title')))>0)
        ORDER BY updated_at DESC LIMIT 8""",
        (cid, editor),
    )
    return [(r["kind"], r["target_id"], r["character_id"]) for r in rows]
