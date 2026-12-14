"""Account-wide rescue. All writes run inside the caller's repository transaction."""

from __future__ import annotations

from dataclasses import dataclass

from elbysodic.db.repositories.base import _utc_now
from elbysodic.db.repository import ForumRepository


@dataclass(frozen=True, slots=True)
class BrowserSession:
    current: bool
    created: str
    seen: str


def active_browsers(repo: ForumRepository, user_id: int, session_id: int) -> list[BrowserSession]:
    rows = repo.connection.execute(
        """SELECT id, created_at, last_seen_at FROM user_sessions
           WHERE user_id=? AND revoked_at IS NULL
           AND (expires_at IS NULL OR expires_at>?)
           ORDER BY (id=?) DESC, last_seen_at DESC""",
        (user_id, _utc_now(), session_id),
    )
    return [
        BrowserSession(
            row["id"] == session_id,
            row["created_at"][:16].replace("T", " "),
            row["last_seen_at"][:16].replace("T", " "),
        )
        for row in rows
    ]


def issued_date(repo: ForumRepository, user_id: int) -> str:
    row = repo.connection.execute(
        "SELECT created_at FROM account_recovery_codes WHERE user_id=?", (user_id,)
    ).fetchone()
    return row["created_at"][:10] if row else ""


def replace_code(repo: ForumRepository, user_id: int, digest: str) -> None:
    repo.connection.execute(
        """INSERT INTO account_recovery_codes(user_id,digest,created_at)
        VALUES (?,?,?) ON CONFLICT(user_id) DO UPDATE SET
        digest=excluded.digest,created_at=excluded.created_at""",
        (user_id, digest, _utc_now()),
    )


def matching_account(repo: ForumRepository, email: str, digest: str) -> int | None:
    row = repo.connection.execute(
        """SELECT codes.user_id FROM account_recovery_codes codes JOIN users u ON u.id=codes.user_id
        WHERE codes.digest=? AND u.email=?""",
        (digest, email),
    ).fetchone()
    return row["user_id"] if row else None


def consume_code(repo: ForumRepository, user_id: int, digest: str) -> bool:
    return (
        repo.connection.execute(
            "DELETE FROM account_recovery_codes WHERE user_id=? AND digest=?", (user_id, digest)
        ).rowcount
        == 1
    )


def end_sessions(repo: ForumRepository, user_id: int) -> None:
    repo.connection.execute(
        """UPDATE user_sessions SET revoked_at=?, selected_community_id=NULL,
        selected_membership_id=NULL WHERE user_id=? AND revoked_at IS NULL""",
        (_utc_now(), user_id),
    )


def disconnect_credentials(repo: ForumRepository, user_id: int) -> None:
    end_sessions(repo, user_id)
    repo.connection.execute("DELETE FROM user_passkey_credentials WHERE user_id=?", (user_id,))
    repo.connection.execute("DELETE FROM oauth_requests WHERE user_id=?", (user_id,))
    repo.connection.execute(
        """DELETE FROM oauth_tokens WHERE grant_id IN
        (SELECT id FROM agent_grants WHERE user_id=?)""",
        (user_id,),
    )
    repo.connection.execute(
        """UPDATE agent_reviews SET state='revoked'
        WHERE state='pending' AND grant_id IN
        (SELECT id FROM agent_grants WHERE user_id=?)""",
        (user_id,),
    )
    repo.connection.execute("UPDATE agent_grants SET revoked=1 WHERE user_id=?", (user_id,))
