"""Typed Plume views for Elbysodic. Only cache compiled layouts."""

from __future__ import annotations

from dataclasses import asdict
from functools import cache
from pathlib import Path
from typing import Literal

from kida import Markup
from plume import Page

from elbysodic.services.first_scene import Arrival
from elbysodic.services.markup import rendered_excerpt
from elbysodic.services.read_models import (
    ForumView,
    NetworkEmptyState,
    NetworkHomeView,
    PublicCatalogCard,
    PublicSceneFace,
    PublicScenePreview,
    RealmGatewayView,
    ThreadObligationItem,
    ThreadView,
)
from elbysodic.web.navigation import can_view_studio

_VIEWS = Path(__file__).parent / "views"


@cache
def _layout(
    name: Literal[
        "home",
        "desk",
        "first_scene",
        "scene",
        "public_character",
        "navigation",
        "preview",
        "opening",
        "search",
        "realm",
        "workspace",
        "studio",
        "tasks",
        "post",
        "panel_switch",
        "login",
        "composer",
        "board",
        "guide",
    ],
) -> Page:
    return Page.load(_VIEWS / f"{name}.plume")


def _card(program: PublicCatalogCard) -> dict[str, object]:
    community = program.community
    story = program.current_event or program.premise
    return {
        "name": community.name,
        "traits": [tag.label for tag in program.discovery_tags[:3]],
        "pitch": (program.discovery_profile.catalog_pitch if program.discovery_profile else "")
        or (story.material.summary if story else ""),
        "url": program.entry_href,
        "image": community.world_hero_image_url,
        "alt": community.world_hero_image_alt,
        "monogram": program.monogram,
        "wanted": program.open_wanted_count,
        "faces": program.roster_count,
        "accent": program.theme_preview.accent,
    }


def catalog_home(home: NetworkHomeView) -> Markup:
    """The public catalog accepts no viewer or membership-specific input."""
    featured = home.featured
    if not featured:
        return Markup("")
    showcases = {featured.community.id: featured}
    for shelf in home.slices:
        for program in shelf.programs:
            if program.community.world_hero_image_url and len(showcases) < 4:
                showcases.setdefault(program.community.id, program)
    return Markup(
        _layout("home").render(
            {
                "showcases": [_card(card) for card in showcases.values()],
                "shelves": [
                    {
                        "title": shelf.title,
                        "url": shelf.href,
                        "realms": [_card(program) for program in shelf.programs],
                    }
                    for shelf in home.slices
                    if shelf.programs
                ],
            }
        )
    )


def realm_opening(gateway: RealmGatewayView, member: bool) -> Markup:
    """Keep profile routes inside the membership boundary."""
    community = gateway.program.community
    frame = gateway.story_frame
    hero = gateway.hero
    return Markup(
        _layout("realm").render(
            {
                "realm": {
                    "title": hero.title,
                    "lead": hero.lead,
                    "fit": " · ".join(
                        filter(
                            None, (frame.audience_label, frame.rating_label, frame.cadence_label)
                        )
                    )
                    if member
                    else frame.fit_summary,
                    "chapter": gateway.atmosphere.title,
                    "intro": gateway.atmosphere.copy,
                    "expectation": frame.writing_expectation,
                    "opening": hero.first_face_path,
                    "image": community.world_hero_image_url,
                    "alt": community.world_hero_image_alt or "",
                    "initials": gateway.program.monogram,
                    "focus": community.world_hero_focal_point or "center",
                    "mark": community.community_mark_url,
                    "places": frame.places_signal,
                    "cast": frame.cast_signal,
                    "wanted": frame.wanted_pressure,
                },
                "actions": [
                    {"label": a.label, "href": a.href}
                    for a in (hero.primary_action, hero.secondary_action)
                    if a
                ],
                "roles": [
                    {
                        "name": role.character.name,
                        "href": role.href if member else "",
                        "image": role.character.poster_url or role.character.avatar_url,
                        "summary": role.summary,
                    }
                    for role in gateway.cast_members
                ],
            }
        )
    )


def thread_href(item: ThreadObligationItem, *, include_jump: bool = True) -> str:
    anchor = f"#{item.jump_post.anchor}" if include_jump and item.jump_post else ""
    resume = "?resume=1" if item.last_own_post else ""
    return f"/boards/{item.board.slug}/threads/{item.thread.slug}{resume}{anchor}"


def first_scene(card: Arrival | None, *, realm: str = "") -> Markup:
    if card is None:
        return Markup("")
    data = asdict(card)
    if realm:
        for field in ("href", "other_href"):
            if data[field]:
                data[field] = f"/c/{realm}" + data[field]
    return Markup(_layout("first_scene").render({"card": data}))


def writing_queue(
    viewer: ForumView, items: list[ThreadObligationItem], *, home: bool = False
) -> Markup:
    if not items:
        return Markup("")
    boards = {entry.board.id: entry.board for entry in viewer.navigation_boards}
    scenes = []
    used_art: set[str] = set()
    for item in items:
        author = item.last_own_post.author if item.last_own_post else None
        parent = boards.get(item.board.parent_board_id or -1)
        backdrop = (
            item.board.image_url
            or (parent.image_url if parent else "")
            or viewer.community.world_hero_image_url
        )
        if author and (not backdrop or backdrop in used_art):
            backdrop = author.poster_url or author.avatar_url or backdrop
        if backdrop:
            used_art.add(backdrop)
        scenes.append(
            {
                "name": item.thread.title,
                "board": item.board.name,
                "href": (f"/c/{viewer.community.slug}" if home else "")
                + thread_href(item, include_jump=item.needs_reply),
                "face": author.name if author else "",
                "portrait": author.avatar_url if author else None,
                "art": backdrop,
                "state": "Needs reply" if item.needs_reply else "Waiting on others",
                "time": item.latest_post.created_at_relative_label if item.latest_post else "",
                "summary": (
                    f"{item.latest_post.author.name} · {item.latest_post.snippet}"
                    if item.needs_reply and item.latest_post
                    else item.thread.summary
                    or (item.latest_post.snippet if item.latest_post else "")
                ),
                "unread": item.is_unread,
                "count": item.episode.post_count,
            }
        )
    return Markup(
        _layout("desk").render({"scenes": scenes, "home": home, "realm": viewer.community.name})
    )


def catalog_opening(state: NetworkEmptyState, *, anonymous: bool) -> Markup:
    return Markup(
        _layout("opening").render(
            {
                "kicker": state.kicker,
                "heading": state.title,
                "summary": state.summary,
                "anonymous": anonymous,
            }
        )
    )


def public_character(preview: PublicScenePreview, face: PublicSceneFace, scene_path: str) -> Markup:
    """Use only the already-authorized preview, even for direct links."""
    return Markup(
        _layout("public_character").render(
            {
                "name": face.name,
                "portrait": face.poster_url or face.avatar_url or "",
                "alt": face.poster_alt or face.name,
                "tagline": face.tagline,
                "realm": preview.community.name,
                "scene": preview.thread_title,
                "setting": " · ".join(filter(None, (preview.location, preview.timeline))),
                "appearances": [
                    {
                        "number": item.post_number,
                        "href": f"{scene_path}#{item.anchor}",
                        "excerpt": rendered_excerpt(item.rendered_body),
                    }
                    for item in preview.posts
                    if item.author.slug == face.slug
                ],
            }
        )
    )


def sample_preview() -> Markup:
    return Markup(_layout("preview").render({}))


def scene_heading(view: ThreadView, *, has_face: bool, reply_name: str = "") -> Markup:
    return Markup(
        _layout("scene").render(
            {
                "name": view.thread.title,
                "summary": view.thread.summary or "",
                "can_reply": view.can_reply and has_face,
                "reply_name": reply_name,
            }
        )
    )


def ribbon_navigation(path: str, viewer: ForumView | None, realm: bool, unread: int) -> Markup:
    return Markup(
        _layout("navigation").render(
            {
                "path": path,
                "member": bool(viewer),
                "staff": realm and can_view_studio(viewer),
                "realm": realm,
                "unread": unread,
            }
        )
    )
