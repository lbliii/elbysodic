"""Realm-scoped board grants. Store only token hashes and canonical review data."""

from __future__ import annotations

import sqlite3

from elbysodic.db.repositories.audit import AuditRepositoryMixin
from elbysodic.db.repositories.base import _last_id


class AgentRepositoryMixin(AuditRepositoryMixin):
    def create_agent_grant(
        self,
        community_id: int,
        membership_id: int,
        user_id: int,
        label: str,
        scope: str,
        digest: str,
        expires: int,
    ) -> int:
        if self.get_membership(community_id, membership_id).user_id != user_id:
            raise PermissionError("Invalid grant owner.")
        return _last_id(
            self.connection.execute(
                """INSERT INTO agent_grants
            (community_id,membership_id,user_id,label,scope,digest,expires)
            VALUES (?,?,?,?,?,?,?)""",
                (community_id, membership_id, user_id, label, scope, digest, expires),
            )
        )

    def active_agent_grant(self, digest: str, now: int) -> sqlite3.Row:
        row = self.connection.execute(
            "SELECT * FROM agent_grants WHERE digest=? AND expires>? AND revoked=0", (digest, now)
        ).fetchone()
        if row is None:
            raise PermissionError("Invalid grant.")
        return row

    def active_agent_grants(self, cid: int, mid: int, uid: int, now: int) -> list[sqlite3.Row]:
        return self.connection.execute(
            """SELECT id,label,scope,expires, EXISTS(SELECT 1 FROM oauth_tokens t WHERE t.grant_id=agent_grants.id) AS oauth FROM agent_grants
            WHERE community_id=? AND membership_id=? AND user_id=?
            AND revoked=0 AND expires>? ORDER BY id DESC""",
            (cid, mid, uid, now),
        ).fetchall()

    def revoke_agent_grant(self, cid: int, mid: int, uid: int, grant_id: int) -> None:
        result = self.connection.execute(
            """UPDATE agent_grants SET revoked=1 WHERE community_id=? AND membership_id=?
            AND user_id=? AND id=? AND revoked=0""",
            (cid, mid, uid, grant_id),
        )
        if not result.rowcount:
            raise ValueError("That key is no longer available.")
        self.connection.execute(
            "UPDATE agent_reviews SET state='revoked' WHERE community_id=? AND grant_id=? AND state='pending'",
            (cid, grant_id),
        )

    def propose_board_change(
        self, cid: int, grant_id: int, payload: str, expires: int, now: int
    ) -> int:
        pending = self.connection.execute(
            """SELECT id,payload FROM agent_reviews WHERE community_id=? AND grant_id=?
            AND state='pending' AND expires>?""",
            (cid, grant_id, now),
        ).fetchall()
        for row in pending:
            if row["payload"] == payload:
                return int(row["id"])
        if len(pending) >= 10:
            raise ValueError("Review outstanding proposals in Studio first.")
        return _last_id(
            self.connection.execute(
                """INSERT INTO agent_reviews (community_id,grant_id,payload,expires)
            VALUES (?,?,?,?)""",
                (cid, grant_id, payload, expires),
            )
        )

    def agent_reviews(self, cid: int, mid: int, uid: int, now: int) -> list[sqlite3.Row]:
        return self.connection.execute(
            """SELECT r.id,r.payload,r.expires,g.label FROM agent_reviews r
            JOIN agent_grants g ON g.community_id=r.community_id AND g.id=r.grant_id
            WHERE g.community_id=? AND g.membership_id=? AND g.user_id=?
            AND g.scope='propose' AND g.revoked=0 AND g.expires>?
            AND r.state='pending' AND r.expires>? ORDER BY r.id DESC""",
            (cid, mid, uid, now, now),
        ).fetchall()

    def decide_agent_review(
        self, cid: int, mid: int, uid: int, review_id: int, now: int, apply: bool
    ) -> str:
        for row in self.agent_reviews(cid, mid, uid, now):
            if row["id"] == review_id:
                self.connection.execute(
                    "UPDATE agent_reviews SET state=? WHERE community_id=? AND id=? AND state='pending'",
                    ("applied" if apply else "declined", cid, review_id),
                )
                return str(row["payload"])
        raise ValueError("That proposal is no longer available.")
