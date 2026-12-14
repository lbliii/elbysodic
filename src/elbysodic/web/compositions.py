"""Plume compositions shared by full documents and Chirp page fragments."""

from __future__ import annotations

from collections.abc import Sequence

from kida import Markup

from elbysodic.domain.models import Board, Community
from elbysodic.services.operations import OperationsCard
from elbysodic.services.read_models import DirectorStudio, ForumView, PostView
from elbysodic.web.writer_views import _layout

# Only trusted app template slots can provide the rendered fragment. Ordinary strings
# (including all editable titles and names) still take Plume's normal escape path.
_ROOMS = {
    "studio": (
        ("Today", "/studio", "studio"),
        ("Boards", "/studio/structure", "boards"),
        ("Appearance", "/studio/appearance", "appearance"),
        ("Content", "/studio/content", "materials"),
        ("Application setup", "/studio/intake", "intake"),
        ("Public listing", "/studio/discovery", "discovery"),
        ("Launch", "/studio/launch", "launch"),
    ),
    "writing": (
        ("Desk", "/desk", "desk"),
        ("My scenes", "/my/threads", "queue"),
        ("Notifications", "/notifications", "inbox"),
        ("Plotting", "/plotting", "plotting"),
    ),
    "cast": (
        ("Roster", "/characters", "roster"),
        ("Applications", "/applications", "applications"),
        ("Claims", "/claims", "claims"),
        ("Wanted ads", "/wanted", "wanted"),
        ("Casting", "/casting", "casting"),
    ),
    "realm": (
        ("Locations", "/locations", "locations"),
        ("Guidebook", "/world", "guidebook"),
        ("Community", "/community", "community"),
        ("Writers", "/members", "members"),
        ("Plot hooks", "/discover", "discovery"),
    ),
}


def workspace(
    section: str, room: str, title: str, viewer: ForumView | None, content: str
) -> Markup:
    """Render a route from explicit presentation data and an escaped Kida slot."""
    if not isinstance(content, Markup):
        raise TypeError("Expected a rendered template slot")
    links = _ROOMS.get(section, ()) if viewer else ()
    return Markup(
        _layout("workspace").render(
            {
                "section": section,
                "room": room,
                "title": title,
                "realm": viewer.community.name if viewer else "",
                "destinations": [
                    {"title": label, "href": href, "icon": icon, "current": href == f"/{room}"}
                    for label, href, icon in links
                ],
                "content": content,
            }
        )
    )


def studio_header(viewer: ForumView, studio: DirectorStudio, heading: str, room: str) -> Markup:
    realm = viewer.community
    return Markup(
        _layout("studio").render(
            {
                "name": realm.name,
                "slug": realm.slug,
                "image": realm.world_hero_image_url or "",
                "heading": heading,
                "room": room,
                "manage": studio.can_manage,
                "materials": studio.material_count,
                "locations": studio.location_count,
                "hooks": studio.open_wanted_count,
            }
        )
    )


def studio_tasks(cards: Sequence[OperationsCard]) -> Markup:
    return Markup(
        _layout("tasks").render(
            {
                "tasks": [
                    {
                        "title": card.title,
                        "kicker": card.kicker,
                        "summary": card.summary,
                        "count": card.count,
                        "href": card.href,
                        "cta": card.cta,
                        "variant": card.variant,
                        "items": list(card.items),
                    }
                    for card in cards
                ]
            }
        )
    )


def sign_in(brand: Markup, form: Markup) -> Markup:
    return Markup(_layout("login").render({"brand": brand, "form": form}))


def composer_controls(toggle: bool, field_id: str) -> Markup:
    return Markup(_layout("composer").render({"toggle": toggle, "field_id": field_id}))


def panel_switch(label: str, first: str = "Post", second: str = "Snapshot") -> Markup:
    """Two local views. The enclosing group supplies the matching panels."""
    return Markup(
        _layout("panel_switch").render({"label": label, "first": first, "second": second})
    )


def plume_post(item: PostView, board: str, thread: str, member_id: int | None = None) -> Markup:
    """Pass through sanitized body markup while escaping each plain text field."""
    return Markup(
        _layout("post").render(
            {
                "board": board,
                "thread": thread,
                "switch": panel_switch(f"{item.author.name}, post {item.post.post_number}"),
                "recent": [
                    {
                        "href": f"/boards/{beat.board_slug}/threads/{beat.thread_slug}#post-{beat.post_number}",
                        "title": beat.title,
                        "excerpt": beat.excerpt,
                        "location": beat.location,
                        "posted": beat.posted_at,
                        "when": beat.when,
                    }
                    for beat in item.recent_scenes
                ],
                "here": len(item.scene_posts) or 1,
                "last_here": item.scene_posts[-1] if item.scene_posts else item.post.post_number,
                "slug": item.author.slug or "",
                "name": item.author.name or "",
                "poster_url": item.author.poster_url or "",
                "avatar_url": item.author.avatar_url or "",
                "poster_alt": item.author.poster_alt or "",
                "tagline": item.author.tagline or "",
                "summary": item.author.summary or "",
                "post_profile_variant": item.author.post_profile_variant or "",
                "post_accent_style": item.author.post_accent_style or "",
                "post_border_style": item.author.post_border_style or "",
                "post_title_style": item.author.post_title_style or "",
                "post_density": item.author.post_density or "",
                "username": item.author_membership.username or "",
                "traits": [{"name": name} for name in item.profile_traits],
                "hook_slug": item.profile_hook[0] if item.profile_hook else "",
                "hook_title": item.profile_hook[1] if item.profile_hook else "",
                "hook_summary": item.profile_hook[2] if item.profile_hook else "",
                "id": item.post.id,
                "created_at": item.post.created_at or "",
                "post_number": item.post.post_number,
                "author_accent_color": item.author_accent_color or "",
                "anchor": item.anchor or "",
                "created_at_label": item.created_at_label or "",
                "created_at_relative_label": item.created_at_relative_label or "",
                "is_edited": item.is_edited,
                "can_edit": item.can_edit,
                "can_report": member_id is not None and member_id != item.post.author_membership_id,
                "updated_at_label": item.updated_at_label or "",
                "updated_at_relative_label": item.updated_at_relative_label or "",
                "rendered_body": item.rendered_body or "",
            }
        )
    )


def place_header(
    viewer: ForumView,
    board: Board,
    parent: Board | None,
    location: bool,
    community: bool,
    relevant: bool,
    classes: str,
    stats: Markup,
    facets: Markup,
) -> Markup:
    eyebrow = (
        parent.name
        if parent
        else "Location hub"
        if location
        else "Community board"
        if community
        else "Board"
    )
    image = (
        board.image_url
        or (parent.image_url if parent and parent.image_treatment != "text" else "")
        or viewer.community.world_hero_image_url
    )
    return Markup(
        _layout("board").render(
            {
                "image": (image or "") if board.image_treatment != "text" else "",
                "alt": board.image_alt if board.image_url else "",
                "classes": classes.strip(),
                "eyebrow": eyebrow,
                "name": board.name,
                "tagline": board.tagline,
                "description": board.description,
                "relevant": bool(relevant and viewer.current_character),
                "is_location_board": location,
                "stats": stats,
                "facets": facets,
            }
        )
    )


def guide_header(
    community: Community, eyebrow: str, title: str, summary: str, stats: dict[str, int]
) -> Markup:
    return Markup(
        _layout("guide").render(
            {
                "image": community.world_hero_image_url or "",
                "alt": community.world_hero_image_alt or "",
                "eyebrow": eyebrow,
                "title": title,
                "summary": summary,
                "stats": [{"label": key, "value": value} for key, value in stats.items()],
            }
        )
    )


def search_box(
    kind: str, action: str, label: str, query: str, hint: str, status: str = "", clear: bool = False
) -> Markup:
    """Render the same GET control with a stable label and ID in each scope."""
    fields = {
        "topbar": "elbysodic-topbar-search-input",
        "scoped": "scoped-search-input",
        "network": "network-search",
        "claim": "claim-search",
    }
    return Markup(
        _layout("search").render(
            {
                "kind": kind,
                "action": action,
                "field_id": fields[kind],
                "label": label,
                "query": query or "",
                "hint": hint,
                "status": status or "",
                "clear": bool(clear),
            }
        )
    )
