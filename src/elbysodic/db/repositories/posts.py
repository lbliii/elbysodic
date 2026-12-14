"""Post and post-revision repository methods."""

from __future__ import annotations

import json
from collections import defaultdict

from elbysodic.db.repositories.base import (
    _last_id,
    _next_update_stamp,
    _utc_now,
)
from elbysodic.db.repositories.claims import ClaimRepositoryMixin
from elbysodic.db.repositories.rows import (
    _post_from_row,
    _post_revision_from_row,
)
from elbysodic.domain.models import Post, PostRevision


class PostRepositoryMixin(ClaimRepositoryMixin):
    def create_post(
        self,
        community_id: int,
        thread_id: int,
        author_character_id: int,
        body: str,
    ) -> Post:
        with self.transaction():
            self.get_thread(community_id, thread_id)
            character = self.get_character(community_id, author_character_id)
            now = _utc_now()
            post_number = self._next_post_number(community_id, thread_id)
            cursor = self.connection.execute(
                """
                INSERT INTO posts (
                    community_id,
                    thread_id,
                    post_number,
                    author_membership_id,
                    author_character_id,
                    body,
                    created_at,
                    updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    community_id,
                    thread_id,
                    post_number,
                    character.membership_id,
                    author_character_id,
                    body,
                    now,
                    now,
                ),
            )
            post_id = _last_id(cursor)
            self.connection.execute(
                """
                UPDATE community_memberships
                SET post_count = post_count + 1
                WHERE community_id = ? AND id = ?
                """,
                (community_id, character.membership_id),
            )
            self.connection.execute(
                """
                UPDATE threads
                SET updated_at = ?
                WHERE community_id = ? AND id = ?
                """,
                (now, community_id, thread_id),
            )
            self.connection.execute(
                """
                INSERT OR IGNORE INTO thread_participants (
                    community_id, thread_id, character_id, added_at
                )
                VALUES (?, ?, ?, ?)
                """,
                (community_id, thread_id, author_character_id, now),
            )
        return self.get_post(community_id, post_id)

    def _next_post_number(self, community_id: int, thread_id: int) -> int:
        row = self.connection.execute(
            """
            SELECT COALESCE(MAX(post_number), 0) + 1 AS next_post_number
            FROM posts
            WHERE community_id = ? AND thread_id = ?
            """,
            (community_id, thread_id),
        ).fetchone()
        return int(row["next_post_number"])

    def update_post_body(self, community_id: int, post_id: int, body: str) -> Post:
        post = self.get_post(community_id, post_id)
        self.connection.execute(
            """
            UPDATE posts
            SET body = ?, updated_at = ?
            WHERE community_id = ? AND id = ?
            """,
            (body, _next_update_stamp(post.updated_at), community_id, post_id),
        )
        self._commit()
        return self.get_post(community_id, post_id)

    def create_post_revision(
        self,
        community_id: int,
        post_id: int,
        editor_membership_id: int,
        previous_body: str,
        new_body: str,
    ) -> PostRevision:
        self.get_post(community_id, post_id)
        self.get_membership(community_id, editor_membership_id)
        cursor = self.connection.execute(
            """
            INSERT INTO post_revisions (
                community_id,
                post_id,
                editor_membership_id,
                previous_body,
                new_body,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (community_id, post_id, editor_membership_id, previous_body, new_body, _utc_now()),
        )
        self._commit()
        return self.get_post_revision(community_id, _last_id(cursor))

    def withdrawal_editor(self, community_id: int, post_id: int) -> int | None:
        row = self.connection.execute(
            """SELECT r.editor_membership_id
               FROM post_withdrawals w JOIN post_revisions r
                 ON (r.community_id,r.post_id,r.id)=(w.community_id,w.post_id,w.revision_id)
               WHERE w.community_id=? AND w.post_id=? AND w.restored_by_revision_id IS NULL""",
            (community_id, post_id),
        ).fetchone()
        return int(row[0]) if row else None

    def restoration_ids(self, community_id: int, post_id: int) -> set[int]:
        # The "before" value of a restoration is a notice, never a draft to publish.
        return {
            int(row[0])
            for row in self.connection.execute(
                """SELECT restored_by_revision_id FROM post_withdrawals
               WHERE community_id=? AND post_id=? AND restored_by_revision_id IS NOT NULL""",
                (community_id, post_id),
            )
        }

    def record_withdrawal(self, revision: PostRevision) -> None:
        self.connection.execute(
            """INSERT INTO post_withdrawals(community_id,post_id,revision_id)
               VALUES(?,?,?)""",
            (revision.community_id, revision.post_id, revision.id),
        )
        self._commit()

    def end_withdrawal(self, revision: PostRevision) -> None:
        cursor = self.connection.execute(
            """UPDATE post_withdrawals SET restored_by_revision_id=?
               WHERE community_id=? AND post_id=? AND restored_by_revision_id IS NULL""",
            (revision.id, revision.community_id, revision.post_id),
        )
        if cursor.rowcount != 1:
            raise ValueError("This withdrawal has changed. Reload the post.")
        self._commit()

    def get_post_revision(self, community_id: int, revision_id: int) -> PostRevision:
        row = self.connection.execute(
            """
            SELECT
                id,
                community_id,
                post_id,
                editor_membership_id,
                previous_body,
                new_body,
                created_at
            FROM post_revisions
            WHERE community_id = ? AND id = ?
            """,
            (community_id, revision_id),
        ).fetchone()
        if row is None:
            raise LookupError(f"post revision not found in community {community_id}: {revision_id}")
        return _post_revision_from_row(row)

    def list_post_revisions(self, community_id: int, post_id: int) -> list[PostRevision]:
        self.get_post(community_id, post_id)
        rows = self.connection.execute(
            """
            SELECT
                id,
                community_id,
                post_id,
                editor_membership_id,
                previous_body,
                new_body,
                created_at
            FROM post_revisions
            WHERE community_id = ? AND post_id = ?
            ORDER BY created_at DESC, id DESC
            """,
            (community_id, post_id),
        ).fetchall()
        return [_post_revision_from_row(row) for row in rows]

    def get_post(self, community_id: int, post_id: int) -> Post:
        row = self.connection.execute(
            """
            SELECT
                id,
                community_id,
                thread_id,
                post_number,
                author_membership_id,
                author_character_id,
                body,
                created_at,
                updated_at
            FROM posts
            WHERE community_id = ? AND id = ?
            """,
            (community_id, post_id),
        ).fetchone()
        if row is None:
            raise LookupError(f"post not found in community {community_id}: {post_id}")
        return _post_from_row(row)

    def get_post_by_number(self, community_id: int, thread_id: int, post_number: int) -> Post:
        row = self.connection.execute(
            """
            SELECT
                id,
                community_id,
                thread_id,
                post_number,
                author_membership_id,
                author_character_id,
                body,
                created_at,
                updated_at
            FROM posts
            WHERE community_id = ? AND thread_id = ? AND post_number = ?
            """,
            (community_id, thread_id, post_number),
        ).fetchone()
        if row is None:
            raise LookupError(
                f"post number {post_number} not found in community {community_id} "
                f"thread {thread_id}"
            )
        return _post_from_row(row)

    def list_posts_by_ids(
        self,
        community_id: int,
        post_ids: list[int],
    ) -> dict[int, Post]:
        if not post_ids:
            return {}
        rows = self.connection.execute(
            """
            SELECT
                id,
                community_id,
                thread_id,
                post_number,
                author_membership_id,
                author_character_id,
                body,
                created_at,
                updated_at
            FROM posts
            WHERE community_id = ?
              AND id IN (SELECT value FROM json_each(?))
            ORDER BY id
            """,
            (community_id, json.dumps(post_ids)),
        ).fetchall()
        posts = [_post_from_row(row) for row in rows]
        return {post.id: post for post in posts}

    def list_posts(self, community_id: int, thread_id: int) -> list[Post]:
        rows = self.connection.execute(
            """
            SELECT
                id,
                community_id,
                thread_id,
                post_number,
                author_membership_id,
                author_character_id,
                body,
                created_at,
                updated_at
            FROM posts
            WHERE community_id = ? AND thread_id = ?
            ORDER BY post_number
            """,
            (community_id, thread_id),
        ).fetchall()
        return [_post_from_row(row) for row in rows]

    def list_posts_for_threads(
        self,
        community_id: int,
        thread_ids: list[int],
    ) -> dict[int, list[Post]]:
        if not thread_ids:
            return {}
        rows = self.connection.execute(
            """
            SELECT
                id,
                community_id,
                thread_id,
                post_number,
                author_membership_id,
                author_character_id,
                body,
                created_at,
                updated_at
            FROM posts
            WHERE community_id = ?
              AND thread_id IN (SELECT value FROM json_each(?))
            ORDER BY thread_id, post_number
            """,
            (community_id, json.dumps(thread_ids)),
        ).fetchall()
        posts_by_thread: dict[int, list[Post]] = defaultdict(list)
        for row in rows:
            post = _post_from_row(row)
            posts_by_thread[post.thread_id].append(post)
        return dict(posts_by_thread)

    def post_counts_by_thread(
        self,
        community_id: int,
        thread_ids: list[int],
    ) -> dict[int, int]:
        if not thread_ids:
            return {}
        rows = self.connection.execute(
            """
            SELECT thread_id, COUNT(*) AS post_count
            FROM posts
            WHERE community_id = ?
              AND thread_id IN (SELECT value FROM json_each(?))
            GROUP BY thread_id
            """,
            (community_id, json.dumps(thread_ids)),
        ).fetchall()
        return {int(row["thread_id"]): int(row["post_count"]) for row in rows}

    def list_posts_by_character(self, community_id: int, character_id: int) -> list[Post]:
        self.get_character(community_id, character_id)
        rows = self.connection.execute(
            """
            SELECT
                id,
                community_id,
                thread_id,
                post_number,
                author_membership_id,
                author_character_id,
                body,
                created_at,
                updated_at
            FROM posts
            WHERE community_id = ? AND author_character_id = ?
            ORDER BY created_at DESC, id DESC
            """,
            (community_id, character_id),
        ).fetchall()
        return [_post_from_row(row) for row in rows]
