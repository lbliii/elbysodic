"""Brief, read-only projections of the viewer's authorized page data."""

from textwrap import shorten

from chirp.http.request import Request
from chirp.http.response import JSONResponse
from chirp.templating.returns import Page

from elbysodic.services.read_models import (
    BoardPage,
    CharacterPlotHookDetail,
    CharacterProfile,
    FacetTag,
    MaterialDetail,
    WantedAdDetail,
)


def _card(
    kind: str,
    title: str,
    summary: str,
    facets: list[FacetTag],
    *,
    image: str | None = None,
    subtitle: str = "",
    note: str = "",
) -> JSONResponse:
    return JSONResponse.from_value(
        {
            "kind": kind,
            "title": title,
            "subtitle": subtitle,
            "summary": shorten(summary or "", width=440, placeholder="…"),
            "traits": [tag.label for tag in facets[:5]],
            "image": image,
            "note": shorten(note, width=180, placeholder="…"),
        },
        headers={"Cache-Control": "private, no-store"},
    )


def board_reference(page: BoardPage) -> JSONResponse:
    board = page.board
    return _card(
        "Location" if page.is_location_board else "Board",
        board.name,
        board.description,
        page.board_facets,
        image=board.image_url,
        subtitle=board.tagline,
        note="Places · " + " · ".join(child.board.name for child in page.subboards[:3])
        if page.subboards
        else "",
    )


def reference_response(request: Request, page: Page) -> Page | JSONResponse:
    """Keep route access checks, guest redactions and full-page fallbacks intact."""
    if request.query.get("view") != "reference":
        return page
    ctx = page.context
    if isinstance(profile := ctx.get("profile"), CharacterProfile):
        character = profile.character
        opening = next(
            (item.plot_hook for item in profile.plot_hooks if item.plot_hook.status == "open"), None
        )
        return _card(
            "Character",
            character.name,
            character.summary,
            profile.facets,
            image=character.poster_url or character.avatar_url,
            subtitle=character.tagline,
            note=f"Open plot · {opening.title}" if opening else "",
        )
    if isinstance(detail := ctx.get("material"), MaterialDetail):
        return _card(
            detail.type_label, detail.display_title, detail.material.summary, detail.facets
        )
    if isinstance(hook := ctx.get("hook"), CharacterPlotHookDetail):
        return _card(
            "Plot hook",
            hook.plot_hook.title,
            hook.plot_hook.summary,
            hook.facets,
            subtitle=f"{hook.character.name} · {hook.hook_type_label} · {hook.plot_hook.status}",
        )
    if isinstance(wanted := ctx.get("wanted"), WantedAdDetail):
        return _card(
            "Wanted",
            wanted.wanted_ad.title,
            wanted.wanted_ad.summary,
            wanted.facets,
            subtitle=f"{wanted.type_label} · {wanted.wanted_ad.status}",
        )
    return JSONResponse.from_value(
        {"error": "Unavailable"}, status=404, headers={"Cache-Control": "private, no-store"}
    )
