"""Typed Plume fragments in the existing Chirp shell. Only cache compiled layouts."""

from __future__ import annotations

from functools import cache
from pathlib import Path
from typing import Literal

from kida import Markup
from plume import Page

from elbysodic.services.read_models import NetworkHomeView, PublicCatalogCard, ThreadView

_VIEWS = Path(__file__).parent / "views"


@cache
def _layout(name: Literal["home", "desk", "scene"]) -> Page:
    return Page.load(_VIEWS / f"{name}.plume")


def _card(program: PublicCatalogCard) -> dict[str, object]:
    community = program.community
    return {
        "name": community.name,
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
    pitch = featured.discovery_profile.catalog_pitch if featured.discovery_profile else ""
    story = featured.current_event or featured.premise
    if not pitch and story:
        pitch = story.material.summary
    if featured.open_wanted_count:
        label, url = "Open calls", f"{featured.entry_href}/wanted"
    elif featured.current_event:
        label, url = "Read chapter", featured.current_event_href
    else:
        label, url = "Premise", featured.premise_href
    return Markup(
        _layout("home").render(
            {
                "featured": _card(featured),
                "pitch": pitch or "",
                "secondary": label,
                "destination": url or "",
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


def writing_queue(scenes: list[dict[str, str | None]], focus: str, action: str, url: str) -> Markup:
    return Markup(
        _layout("desk").render(
            {
                "scenes": scenes,
                "focus": focus,
                "action": action,
                "url": url,
            }
        )
    )


def scene_heading(view: ThreadView, *, has_face: bool) -> Markup:
    return Markup(
        _layout("scene").render(
            {
                "name": view.thread.title,
                "summary": view.thread.summary or "",
                "can_reply": view.can_reply and has_face,
            }
        )
    )
