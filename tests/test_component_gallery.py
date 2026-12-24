"""Keep the static gallery tied to app sources and free of session state."""

import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src/elbysodic/web"
GALLERY = WEB / "static/gallery"


def test_gallery_source_coverage() -> None:
    bundle = json.loads((GALLERY / "fixtures.json").read_text())
    catalog = (GALLERY / "catalog.js").read_text()
    modules = [*(WEB / "views").glob("*.plume"), *(WEB / "pages/_components").glob("*.html")]
    assert set(bundle["api"]) == {p.name for p in modules}
    for p in modules:
        assert p.name in catalog
        if p.suffix == ".html":
            for name in re.findall(r"{%\s*def\s+(\w+)", p.read_text()):
                assert any(s.startswith(name + "(") for s in bundle["api"][p.name])
    assert bundle["icons"] == re.findall(
        'id="elbysodic-icon-([^"]+)"', (WEB / "static/icons/sidebar.svg").read_text()
    )
    digest = hashlib.sha256()
    for directory in ("views", "pages"):
        for path in sorted((WEB / directory).rglob("*")):
            if path.suffix in {".plume", ".html"}:
                digest.update(path.read_bytes())
    digest.update((ROOT / "scripts/component_gallery.py").read_bytes())
    digest.update((WEB / "static/icons/sidebar.svg").read_bytes())
    assert digest.hexdigest() == bundle["source"], "Refresh with scripts/component_gallery.py"


def test_demo_fragments_are_inert_and_role_specific() -> None:
    examples = json.loads((GALLERY / "fixtures.json").read_text())["fragments"]
    for key, html in examples.items():
        if key == "config":
            assert set(html) == {"selectedCharacterId", "characters"}
            continue
        assert not re.search(
            r"csrf|nonce=|idempotency|draft_token|@example\.|/invite/|<script|<iframe"
            r'|type="hidden"| action=| formaction=| hx-| on\w+=|https?://(?!www.w3.org)',
            html,
            re.I,
        ), key
    for role in ("guest", "outside"):
        assert "rb-edit-post" not in examples[role]
        assert "Thread moderation" not in examples[role]
    assert "rb-report-post" not in examples["guest"]
    assert "rb-report-post" in examples["outside"]
    assert "rb-edit-post" in examples["post"]
    assert "Thread moderation" in examples["moderation"]
    assert "Borrowed memories" not in examples["guest"]
    assert "Borrowed memories" in examples["post"]
    assert re.search(r'<input[^>]*type="password"[^>]*disabled', examples["login"])
    assert "form-action &#39;none&#39;" in (GALLERY / "gallery.js").read_text()


def test_actions_and_character_chips_use_shared_primitives() -> None:
    templates = [*(WEB / "views").glob("*.plume"), *(WEB / "pages").rglob("*.html")]
    for path in templates:
        source = path.read_text()
        assert not re.search(r"\b(?:elbysodic-btn|rb-primary|rb-secondary)\b", source), path
        if path.name != "character_picker.html":
            assert 'class="elbysodic-character-chip"' not in source, path
    for name in ("wanted", "plot_hooks"):
        assert "call story_row(" in (WEB / f"pages/_components/{name}.html").read_text()
    assert "call story_row(" in (WEB / "pages/world/page.html").read_text()
