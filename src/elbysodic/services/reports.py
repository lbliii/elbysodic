"""Post reports are private membership records, separate from public scene history."""

from dataclasses import dataclass

from elbysodic.db.repositories import reports as storage
from elbysodic.db.repository import ForumRepository
from elbysodic.domain.models import Board, CommunityMembership, Post, Role
from elbysodic.services import AppServices, policies


@dataclass(frozen=True, slots=True)
class Source:
    title: str
    href: str
    author: str
    number: int
    body: str


@dataclass(frozen=True, slots=True)
class Ticket:
    id: int
    source: Source
    concern: str
    state: str
    label: str
    history: tuple[storage.Decision, ...] = ()
    access_action: str = ""


@dataclass(frozen=True, slots=True)
class Inbox:
    mine: list[Ticket]
    review: list[Ticket]
    staff: bool


def _actor(services: AppServices) -> tuple[CommunityMembership, Role]:
    viewer = services.viewer()
    repo = services.repo
    member = repo.get_membership(viewer.community.id, viewer.membership.id)
    if not member.is_active or member.user_id != viewer.membership.user_id:
        raise PermissionError
    return member, repo.get_role(member.community_id, member.role_id)


def _source(
    repo: ForumRepository, member: CommunityMembership, role: Role, post_id: int
) -> tuple[Post, Board, Source]:
    cid = member.community_id
    post = repo.get_post(cid, post_id)
    thread = repo.get_thread(cid, post.thread_id)
    board = repo.get_board(cid, thread.board_id)
    if not policies.can_view_board(member, board, role):
        raise LookupError
    character = repo.get_character(cid, post.author_character_id)
    return (
        post,
        board,
        Source(
            thread.title,
            f"/boards/{board.slug}/threads/{thread.slug}#post-{post.post_number}",
            character.name,
            post.post_number,
            post.body,
        ),
    )


def preview(services: AppServices, post_id: int) -> Source:
    member, role = _actor(services)
    post, _, source = _source(services.repo, member, role, post_id)
    if post.author_membership_id == member.id:
        raise LookupError
    return source


def file_report(services: AppServices, post_id: int, concern: str) -> None:
    concern = concern.strip()
    if not 1 <= len(concern) <= 3000:
        raise ValueError("Describe the concern in 1 to 3,000 characters.")
    with services.repo.transaction():
        member, role = _actor(services)
        post, _, _ = _source(services.repo, member, role, post_id)
        if post.author_membership_id == member.id:
            raise LookupError
        storage.file_case(services.repo, member.community_id, member.id, post, concern)


def _access(
    repo: ForumRepository, member: CommunityMembership, role: Role, case: storage.Case
) -> str:
    if not policies.can_manage_world(member, role):
        return ""
    target = repo.get_membership(member.community_id, case.subject_id)
    if case.state == "suspended" and not target.is_active:
        return "restored"
    if case.state != "open" or not target.is_active:
        return ""
    target_role = repo.get_role(member.community_id, target.role_id)
    if policies.can_manage_world(target, target_role):
        return ""
    return "suspended"


def inbox(services: AppServices) -> Inbox:
    member, role = _actor(services)
    repo = services.repo
    cid = member.community_id
    staff = policies.can_manage_threads(member, role)
    mine: list[Ticket] = []
    review: list[Ticket] = []
    labels = {
        "open": "Awaiting review",
        "dismissed": "Closed without action",
        "resolved": "Resolved",
        "suspended": "Realm access suspended",
        "restored": "Realm access restored",
    }
    reviewers: list[tuple[CommunityMembership, Role]] | None = None
    for reviewing in [False, True] if staff else [False]:
        for case in storage.cases(repo, cid, member.id, review=reviewing):
            board = None
            try:
                _, board, source = _source(repo, member, role, case.post_id)
            except LookupError:
                if reviewing:
                    continue
                source = Source("Scene no longer available", "", "", 0, "")
            frozen = Source(
                source.title,
                source.href,
                source.author,
                source.number,
                case.evidence if reviewing else "",
            )
            label = labels[case.state]
            if not reviewing and case.state == "open" and board is not None:
                if reviewers is None:
                    members = [
                        m for m in repo.list_memberships(cid) if m.is_active and m.id != member.id
                    ]
                    roles = repo.roles_for_memberships([m.id for m in members])
                    reviewers = [
                        (m, roles[m.id])
                        for m in members
                        if m.id in roles and policies.can_manage_threads(m, roles[m.id])
                    ]
                if not any(
                    m.id != case.subject_id and policies.can_view_board(m, board, r)
                    for m, r in reviewers
                ):
                    label = "Saved · No independent reviewer has access yet"
            if not reviewing and case.state in {"suspended", "restored"}:
                label = "Reviewed · action taken"
            (review if reviewing else mine).append(
                Ticket(
                    case.id,
                    frozen,
                    case.concern,
                    case.state if reviewing else "",
                    label,
                    tuple(storage.history(repo, cid, case.id)) if reviewing else (),
                    _access(repo, member, role, case) if reviewing else "",
                )
            )
    return Inbox(mine, review, staff)


def decide(
    services: AppServices, case_id: int, decision: str, note: str, *, confirmed: bool = False
) -> None:
    repo = services.repo
    with repo.transaction():
        member, role = _actor(services)
        cid = member.community_id
        if not policies.can_manage_threads(member, role):
            raise PermissionError
        cases = storage.cases(repo, cid, member.id, review=True, case_id=case_id)
        if not cases:
            raise LookupError
        case = cases[0]
        _source(repo, member, role, case.post_id)
        if decision in {"suspended", "restored"}:
            if decision != _access(repo, member, role, case):
                raise PermissionError
            if not confirmed:
                raise ValueError("Confirm the change to realm access.")
        elif case.state != "open" or decision not in {"dismissed", "resolved"}:
            raise ValueError("Choose a decision for an open report.")
        if not 1 <= len(note.strip()) <= 2000:
            raise ValueError("Record a private decision note of up to 2,000 characters.")
        storage.decide(repo, cid, member.id, case, decision, note.strip())
