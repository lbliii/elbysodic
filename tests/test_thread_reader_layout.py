from __future__ import annotations

import asyncio

from chirp.testing import TestClient

from elbysodic.services import AppServices, create_services
from elbysodic.web import create_app


def _remove_first_author_poster(services: AppServices) -> str:
    thread = services.read_thread("danger-room", "sentinel-drill")
    author = thread.posts[0].author
    services.repo.update_character(
        services.seed.community.id,
        author.id,
        slug=author.slug,
        name=author.name,
        avatar_url=author.avatar_url,
        poster_url=None,
        poster_alt="",
        tagline=author.tagline,
        accent_color=author.accent_color,
        summary=author.summary,
        post_profile_variant=author.post_profile_variant,
        post_accent_style=author.post_accent_style,
        post_border_style=author.post_border_style,
        post_title_style=author.post_title_style,
        post_density=author.post_density,
    )
    return author.name


def test_member_thread_reader_uses_one_path_and_compact_missing_art_context() -> None:
    async def run() -> None:
        services = create_services(path=":memory:")
        _remove_first_author_poster(services)
        author = services.read_thread("danger-room", "sentinel-drill").posts[0].author
        active_face = services.seed.default_character
        assert active_face is not None
        app = create_app(debug=False, services=services)

        async with TestClient(app) as client:
            page = await client.get("/boards/danger-room/threads/sentinel-drill")

        assert page.status == 200
        assert page.text.count('class="elbysodic-place-toolbar__breadcrumbs"') == 1
        assert "eb-breadcrumbs" in page.text
        assert 'class="elbysodic-scene-reader-breadcrumbs elbysodic-visually-hidden"' in page.text
        assert 'aria-label="Scene breadcrumbs" aria-hidden="true" inert' in page.text
        assert 'aria-labelledby="scene-title"' in page.text
        assert page.text.index('id="scene-title"') < page.text.index('id="post-1"')
        assert 'class="elbysodic-post__poster-media elbysodic-character-poster--' in page.text
        assert (
            f'<img src="{author.avatar_url}" alt="{author.poster_alt or author.name}">' in page.text
        )
        assert "elbysodic-scene-context-drawer" in page.text
        assert f'<option value="{active_face.id}" selected>' in page.text

    asyncio.run(run())


def test_public_thread_preview_keeps_its_boundary_and_reading_order() -> None:
    async def run() -> None:
        services = create_services(path=":memory:")
        first_author_name = _remove_first_author_poster(services)
        author = services.read_thread("danger-room", "sentinel-drill").posts[0].author
        community = services.seed.community
        services.repo.update_community_launch_status(community.id, "public-preview")
        public_app = create_app(debug=False, services=AppServices(services.repo, None))

        async with TestClient(public_app) as client:
            page = await client.get(
                f"/c/{community.slug}/boards/danger-room/threads/sentinel-drill"
            )

        assert page.status == 200
        assert "Public scene preview" in page.text
        assert "data-view-switch" in page.text
        assert "Scene timeline" in page.text
        assert "Moonlight skirmish" not in page.text
        assert "Elsewhere in the realm" not in page.text
        assert 'href="?profile=rogue&amp;from=post-1"' in page.text
        assert f'href="/c/{community.slug}/characters/rogue"' not in page.text
        assert 'href="/characters/rogue"' not in page.text
        assert "/members/" not in page.text
        assert "Open plot hook" not in page.text
        assert 'aria-labelledby="public-preview-posts"' in page.text
        assert page.text.index('aria-labelledby="public-preview-posts"') < page.text.index(
            'id="post-1"'
        )
        assert f'<img src="{author.avatar_url}" alt="{first_author_name}">' in page.text
        assert "Request access" in page.text
        assert "realm-only posts and participate with a face of your own" in page.text
        assert 'id="reply-composer"' not in page.text
        assert "Scene context" not in page.text

    asyncio.run(run())


def test_member_profile_notes_only_include_open_hooks_in_this_realm() -> None:
    services = create_services(path=":memory:")
    scene = services.read_thread("danger-room", "sentinel-drill")
    author = scene.posts[0].author
    community = services.seed.community
    assert scene.posts[0].profile_traits
    assert services.repo.scene_hook_previews(-1, [author.id]) == {}
    services.repo.create_character_plot_hook(
        community.id,
        author.membership_id,
        author.id,
        "hidden-story",
        "Hidden story",
        status="archived",
    )
    assert services.repo.scene_hook_previews(community.id, [author.id]) == {}
    services.repo.create_character_plot_hook(
        community.id,
        author.membership_id,
        author.id,
        "open-story",
        "Open story",
        summary="A familiar face.",
    )
    previews = services.repo.scene_hook_previews(community.id, [author.id])
    assert author.id in previews
    assert previews[author.id][0] != "hidden-story"
    assert scene.posts[0].profile_hook is None
    assert (
        services.read_thread("danger-room", "sentinel-drill").posts[0].profile_hook
        == previews[author.id]
    )
    assert services.repo.scene_hook_previews(community.id, []) == {}


def test_snapshot_tracks_the_character_not_the_last_writer_or_a_private_room() -> None:
    services = create_services(path=":memory:")
    realm = services.seed.community.id
    scene = services.read_thread("danger-room", "sentinel-drill")
    rogue, charles = scene.posts[0].author, scene.posts[1].author
    repo = services.repo
    board = scene.board
    recent = repo.create_thread(realm, board.id, rogue.id, "rain", "Rain")
    repo.create_post(realm, recent.id, rogue.id, "A drop of rain.")
    repo.create_post(realm, recent.id, rogue.id, "Rogue **steps** outside.\n\nIt rains.")
    repo.create_post(realm, recent.id, charles.id, "Charles stays in.")
    private = repo.create_thread(
        realm, board.id, rogue.id, "hidden", "Private encounter", visibility="private"
    )
    repo.create_post(realm, private.id, rogue.id, "Only the cast can see this.")
    repo.create_post(realm, scene.thread.id, rogue.id, "Rogue returns.")
    updated = services.read_thread("danger-room", "sentinel-drill")
    first, second, last = updated.posts
    assert first.scene_posts == last.scene_posts == (1, 3)
    assert first.recent_scenes == last.recent_scenes
    assert len(first.recent_scenes) == 2
    beat = first.recent_scenes[0]
    assert beat.thread_slug == "rain"
    assert beat.post_number == 2
    assert beat.excerpt == "Rogue steps outside. It rains."
    assert second.recent_scenes[0].excerpt == "Charles stays in."
    assert all(b.thread_slug not in {"hidden", "sentinel-drill"} for b in first.recent_scenes)
