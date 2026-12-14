"""Private report storage. Caller rechecks authority under the writer lock."""

from dataclasses import dataclass

from elbysodic.db.repositories.base import _utc_now
from elbysodic.db.repository import ForumRepository
from elbysodic.domain.models import Post


@dataclass(frozen=True, slots=True)
class Case:
    id: int
    post_id: int
    subject_id: int
    reporter_id: int
    concern: str
    evidence: str
    state: str
    created_at: str


@dataclass(frozen=True, slots=True)
class Decision:
    reviewer: str
    decision: str
    staff_note: str
    created_at: str


def file_case(repo: ForumRepository, cid: int, reporter: int, post: Post, concern: str) -> None:
    cursor = repo.connection.execute(
        """INSERT INTO post_reports
    (community_id,post_id,reporter_id,subject_id,concern,evidence,created_at)
    VALUES(?,?,?,?,?,?,?) ON CONFLICT(community_id,post_id,reporter_id) WHERE state='open' DO NOTHING""",
        (cid, post.id, reporter, post.author_membership_id, concern, post.body, _utc_now()),
    )
    if not cursor.rowcount:
        raise ValueError("You already have an open report for this post.")


def cases(
    repo: ForumRepository, cid: int, mid: int, *, review: bool, case_id: int | None = None
) -> list[Case]:
    rows = repo.connection.execute(
        """SELECT id,post_id,subject_id,reporter_id,concern,evidence,state,created_at
        FROM post_reports WHERE community_id=:cid AND
        ((:review AND reporter_id<>:mid AND subject_id<>:mid) OR (NOT :review AND reporter_id=:mid))
        AND (:case_id IS NULL OR id=:case_id) ORDER BY state='open' DESC, state='suspended' DESC, id DESC""",
        {"cid": cid, "mid": mid, "review": review, "case_id": case_id},
    )
    return [Case(**dict(row)) for row in rows]


def history(repo: ForumRepository, cid: int, case_id: int) -> list[Decision]:
    rows = repo.connection.execute(
        """SELECT m.display_name AS reviewer,d.decision,d.staff_note,d.created_at
    FROM post_report_decisions d JOIN community_memberships m
    ON m.community_id=d.community_id AND m.id=d.reviewer_id
    WHERE d.community_id=? AND d.report_id=? ORDER BY d.id""",
        (cid, case_id),
    )
    return [Decision(**dict(row)) for row in rows]


def decide(repo: ForumRepository, cid: int, mid: int, case: Case, state: str, note: str) -> None:
    now = _utc_now()
    result = repo.connection.execute(
        """UPDATE post_reports SET state=? WHERE community_id=? AND id=?
        AND state=? AND reporter_id<>? AND subject_id<>?""",
        (state, cid, case.id, case.state, mid, mid),
    )
    if result.rowcount != 1:
        raise ValueError("This report has changed. Refresh to see the latest decision.")
    if state in {"suspended", "restored"}:
        active = int(state == "restored")
        result = repo.connection.execute(
            """UPDATE community_memberships SET is_active=?
          WHERE community_id=? AND id=? AND is_active<>?""",
            (active, cid, case.subject_id, active),
        )
        if result.rowcount != 1:
            raise ValueError("Access changed while you were reviewing. Refresh the report.")
        if not active:
            repo.connection.execute(
                """UPDATE user_sessions SET selected_community_id=NULL,selected_membership_id=NULL
                   WHERE selected_community_id=? AND selected_membership_id=?""",
                (cid, case.subject_id),
            )
            repo.connection.execute(
                """UPDATE agent_grants SET revoked=1 WHERE community_id=? AND membership_id=?""",
                (cid, case.subject_id),
            )
    repo.connection.execute(
        """INSERT INTO post_report_decisions
        (community_id,report_id,reviewer_id,decision,staff_note,created_at) VALUES(?,?,?,?,?,?)""",
        (cid, case.id, mid, state, note, now),
    )
