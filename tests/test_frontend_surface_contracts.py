from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
PAGES = REPO_ROOT / "src/elbysodic/web/pages"
PACK_DOC = REPO_ROOT / "docs/product/front-end-surface-conversion-pack.md"


_IMPORT_STATEMENT = re.compile(r'\{%-?\s*from\s+"([^"]+)"\s+import\s+(.*?)\s*-?%\}')
_EXPECTED_IMPORT = re.compile(r'from\s+"([^"]+)"\s+import\s+(\w+(?:,\s*\w+)*)')


def _contains(text: str, snippet: str) -> bool:
    expected = _EXPECTED_IMPORT.fullmatch(snippet)
    if expected is None:
        return snippet in text
    imported = {
        name.strip()
        for source, names in _IMPORT_STATEMENT.findall(text)
        if source == expected.group(1)
        for name in names.split(",")
    }
    return {name.strip() for name in expected.group(2).split(",")} <= imported


SURFACE_COMPONENT_EXPECTATIONS = {
    "login/page.html": [
        'from "_components/access.html" import product_identity',
        "product_identity()",
        "login_panel(product_identity())",
        "sign_in(brand, caller())",
    ],
    "request-access/page.html": [
        'from "_components/access.html" import access_account_notice, product_identity',
        "access_account_notice(",
        "Request access",
    ],
    "desk/page.html": [
        'from "_components/ui.html" import empty_policy_block, page_section',
        'from "_components/vocabulary.html" import command_action, lane_preview, metric_item, page_pulse',
        "needs_first_face",
    ],
    "applications/page.html": [
        'from "_components/facets.html" import facet_pills',
        'from "_components/ui.html" import empty_policy_block, page_section',
        'from "_components/vocabulary.html" import metric_item',
    ],
    "claims/page.html": [
        'from "_components/ui.html" import empty_policy_block',
        "Claims",
        "reserved",
    ],
    "wanted/page.html": [
        'from "_components/ui.html" import empty_policy_block',
        'from "_components/wanted.html" import wanted_card',
        "Wanted ads",
    ],
    "wanted/{wanted_slug}/page.html": [
        'from "_components/facets.html" import facet_pills',
        'from "_components/wanted.html" import thread_signal, wanted_card',
        "plotting",
    ],
    "notifications/page.html": [
        'from "_components/ui.html" import empty_policy_block',
        'from "_components/vocabulary.html" import metric_item',
        'class="rb-open-title"',
        "Mark all read",
    ],
    "network/page.html": [
        'from "_components/network_catalog.html" import program_card, program_summary',
        'from "_components/vocabulary.html" import metric_item',
        "network_access_posture",
    ],
    "page.html": [
        'from "_components/realm_gateway.html" import realm_gateway_home',
        'from "_components/director_controls.html" import director_action_menu',
        "realm_gateway_home(",
    ],
    "studio/page.html": [
        'from "_components/facets.html" import facet_pills',
        'from "_components/ui.html" import empty_policy_block',
        'from "_components/vocabulary.html" import room_header',
    ],
    "boards/{board_slug}/threads/new/page.html": [
        'from "_components/composer.html" import composer_toolbar, composer_view_toggle',
        "idempotency_key",
        "Start scene",
    ],
    "boards/{board_slug}/threads/{thread_slug}/page.html": [
        'from "_components/composer.html" import composer_toolbar, composer_view_toggle',
        'from "_components/posts.html" import post_frame',
        "reply-character",
    ],
}


@pytest.mark.parametrize(
    ("template_path", "required_snippets"),
    SURFACE_COMPONENT_EXPECTATIONS.items(),
)
def test_high_risk_templates_use_shared_frontend_surface_patterns(
    template_path: str,
    required_snippets: list[str],
) -> None:
    text = (PAGES / template_path).read_text(encoding="utf-8")

    for snippet in required_snippets:
        assert _contains(text, snippet), f"{template_path} is missing {snippet!r}"


def test_frontend_surface_conversion_pack_names_required_audit_profiles() -> None:
    text = PACK_DOC.read_text(encoding="utf-8")

    for required in [
        "Shared Pattern Inventory",
        "CSS And Token Audit",
        "Label And Typography Audit",
        "Accessibility Audit",
        "Browser QA Profiles",
        "Auth/access",
        "Public preview",
        "Account visitor",
        "Writer onboarding",
        "Studio",
        "Public catalog",
    ]:
        assert required in text


def test_access_and_search_surfaces_keep_labelled_controls() -> None:
    expectations = {
        "login/page.html": [
            "<span>Email</span>",
            "<span>Password</span>",
            'autocomplete="username"',
            'autocomplete="current-password"',
        ],
        "request-access/page.html": [
            "<span>Writer email</span>",
            "<span>Writer name</span>",
            "<span>Face concept</span>",
            "<span>Wanted hook or way in</span>",
            "<span>Notes for directors</span>",
            'role="status"',
            'role="alert"',
        ],
        "network/page.html": ['search_box("network", "/network", "Search story fit"'],
        "_layout.html": ['search_box("topbar", "/search"'],
        "search/page.html": ['search_box("scoped", search.action_href'],
        "claims/page.html": ['search_box("claim", "/claims", "Search claims"'],
        "../views/search.plume": [
            'role="search"',
            'for="{{ field_id }}"',
            'id="{{ field_id }}"',
            'aria-label="{{ label }}"',
            'type="search"',
        ],
    }

    for template_path, required_snippets in expectations.items():
        text = (PAGES / template_path).read_text(encoding="utf-8")
        for snippet in required_snippets:
            assert snippet in text, f"{template_path} is missing {snippet!r}"


def test_filter_navigation_uses_ribbon_components() -> None:
    shared_ui = (PAGES / "_components/ui.html").read_text(encoding="utf-8")
    board = (PAGES / "boards/{board_slug}/page.html").read_text(encoding="utf-8")
    world_material = (PAGES / "world/{material_slug}/page.html").read_text(encoding="utf-8")
    writer_queue = (PAGES / "my/threads/page.html").read_text(encoding="utf-8")

    assert "def inline_nav(" not in shared_ui
    assert "def inline_nav_link(" not in shared_ui
    assert _contains(board, 'from "_components/ribbon.html" import filter_group')
    assert "def thread_filter_chip(option)" in board
    assert 'hx-disinherit="hx-select hx-target hx-swap"' in board
    assert _contains(world_material, 'from "_components/ribbon.html" import chip, chip_group')
    assert _contains(
        writer_queue, 'from "_components/ribbon.html" import filter_chip, filter_group'
    )


def test_metadata_hints_use_the_ribbon_tooltip() -> None:
    shared_ui = (PAGES / "_components/ui.html").read_text(encoding="utf-8")
    boards = (PAGES / "_components/boards.html").read_text(encoding="utf-8")

    for text in (shared_ui, boards):
        assert _contains(text, 'from "_components/ribbon.html" import tooltip')
        assert "{% call tooltip(" in text

    assert "{% def meta_hint(" not in shared_ui
    assert all(
        "meta_hint" not in path.read_text(encoding="utf-8") for path in PAGES.rglob("*.html")
    )


def test_compact_counts_use_the_owned_icon_counter() -> None:
    migrated_templates = (
        "_components/boards.html",
        "_components/thread_summary.html",
        "discover/page.html",
        "world/{material_slug}/page.html",
    )

    for template_path in migrated_templates:
        text = (PAGES / template_path).read_text(encoding="utf-8")
        assert 'from "_components/icons.html" import' in text
        assert "icon_counter(" in text
        assert "inline_counter(" not in text
        assert not _contains(text, 'from "_components/ui.html" import counter')
        assert "{{ counter(" not in text

    shared_ui = (PAGES / "_components/ui.html").read_text(encoding="utf-8")
    assert "{% def counter(" not in shared_ui

    theme = (REPO_ROOT / "src/elbysodic/web/static/elbysodic-theme").glob("*.css")
    assert all(".elbysodic-counter" not in path.read_text(encoding="utf-8") for path in theme)
