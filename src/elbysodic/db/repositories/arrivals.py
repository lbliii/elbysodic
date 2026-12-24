"""Realm-scoped milestones for directors. Never fetch prose or working copies."""

from dataclasses import dataclass

from elbysodic.db.repository import ForumRepository


@dataclass(frozen=True, slots=True)
class Arrival:
    name: str
    username: str
    application_status: str | None
    face: str | None
    face_slug: str | None
    board_slug: str | None
    thread_slug: str | None
    title: str | None
    post_number: int | None
    shared: int | None


def invited_writers(repo: ForumRepository, community_id: int, *, can_review: bool) -> list[Arrival]:
    """One result per active invitee. Two faces of one writer never form an exchange."""
    rows = repo.connection.execute(
        """
        WITH invited AS (
            SELECT m.id, m.display_name, m.username, min(i.id) AS invitation_id
            FROM community_invitations i
            JOIN community_memberships m ON m.community_id = i.community_id
                AND m.id = i.accepted_membership_id AND m.user_id = i.accepted_user_id
            WHERE i.community_id = :cid AND i.status = 'accepted' AND m.is_active = 1
            GROUP BY m.id
        ),
        faces AS (
            SELECT c.membership_id, c.application_status,
                   CASE WHEN c.application_status IN ('accepted', 'submitted') THEN c.name END AS face,
                   CASE WHEN c.application_status IN ('accepted', 'submitted') THEN c.slug END AS slug,
                   row_number() OVER (PARTITION BY c.membership_id ORDER BY
                       CASE c.application_status WHEN 'accepted' THEN 1 WHEN 'submitted' THEN 2
                            WHEN 'revision_requested' THEN 3 ELSE 4 END, c.id) AS priority
            FROM characters c JOIN invited i ON c.membership_id = i.id
            WHERE c.community_id = :cid AND (c.application_status = 'accepted' OR :review)
        ),
        visible_posts AS (
            SELECT p.author_membership_id AS writer, p.thread_id, p.post_number, p.id,
                   min(p.author_membership_id) OVER scene !=
                   max(p.author_membership_id) OVER scene AS shared
            FROM posts p
            JOIN threads t ON t.community_id = p.community_id AND t.id = p.thread_id
            JOIN boards b ON b.community_id = t.community_id AND b.id = t.board_id
            WHERE p.community_id = :cid AND b.is_private = 0
                AND b.board_kind IN ('location', 'community')
                AND t.visibility IN ('members', 'public_preview') AND t.status != 'private'
                AND NOT EXISTS (
                    SELECT 1 FROM post_withdrawals w WHERE w.community_id = p.community_id
                        AND w.post_id = p.id AND w.restored_by_revision_id IS NULL
                )
            WINDOW scene AS (PARTITION BY p.thread_id)
        ),
        milestones AS (
            SELECT p.*, row_number() OVER (
                PARTITION BY writer ORDER BY shared DESC, p.id
            ) AS priority
            FROM visible_posts p JOIN invited i ON i.id = p.writer
        )
        SELECT i.display_name AS name, i.username, c.application_status, c.face,
               c.slug AS face_slug, b.slug AS board_slug, t.slug AS thread_slug,
               t.title, p.post_number, p.shared
        FROM invited i
        LEFT JOIN faces c ON c.membership_id = i.id AND c.priority = 1
        LEFT JOIN milestones p ON p.writer = i.id AND p.priority = 1
        LEFT JOIN threads t ON t.community_id = :cid AND t.id = p.thread_id
        LEFT JOIN boards b ON b.community_id = :cid AND b.id = t.board_id
        ORDER BY i.invitation_id DESC
        """,
        {"cid": community_id, "review": can_review},
    )
    return [Arrival(**dict(row)) for row in rows]
