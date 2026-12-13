"""Plume renders only the audience's own read model inside existing Chirp routes."""

from __future__ import annotations

import asyncio
import importlib.util
import re
from dataclasses import replace
from pathlib import Path
from urllib.parse import urlencode

from chirp.testing import TestClient

from elbysodic.services import AppServices, create_services
from elbysodic.web import create_app
from elbysodic.web.writer_views import catalog_home, scene_heading


def test_plume_home_and_scene_escape_text_and_keep_rendering_private() -> None:
    services = create_services(path=":memory:")
    home = services.network_home()
    card = home.featured
    assert card
    name = "<em>What & when</em>"
    featured = replace(card, community=replace(card.community, name=name))
    rendered = catalog_home(replace(home, featured=featured, slices=[]))
    assert "&lt;em&gt;What &amp; when&lt;/em&gt;" in rendered
    assert name not in rendered
    assert "What &amp; when" not in catalog_home(home)
    assert catalog_home(replace(home, featured=None)) == ""
    view = services.read_thread("danger-room", "sentinel-drill")
    assert 'href="#reply-body"' in scene_heading(view, has_face=True)
    assert 'href="#reply-body"' not in scene_heading(view, has_face=False)
    assert 'href="#reply-body"' not in scene_heading(replace(view, can_reply=False), has_face=True)


def test_scoped_writer_replies_once_and_returns_to_waiting() -> None:
    async def run() -> None:
        services = create_services(path=":memory:")
        viewer = services.viewer()
        prefix = f"/c/{viewer.community.slug}"
        desk_path = f"{prefix}/desk"
        face = viewer.current_character
        assert face
        async with TestClient(create_app(debug=False, services=services)) as client:
            root = await client.get("/")
            assert 'data-plume="home"' in root.text
            assert 'data-plume="desk"' not in root.text
            assert 'data-plume="continue"' in root.text
            assert 'class="rb-links"' in root.text
            assert 'data-save="/c/' in root.text
            assert "chirpui-" not in root.text
            desk = await client.get(desk_path)
            assert 'data-plume="desk"' in desk.text
            link = re.search(r'class="elbysodic-continue__card" href="([^"]+)"', desk.text)
            assert link
            path, anchor = link.group(1).split("#")
            canonical = f"{prefix}/boards/danger-room/threads/sentinel-drill"
            assert path == f"{canonical}?resume=1"
            assert anchor.startswith("post-")
            reader = await client.get(path)
            assert 'data-plume="scene"' in reader.text
            assert f'id="{anchor}"' in reader.text
            token = re.search(r'name="idempotency_key" value="([^"]+)"', reader.text)
            assert token
            words = "She caught the last train out of town."
            form = urlencode(
                {"idempotency_key": token.group(1), "character_id": face.id, "body": words}
            )
            for _ in range(2):
                response = await client.post(
                    path,
                    body=form.encode(),
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                )
                assert response.status == 302
                assert dict(response.headers)["location"].startswith(
                    f"{canonical}?draft_ack={token.group(1)}#post-"
                )
            scene = services.read_thread("danger-room", "sentinel-drill")
            assert [p.author.id for p in scene.posts if p.post.body == words] == [face.id]
            updated = await client.get(desk_path)
            assert f'href="{path}"' in updated.text
            assert "Waiting on others" in updated.text
            assert "Sentinel drill after midnight needs a reply" not in updated.text
        public = AppServices(services.repo, None)
        async with TestClient(create_app(debug=False, services=public)) as visitor:
            public_home = await visitor.get("/")
            assert 'data-plume="home"' in public_home.text
            assert 'data-plume="desk"' not in public_home.text
            assert words not in public_home.text
            assert 'href="/desk"' not in public_home.text
            assert 'data-plume="desk"' not in (await visitor.get(desk_path)).text

    asyncio.run(run())


def test_kida_gate_checks_calls_into_installed_components(tmp_path: Path) -> None:
    spec = importlib.util.spec_from_file_location(
        "check_views", Path(__file__).resolve().parents[1] / "scripts/kida_check.py"
    )
    assert spec is not None
    assert spec.loader is not None
    checks = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checks)
    page = tmp_path / "page.html"
    app = create_app(debug=False, db_path=":memory:")
    (tmp_path / "_components").mkdir()
    (tmp_path / "_components/ribbon.html").write_text(
        (checks.PAGES_DIR / "_components/ribbon.html").read_text()
    )
    imported = '{% from "_components/ribbon.html" import badge %}'
    page.write_text(imported + '{{ badge("Waiting") }}')
    assert checks.check_pages(tmp_path, app._template_filters) == 0
    page.write_text(imported + '{{ badge("Waiting", misspelled_option=true) }}')
    assert checks.check_pages(tmp_path, app._template_filters) == 1


def test_desk_resume_uses_last_owned_face_and_preserves_manual_choice() -> None:
    async def run() -> None:
        services = create_services(path=":memory:")
        viewer = services.viewer()
        active = viewer.current_character
        assert active
        assert active.name == "Rogue"
        other = next(c for c in viewer.roster if c.name == "Magneto")
        prefix = f"/c/{viewer.community.slug}"
        scene = f"{prefix}/boards/plotting/threads/cerebro-after-hours"
        async with TestClient(create_app(debug=False, services=services)) as client:
            desk = await client.get(f"{prefix}/desk")
            resume = scene + "?resume=1"
            assert f'class="elbysodic-continue__card" href="{resume}"' in desk.text
            reader = await client.get(resume)
            assert f'<option value="{other.id}" selected>' in reader.text
            assert services.viewer().current_character == active
            chosen = await client.get(scene + "?as=magneto")
            assert f'<option value="{other.id}" selected>' in chosen.text
            assert "Reply as Magneto" in chosen.text
            assert services.viewer().current_character == active
            unknown = await client.get(scene + "?as=not-owned")
            assert f'<option value="{active.id}" selected>' in unknown.text
            direct = await client.get(scene)
            assert f'<option value="{active.id}" selected>' in direct.text
            token = re.search(r'name="idempotency_key" value="([^"]+)"', reader.text)
            assert token
            retry = await client.post(
                resume,
                body=urlencode(
                    {"character_id": active.id, "body": "", "idempotency_key": token.group(1)}
                ).encode(),
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            assert f'<option value="{active.id}" selected>' in retry.text

    asyncio.run(run())


def test_all_route_bodies_mount_plume_for_documents_and_fragments() -> None:
    web = Path(__file__).parents[1] / "src/elbysodic/web"
    templates = list((web / "pages").rglob("*page.html"))
    assert templates
    for path in templates:
        template = path.read_text()
        if "{% block page_content %}" in template:
            assert "{% call route_layout(" in template, path


def test_plume_slots_and_character_markup_keep_escape_boundaries() -> None:
    import pytest
    from kida import Markup

    from elbysodic.web.compositions import plume_post, workspace

    services = create_services(path=":memory:")
    viewer = services.viewer()
    slot = Markup("<p>Trusted template</p>")
    rendered = workspace("writing", "desk", "<b>Desk</b>", viewer, slot)
    assert str(slot) in rendered
    assert "&lt;b&gt;Desk&lt;/b&gt;" in rendered
    assert 'href="/studio"' not in rendered
    with pytest.raises(TypeError, match="rendered template slot"):
        workspace("writing", "desk", "Desk", viewer, str(slot))

    view = services.read_thread("danger-room", "sentinel-drill")
    post = view.posts[0]
    author = replace(post.author, name="<i>Rogue</i>")
    marked = replace(
        post,
        author=author,
        profile_traits=("<b>Hero</b>",),
        profile_hook=("plot", "<i>Invitation</i>", "<script>unsafe</script>"),
    )
    result = plume_post(marked, view.board.slug, view.thread.slug)
    assert "&lt;b&gt;Hero&lt;/b&gt;" in result
    assert "&lt;i&gt;Invitation&lt;/i&gt;" in result
    assert "&lt;script&gt;unsafe&lt;/script&gt;" in result
    assert "&lt;i&gt;Rogue&lt;/i&gt;" in result
    assert "<i>Rogue</i>" not in result
    assert str(post.rendered_body) in result
