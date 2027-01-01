"""Check every first-party Kida component and Plume layout, then lint templates."""

from __future__ import annotations

import re
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from kida import ChoiceLoader, Environment, FileSystemLoader, PrefixLoader
from kida.cli import main as kida_main
from kida.diagnostics import DiagnosticOptions
from kida.environment.filters import DEFAULT_FILTERS
from kida.inspection import TemplateRoot, diagnose_roots
from kida.lexer import tokenize
from kida.nodes.structure import Block, Extends, FromImport, Import
from kida.parser import Parser
from plume import Page

from elbysodic.web import create_app

REPO_ROOT = Path(__file__).resolve().parent.parent
PAGES_DIR = REPO_ROOT / "src" / "elbysodic" / "web" / "pages"
APP_SOURCE_DIR = REPO_ROOT / "src" / "elbysodic"

LINT_DUPLICATE_IMPORT = "EB-TPL-001"
LINT_UNEXPLAINED_CONTEXT = "EB-TPL-002"
LINT_ORPHAN_BLOCK = "EB-TPL-003"
_NAMED_BLOCK_PATTERNS = (
    re.compile(r"""register_oob_region\(\s*["']([A-Za-z_]\w*)["']"""),
    re.compile(r"""fragment_block\s*=\s*["']([A-Za-z_]\w*)["']"""),
    re.compile(r"""error_block\s*=\s*["']([A-Za-z_]\w*)["']"""),
    re.compile(r"""render_block\(\s*["']([A-Za-z_]\w*)["']"""),
)


def check_pages(root: Path, filters: dict) -> int:
    pages = FileSystemLoader(root)
    libraries = PrefixLoader({"app": pages})
    environment = Environment(loader=ChoiceLoader([pages, libraries]), bytecode_cache=False)
    environment.filters.update(filters)
    report = diagnose_roots(
        [TemplateRoot("app", root)],
        environment=environment,
        options=DiagnosticOptions(validate_calls=True),
    )
    for diagnostic in report.diagnostics:
        span = diagnostic.span
        line = span.start.line if span.start else "?"
        sys.stderr.write(f"{span.path}:{line}: {diagnostic.code}: {diagnostic.message}\n")
    if report.partial:
        sys.stderr.write("Incomplete Kida inspection\n")
    return int(report.partial or bool(report.diagnostics))


# ---------------------------------------------------------------------------
# Template lint: cheap static rules that keep render waste from coming back.
#
# Rules (all static, milliseconds, no rendering):
#   EB-TPL-001  one file imports the same source with more than one
#               {% from %} / {% import %}. Kida re-runs every import statement
#               on every render, so repeated imports of one component file
#               multiply work per request (the Dec 31 render probe).
#   EB-TPL-002  an import uses "with context" without an adjacent {# ... #}
#               comment saying why. Passing the caller context ties the
#               import to render state, so it cannot be shared or cached.
#   EB-TPL-003  a template with a literal {% extends %} declares a top-level
#               {% block %} that no parent in the extends chain defines and
#               that the app never renders by name. Kida 0.16+ reports the
#               same shape as K-WARN-003.
#
# EB-TPL-003 follows Kida's own rule: only top-level blocks of the extending
# template count, because nested blocks are new definitions for children.
# Blocks that Chirp renders by name through render_block are exempt, since
# they do render even though no parent includes them: OOB regions registered
# with app.register_oob_region(...), fragment blocks named in page shell
# contracts, and error_block=... handlers. The exemption list is read from
# the app source, so registering a new region keeps the lint honest.
# ---------------------------------------------------------------------------


class LintFinding:
    """One template lint finding.

    A plain class rather than a dataclass, because tests load this script with
    importlib without registering it in sys.modules, and dataclass creation
    looks its module up there.
    """

    __slots__ = ("code", "line", "message", "path")

    def __init__(self, path: Path, line: int, code: str, message: str) -> None:
        self.path = path
        self.line = line
        self.code = code
        self.message = message

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, LintFinding):
            return NotImplemented
        return (self.path, self.line, self.code, self.message) == (
            other.path,
            other.line,
            other.code,
            other.message,
        )

    def __repr__(self) -> str:
        return (
            f"LintFinding(path={self.path!r}, line={self.line!r}, "
            f"code={self.code!r}, message={self.message!r})"
        )

    def format(self) -> str:
        try:
            shown: Path = self.path.relative_to(REPO_ROOT)
        except ValueError:
            shown = self.path
        return f"{shown}:{self.line}: {self.code}: {self.message}"


def _walk(node: Any) -> Iterator[Any]:
    yield node
    children = getattr(node, "iter_child_nodes", None)
    if children is None:
        return
    for child in children():
        yield from _walk(child)


def _parse(source: str, name: str) -> Any:
    return Parser(tokenize(source), name=name, source=source).parse()


def _comment_lines(source: str) -> set[int]:
    """Lines that hold any part of a {# ... #} comment."""
    lines: set[int] = set()
    start: int | None = None
    for token in tokenize(source):
        kind = token.type.name
        if kind == "COMMENT_BEGIN":
            start = token.lineno
        elif kind == "COMMENT_END" and start is not None:
            lines.update(range(start, token.lineno + 1))
            start = None
    return lines


def _literal_template_name(node: Any) -> str | None:
    value = getattr(getattr(node, "template", None), "value", None)
    return value if isinstance(value, str) else None


def lint_imports(path: Path, source: str, ast: Any) -> list[LintFinding]:
    findings: list[LintFinding] = []
    imports = [n for n in _walk(ast) if isinstance(n, (FromImport, Import))]
    first_line: dict[str, int] = {}
    comments: set[int] | None = None
    for node in imports:
        name = _literal_template_name(node)
        if name is None:
            continue
        if name in first_line:
            findings.append(
                LintFinding(
                    path,
                    node.lineno,
                    LINT_DUPLICATE_IMPORT,
                    f"{name!r} is already imported on line {first_line[name]}; merge them into "
                    "one import statement, because every import statement runs again on each render",
                )
            )
        else:
            first_line[name] = node.lineno
        if getattr(node, "with_context", False):
            if comments is None:
                comments = _comment_lines(source)
            if not comments.intersection({node.lineno - 1, node.lineno, node.lineno + 1}):
                findings.append(
                    LintFinding(
                        path,
                        node.lineno,
                        LINT_UNEXPLAINED_CONTEXT,
                        f"import of {name!r} uses 'with context' without an adjacent {{# ... #}} "
                        "comment explaining why the caller context is needed",
                    )
                )
    return findings


def named_render_blocks(app_source_dir: Path = APP_SOURCE_DIR) -> set[str]:
    """Block names the app renders by name (OOB regions, fragments, error blocks)."""
    names: set[str] = set()
    for py in sorted(app_source_dir.rglob("*.py")):
        text = py.read_text(encoding="utf-8")
        for pattern in _NAMED_BLOCK_PATTERNS:
            names.update(pattern.findall(text))
    return names


def _literal_parent(ast: Any) -> str | None:
    for node in ast.body:
        if isinstance(node, Extends):
            return _literal_template_name(node)
    return None


class _ParentBlocks:
    """Resolve the block names defined along a template's extends chain."""

    def __init__(self, pages_dir: Path) -> None:
        self.pages_dir = pages_dir
        self._cache: dict[str, tuple[set[str], str | None] | None] = {}

    def _locate(self, name: str) -> Path | None:
        local = self.pages_dir / name
        if local.is_file():
            return local
        if name.startswith("chirp/"):
            import chirp.templating

            packaged = Path(chirp.templating.__file__).parent / "macros" / name
            if packaged.is_file():
                return packaged
        return None

    def _read(self, name: str) -> tuple[set[str], str | None] | None:
        if name not in self._cache:
            path = self._locate(name)
            result = None
            if path is not None:
                ast = _parse(path.read_text(encoding="utf-8"), name)
                blocks = {n.name for n in _walk(ast) if isinstance(n, Block)}
                result = (blocks, _literal_parent(ast))
            self._cache[name] = result
        return self._cache[name]

    def inherited(self, parent: str) -> set[str] | None:
        names: set[str] = set()
        seen: set[str] = set()
        current: str | None = parent
        while current is not None and current not in seen:
            seen.add(current)
            info = self._read(current)
            if info is None:
                return None
            blocks, current = info
            names.update(blocks)
        return names


def lint_orphan_blocks(
    path: Path, ast: Any, parents: _ParentBlocks, exempt: set[str]
) -> list[LintFinding]:
    parent = _literal_parent(ast)
    if parent is None:
        return []
    inherited = parents.inherited(parent)
    if inherited is None:
        return []
    return [
        LintFinding(
            path,
            node.lineno,
            LINT_ORPHAN_BLOCK,
            f"block {node.name!r} overrides nothing: parent {parent!r} defines no block with "
            "that name and the app never renders it by name, so it never renders. "
            f"Parent blocks: {', '.join(sorted(inherited)) or 'none'}",
        )
        for node in ast.body
        if isinstance(node, Block) and node.name not in inherited and node.name not in exempt
    ]


def lint_templates(pages_dir: Path = PAGES_DIR) -> list[LintFinding]:
    parents = _ParentBlocks(pages_dir)
    exempt = named_render_blocks()
    findings: list[LintFinding] = []
    for path in sorted(pages_dir.rglob("*.html")):
        source = path.read_text(encoding="utf-8")
        ast = _parse(source, path.relative_to(pages_dir).as_posix())
        findings.extend(lint_imports(path, source, ast))
        findings.extend(lint_orphan_blocks(path, ast, parents, exempt))
    return findings


def run() -> int:
    # The running app is the source of truth for registered filters.
    app = create_app(debug=False, db_path=":memory:")
    for path in sorted((PAGES_DIR.parent / "views").glob("*.plume")):
        Page.load(path)
    findings = lint_templates(PAGES_DIR)
    for finding in findings:
        sys.stderr.write(finding.format() + "\n")
    lint_status = int(bool(findings))
    if not sys.argv[1:]:
        return check_pages(PAGES_DIR, app._template_filters) or lint_status

    flags = [arg for arg in sys.argv[1:] if arg != "--include-dependencies"]
    DEFAULT_FILTERS.update(app._template_filters)

    return kida_main(["check", str(PAGES_DIR), "--validate-calls", *flags]) or lint_status


if __name__ == "__main__":
    sys.exit(run())
