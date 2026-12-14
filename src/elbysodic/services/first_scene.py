"""One private next step for the writer's current realm, before their first post."""

from dataclasses import dataclass
from urllib.parse import quote

from elbysodic.db.repositories.drafts import recent_starts
from elbysodic.services import AppServices, policies
from elbysodic.services.markup import render_post_body, rendered_excerpt
from elbysodic.services.read_models import ForumView, WriterActivation


@dataclass(frozen=True, slots=True)
class Arrival:
    step: int
    eyebrow: str
    title: str
    copy: str
    label: str
    href: str
    aside: str = ""
    alternative: str = ""
    other_href: str = ""
    excerpt: str = ""
    portrait: str = ""


def _resume(services: AppServices, viewer: ForumView) -> Arrival | None:
    """A saved first post takes priority over finding a different opening."""
    repo = services.repo
    cid = viewer.community.id
    faces = {
        face.id: face
        for face in viewer.roster
        if policies.can_story_act_as(viewer.membership, face)
    }
    if not faces:
        return None
    for kind, target, face_id in recent_starts(repo, cid, viewer.membership.id):
        face = faces.get(face_id)
        if not face:
            continue
        try:
            scene = repo.get_thread(cid, target) if kind == "reply" else None
            board = repo.get_board(cid, scene.board_id if scene else target)
        except LookupError:
            continue
        if not policies.can_view_board(viewer.membership, board, viewer.role):
            continue
        if scene and (
            scene.status not in {"open", "active"}
            or scene.visibility == "private"
            or not policies.can_reply(viewer.membership, scene, viewer.role)
        ):
            continue
        if not scene and not policies.can_start_thread(viewer.membership, board, viewer.role):
            continue
        face_slug = quote(face.slug, safe="")
        return Arrival(
            3,
            f"Private draft · {face.name}",
            scene.title if scene else f"Opening in {board.name}",
            "Continue with your saved reply. Only you can see it."
            if scene
            else "Your opening is saved. Review the scene settings before you publish.",
            "Resume draft",
            f"/boards/{board.slug}/threads/{scene.slug}?as={face_slug}#reply-composer"
            if scene
            else f"/boards/{board.slug}/threads/new?as={face_slug}",
            portrait=face.avatar_url or "",
        )
    return None


def arrival(services: AppServices, viewer: ForumView, action: WriterActivation) -> Arrival | None:
    if action.stage == "active_scene":
        return None
    if action.needs_first_face:
        return Arrival(
            1,
            "First character",
            "Your story starts here",
            "Choose who enters the realm first.",
            action.primary_label,
            action.primary_href,
            "Create a character, then find a scene or a writing partner.",
            action.secondary_label,
            action.secondary_href,
        )
    if action.has_application_work:
        submitted = action.stage == "application_submitted"
        revision = action.stage == "application_revision"
        copy = action.summary
        if revision:
            copy = "Read the director's note, edit your character and send the revision back."
        return Arrival(
            2 if submitted or revision else 1,
            "Your application",
            action.headline,
            copy,
            action.primary_label,
            action.primary_href,
            "Review your draft, check its status or read feedback."
            if not submitted and not revision
            else "",
            "Browse the world" if submitted else "Wanted roles",
            "/world" if submitted else "/wanted",
        )
    resume = _resume(services, viewer)
    if resume:
        return resume
    if action.opening_board_id is None and action.opening_thread_id is None:
        return Arrival(
            3,
            "Your first scene",
            action.headline,
            action.summary,
            action.primary_label,
            action.primary_href,
            alternative=action.secondary_label,
            other_href=action.secondary_href,
        )
    face = next(
        (
            f
            for f in viewer.roster
            if f == viewer.current_character and policies.can_story_act_as(viewer.membership, f)
        ),
        None,
    )
    if not face:
        face = next(
            (f for f in viewer.roster if policies.can_story_act_as(viewer.membership, f)), None
        )
    if not face:
        return None
    label = f"{face.name} · Approved"
    if action.opening_board_id is not None:
        return Arrival(
            3,
            label,
            f"Open in {services.repo.get_board(viewer.community.id, action.opening_board_id).name}",
            "Your opening will welcome other writers in this realm.",
            action.primary_label,
            action.primary_href,
            "Give someone a reason to answer. A question, a sound or an unexpected arrival is enough.",
            "Explore places",
            "/locations",
            portrait=face.avatar_url or "",
        )
    cid = viewer.community.id
    repo = services.repo
    if action.opening_thread_id is None:
        return None
    thread = repo.get_thread(cid, action.opening_thread_id)
    board = repo.get_board(cid, thread.board_id)
    if (
        thread.status != "open"
        or thread.visibility == "private"
        or board.is_private
        or thread.is_locked
        or not policies.can_view_board(viewer.membership, board, viewer.role)
    ):
        return None
    try:
        opening = repo.get_post_by_number(cid, thread.id, 1)
    except LookupError:
        return None
    author = repo.get_character(cid, opening.author_character_id)
    excerpt = (
        ""
        if repo.withdrawal_editor(cid, opening.id) is not None
        else rendered_excerpt(render_post_body(opening.body), limit=145)
    )
    return Arrival(
        3,
        label,
        thread.title,
        f"{author.name} opened this scene in {board.name}.",
        action.primary_label,
        action.primary_href,
        "Read the scene first. You join when you post a reply.",
        "Start a scene",
        f"/boards/{board.slug}/threads/new?open=1",
        excerpt,
        face.avatar_url or "",
    )
