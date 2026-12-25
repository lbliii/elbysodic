from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest

from elbysodic.services.themes import _contrast_ratio, _mode_variables

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts/check_theme_css.py"
SPEC = importlib.util.spec_from_file_location("check_theme_css", SCRIPT_PATH)
assert SPEC is not None
check_theme_css = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(check_theme_css)


def test_theme_css_manifest_and_owner_ledgers_are_valid() -> None:
    assert check_theme_css.validate_theme_css() == []


def test_retired_class_gate_reports_template_and_line(tmp_path: Path) -> None:
    template = tmp_path / "sample.html"
    template.write_text(
        '<span class="chirpui-visually-hidden">Scene label</span>\n',
        encoding="utf-8",
    )
    plume = tmp_path / "sample.plume"
    plume.write_text('<a class="chirpui-btn">Go</a>\n', encoding="utf-8")

    errors = check_theme_css.retired_class_errors(tmp_path)

    assert errors == [
        f"{template}:1 uses retired class chirpui-visually-hidden",
        f"{plume}:1 uses retired class chirpui-btn",
    ]


def test_app_owned_accessibility_utilities_preserve_behavior() -> None:
    css = (check_theme_css.THEME_DIR / "15-app-utilities.css").read_text(encoding="utf-8")

    assert ".elbysodic-visually-hidden" in css
    for declaration in (
        "clip: rect(0, 0, 0, 0);",
        "height: 1px;",
        "overflow: clip;",
        "position: absolute;",
        "white-space: nowrap;",
        "width: 1px;",
    ):
        assert declaration in css
    assert ".elbysodic-text-muted" in css
    assert "color: var(--eb-text-muted);" in css


def test_cluster_alignment_modifiers_have_owned_layout_rules() -> None:
    theme_css = "\n".join(
        path.read_text(encoding="utf-8") for path in sorted(check_theme_css.THEME_DIR.glob("*.css"))
    )
    assert re.search(
        r"\.elbysodic-cluster--between\s*\{[^}]*justify-content:\s*space-between",
        theme_css,
        re.DOTALL,
    )
    assert re.search(
        r"\.elbysodic-cluster--end\s*\{[^}]*justify-content:\s*flex-end",
        theme_css,
        re.DOTALL,
    )
    assert re.search(
        r"\.elbysodic-cluster--sm\s*\{[^}]*gap:\s*var\(--elbysodic-space-sm\)",
        theme_css,
        re.DOTALL,
    )

    pages_root = Path(__file__).resolve().parents[1] / "src/elbysodic/web/pages"
    modifiers = {
        modifier
        for path in pages_root.rglob("*.html")
        for modifier in re.findall(
            r"elbysodic-cluster--([a-z-]+)",
            path.read_text(encoding="utf-8"),
        )
    }
    assert modifiers <= {"between", "end", "sm"}


def test_director_hero_stacks_before_shell_columns_cramp_it() -> None:
    css = (check_theme_css.THEME_DIR / "60-studio.css").read_text(encoding="utf-8")

    tablet_rules = re.search(r"@media \(max-width: 64rem\)\s*\{(?P<body>.*?)\n\}", css, re.DOTALL)

    assert tablet_rules is not None
    assert re.search(
        r"\.elbysodic-director-hero\s*\{[^}]*grid-template-columns:\s*1fr",
        tablet_rules.group("body"),
        re.DOTALL,
    )


def test_only_theme_tokens_define_literal_palette_colors() -> None:
    literal = re.compile(r"#[a-f0-9]{3,8}\b|rgba?\(\s*\d", re.I)
    for path in check_theme_css.THEME_DIR.glob("*.css"):
        if path.name != "00-tokens.css":
            assert not literal.search(path.read_text()), path.name


@pytest.mark.parametrize(
    ("accent", "text", "bg", "surface"),
    [
        ("#eeccff", "#131622", "#ffffff", "#ededf0"),
        ("#123344", "#f4f8ff", "#0a0c11", "#1a2333"),
        ("#952277", "#131622", "#ffffff", "#ededf0"),
    ],
)
def test_realm_accent_preserves_brand_and_keeps_links_readable(
    accent: str, text: str, bg: str, surface: str
) -> None:
    variables = dict(
        _mode_variables({"accent": accent, "text": text, "bg": bg, "surface": surface})
    )
    assert variables["--eb-accent"] == accent
    assert _contrast_ratio(variables["--eb-on-accent"], accent) >= 4.5
    for key in ("--eb-link", "--eb-link-hover", "--eb-link-visited"):
        assert min(_contrast_ratio(variables[key], fill) for fill in (bg, surface)) >= 4.5
        if accent == "#952277":
            assert variables[key] == accent


def test_realm_state_labels_remain_readable_on_tinted_surfaces() -> None:
    mode = {
        "text": "#202227",
        "text_muted": "#aaaaaa",
        "success": "#88ddaa",
        "warning": "#eecc66",
        "error": "#ff8888",
        "bg": "#ffffff",
        "surface": "#eeeeee",
    }
    variables = dict(_mode_variables(mode))
    for key in ("--eb-text-muted", "--eb-warning", "--eb-success", "--eb-error"):
        assert _contrast_ratio(variables[key], "#eeeeee") >= 5.5
    assert mode["text_muted"] == "#aaaaaa"
