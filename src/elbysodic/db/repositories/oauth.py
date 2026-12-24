"""Store OAuth registrations, short-lived browser handoffs and token families."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from elbysodic.db.repositories.agents import AgentRepositoryMixin


class OAuthRepositoryMixin(AgentRepositoryMixin):
    def register_client(
        self,
        client_id: str,
        issuer: str,
        name: str,
        redirects: list[str],
        method: str,
        secret_hash: str,
        scopes: str,
        refresh_allowed: bool,
        now: int,
    ) -> None:
        # Leave active installations alone. Discard abandoned registrations and
        # expired credential history without touching the Studio audit trail.
        self.connection.execute("DELETE FROM oauth_requests WHERE expires<=?", (now,))
        self.connection.execute(
            """DELETE FROM oauth_tokens WHERE grant_id IN
                (SELECT id FROM agent_grants WHERE expires<=?)""",
            (now,),
        )
        self.connection.execute(
            """DELETE FROM oauth_clients WHERE created<?
            AND NOT EXISTS (SELECT 1 FROM oauth_requests r WHERE r.client_id=oauth_clients.id)
            AND NOT EXISTS (SELECT 1 FROM oauth_tokens t WHERE t.client_id=oauth_clients.id)""",
            (now - 90 * 86400,),
        )
        self.connection.execute(
            """INSERT INTO oauth_clients(id,issuer,name,redirects,method,secret_hash,scopes,refresh_allowed,created)
            VALUES (?,?,?,?,?,?,?,?,?)""",
            (
                client_id,
                issuer,
                name,
                json.dumps(redirects),
                method,
                secret_hash,
                scopes,
                refresh_allowed,
                now,
            ),
        )

    def oauth_client(self, client_id: str, issuer: str) -> sqlite3.Row | None:
        return self.connection.execute(
            "SELECT * FROM oauth_clients WHERE id=? AND issuer=?", (client_id, issuer)
        ).fetchone()

    def save_consent(
        self,
        digest: str,
        client_id: str,
        uid: int,
        session_hash: str,
        details: dict[str, Any],
        now: int,
    ) -> None:
        self.connection.execute("DELETE FROM oauth_requests WHERE expires<=?", (now,))
        self.connection.execute(
            """INSERT INTO oauth_requests(digest,client_id,user_id,session_hash,details,expires)
            VALUES(?,?,?,?,?,?)""",
            (digest, client_id, uid, session_hash, json.dumps(details), now + 600),
        )

    def take_consent(
        self, digest: str, uid: int, session_hash: str, now: int
    ) -> sqlite3.Row | None:
        return self.connection.execute(
            """DELETE FROM oauth_requests WHERE digest=? AND user_id=? AND session_hash=?
            AND session_hash!='' AND expires>? RETURNING *""",
            (digest, uid, session_hash, now),
        ).fetchone()

    def save_code(
        self, digest: str, client_id: str, uid: int, details: dict[str, Any], now: int
    ) -> None:
        self.connection.execute(
            """INSERT INTO oauth_requests(digest,client_id,user_id,session_hash,details,expires)
            VALUES(?,?,?,'',?,?)""",
            (digest, client_id, uid, json.dumps(details), now + 120),
        )

    def oauth_code(self, digest: str, client_id: str, now: int) -> sqlite3.Row | None:
        return self.connection.execute(
            """SELECT * FROM oauth_requests WHERE digest=? AND client_id=? AND session_hash='' AND expires>?""",
            (digest, client_id, now),
        ).fetchone()

    def redeem_code(self, digest: str, grant_id: int) -> None:
        self.connection.execute(
            "UPDATE oauth_requests SET grant_id=? WHERE digest=? AND grant_id IS NULL",
            (grant_id, digest),
        )

    def save_tokens(
        self,
        access_hash: str,
        refresh_hash: str | None,
        client_id: str,
        cid: int,
        grant_id: int,
        expires: int,
    ) -> None:
        self.connection.execute(
            """INSERT INTO oauth_tokens(access_hash,refresh_hash,client_id,community_id,grant_id,expires)
            VALUES(?,?,?,?,?,?)""",
            (access_hash, refresh_hash, client_id, cid, grant_id, expires),
        )

    def oauth_access(self, digest: str, issuer: str, now: int) -> sqlite3.Row | None:
        return self.connection.execute(
            """SELECT g.* FROM oauth_tokens t JOIN oauth_clients c ON c.id=t.client_id
            JOIN agent_grants g ON g.id=t.grant_id AND g.community_id=t.community_id
            WHERE t.access_hash=? AND t.expires>? AND t.rotated=0 AND c.issuer=?
            AND g.revoked=0 AND g.expires>?""",
            (digest, now, issuer, now),
        ).fetchone()

    def oauth_refresh(self, digest: str, client_id: str, now: int) -> sqlite3.Row | None:
        return self.connection.execute(
            """SELECT g.*,t.rotated FROM oauth_tokens t
            JOIN agent_grants g ON g.id=t.grant_id AND g.community_id=t.community_id
            WHERE t.refresh_hash=? AND t.client_id=? AND g.expires>? AND g.revoked=0""",
            (digest, client_id, now),
        ).fetchone()

    def rotate_refresh(self, digest: str) -> None:
        self.connection.execute("UPDATE oauth_tokens SET rotated=1 WHERE refresh_hash=?", (digest,))

    def token_grant(self, digest: str, client_id: str) -> int | None:
        row = self.connection.execute(
            """SELECT grant_id FROM oauth_tokens WHERE client_id=? AND (access_hash=? OR refresh_hash=?)""",
            (client_id, digest, digest),
        ).fetchone()
        return int(row["grant_id"]) if row else None

    def revoke_oauth_family(self, grant_id: int, client_id: str) -> None:
        row = self.connection.execute(
            """SELECT g.* FROM agent_grants g JOIN oauth_tokens t
            ON t.community_id=g.community_id AND t.grant_id=g.id
            WHERE t.client_id=? AND g.id=? AND g.revoked=0 LIMIT 1""",
            (client_id, grant_id),
        ).fetchone()
        if row:
            self.revoke_agent_grant(
                row["community_id"], row["membership_id"], row["user_id"], grant_id
            )
            self.create_staff_audit_event(
                row["community_id"],
                row["membership_id"],
                capability="manage_navigation",
                target_family="agent_grant",
                target_id=grant_id,
                action="oauth_revoke",
                outcome="accepted",
            )
