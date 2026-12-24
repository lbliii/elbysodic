"""Wanted hooks board."""

from __future__ import annotations

from chirp.errors import HTTPError
from chirp.http.request import Request
from chirp.templating.returns import Page

from elbysodic.web.state import get_services
from elbysodic.web.tenant import request_tenant_slug


def get(request: Request) -> Page:
    tenant_slug = request_tenant_slug(request)
    try:
        services = get_services(request)
        viewer = services.viewer()
        board = services.wanted_ads()
        community = viewer.community
    except LookupError, PermissionError:
        if tenant_slug is None:
            raise
        services = get_services()
        viewer = None
        try:
            board = services.public_wanted_ads(tenant_slug)
            community = services.public_studio_program(tenant_slug).community
        except LookupError as exc:
            raise HTTPError(status=404, detail=str(exc)) from exc
    portraits = []
    used: set[str] = set()
    for ad in board.open_ads:
        candidates = [*ad.related_characters, ad.creator_character]
        images = (face.poster_url or face.avatar_url for face in candidates if face)
        image = next((url for url in images if url and url not in used), "")
        if (
            not image
            and community.world_hero_image_url
            and community.world_hero_image_url not in used
        ):
            image = community.world_hero_image_url
        portraits.append(image)
        used.add(image)
    return Page.mounted(
        "wanted/page.html",
        current_path=request.url,
        viewer=viewer,
        account_visitor=(
            None
            if viewer is not None
            else services.account_visitor(request, current_community=community)
        ),
        community=community,
        board=board,
        portraits=portraits,
        show_community_shell=viewer is not None,
    )
