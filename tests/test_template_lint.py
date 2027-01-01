"""Static template lint rules in scripts/kida_check.py (EB-TPL-001..003)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load_kida_check():
    spec = importlib.util.spec_from_file_location(
        "kida_check", REPO_ROOT / "scripts" / "kida_check.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["kida_check"] = module
    spec.loader.exec_module(module)
    return module


kc = _load_kida_check()


def _lint_source(tmp_path: Path, source: str, name: str = "page.html"):
    pages = tmp_path / "pages"
    pages.mkdir(exist_ok=True)
    path = pages / name
    path.write_text(source)
    ast = kc._parse(source, name)
    return path, ast, pages


def _codes(findings) -> list[str]:
    return [finding.code for finding in findings]


def test_repository_templates_pass_the_template_lint() -> None:
    findings = kc.lint_templates()
    assert findings == [], "\n".join(finding.format() for finding in findings)


def test_repeated_import_of_one_source_fails(tmp_path: Path) -> None:
    source = (
        '{% from "_components/icons.html" import icon %}\n'
        '{% from "_components/ui.html" import badge %}\n'
        '{% from "_components/icons.html" import icon_label %}\n'
    )
    path, ast, _ = _lint_source(tmp_path, source)
    findings = kc.lint_imports(path, source, ast)
    assert _codes(findings) == [kc.LINT_DUPLICATE_IMPORT]
    assert findings[0].line == 3
    assert "line 1" in findings[0].message


def test_import_and_from_import_of_one_source_count_as_repeats(tmp_path: Path) -> None:
    source = (
        '{% from "_components/icons.html" import icon %}\n'
        '{% import "_components/icons.html" as icons %}\n'
    )
    path, ast, _ = _lint_source(tmp_path, source)
    assert _codes(kc.lint_imports(path, source, ast)) == [kc.LINT_DUPLICATE_IMPORT]


def test_one_import_per_source_passes(tmp_path: Path) -> None:
    source = (
        '{% from "_components/icons.html" import icon, icon_label %}\n'
        '{% from "_components/ui.html" import badge %}\n'
    )
    path, ast, _ = _lint_source(tmp_path, source)
    assert kc.lint_imports(path, source, ast) == []


@pytest.mark.parametrize(
    "source",
    [
        '{% from "_components/icons.html" import icon with context %}\n',
        '{# unrelated #}\n\n{% from "_components/icons.html" import icon with context %}\n',
    ],
)
def test_with_context_without_adjacent_comment_fails(tmp_path: Path, source: str) -> None:
    path, ast, _ = _lint_source(tmp_path, source)
    assert _codes(kc.lint_imports(path, source, ast)) == [kc.LINT_UNEXPLAINED_CONTEXT]


@pytest.mark.parametrize(
    "source",
    [
        "{# Needs the caller's viewer. #}\n"
        '{% from "_components/icons.html" import icon with context %}\n',
        '{% from "_components/icons.html" import icon with context %} {# Needs viewer. #}\n',
        '{% from "_components/icons.html" import icon with context %}\n{# Needs viewer. #}\n',
    ],
)
def test_with_context_with_adjacent_comment_passes(tmp_path: Path, source: str) -> None:
    path, ast, _ = _lint_source(tmp_path, source)
    assert kc.lint_imports(path, source, ast) == []


def _layout_pages(tmp_path: Path, layout: str) -> Path:
    pages = tmp_path / "pages"
    pages.mkdir(exist_ok=True)
    (pages / "_layout.html").write_text(layout)
    return pages


def test_block_missing_from_chirp_shell_fails(tmp_path: Path) -> None:
    pages = _layout_pages(
        tmp_path,
        '{% extends "chirp/layouts/shell.html" %}\n'
        "{% block title %}Elbysodic{% end %}\n"
        "{% block breadcrumbs_oob %}{% end %}\n",
    )
    findings = kc.lint_templates(pages)
    assert _codes(findings) == [kc.LINT_ORPHAN_BLOCK]
    assert findings[0].line == 3
    assert "breadcrumbs_oob" in findings[0].message


def test_blocks_rendered_by_name_are_exempt(tmp_path: Path) -> None:
    exempt = kc.named_render_blocks()
    assert {"title_oob", "program_theme_oob", "product_shell_oob", "sidebar_oob"} <= exempt
    pages = _layout_pages(
        tmp_path,
        '{% extends "chirp/layouts/shell.html" %}\n'
        "{% block title_oob %}<title>Elbysodic</title>{% end %}\n"
        "{% block sidebar_oob %}{% end %}\n",
    )
    assert kc.lint_templates(pages) == []


def test_nested_blocks_are_definitions_not_overrides(tmp_path: Path) -> None:
    pages = _layout_pages(
        tmp_path,
        '{% extends "chirp/layouts/shell.html" %}\n'
        "{% block shell %}<main>{% block topbar_center %}{% end %}</main>{% end %}\n",
    )
    assert kc.lint_templates(pages) == []


def test_local_parent_chain_is_followed(tmp_path: Path) -> None:
    pages = _layout_pages(
        tmp_path,
        '{% extends "chirp/layouts/shell.html" %}\n{% block content %}{% end %}\n',
    )
    (pages / "child.html").write_text(
        '{% extends "_layout.html" %}\n{% block content %}x{% end %}\n'
    )
    (pages / "typo.html").write_text(
        '{% extends "_layout.html" %}\n{% block contnet %}x{% end %}\n'
    )
    findings = kc.lint_templates(pages)
    assert [(f.path.name, f.code) for f in findings] == [("typo.html", kc.LINT_ORPHAN_BLOCK)]
