"""Check all first-party Kida and Plume sources with the installed component library.

The normal gate owns pages, while imported definitions resolve against the
same installed Chirp-UI as the web app. Passing --include-dependencies also
lints the entire third-party package, even unused pages. Additional Kida CLI
flags continue to select the full staged inspection.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

import chirp_ui
from kida import ChoiceLoader, Environment, FileSystemLoader, PrefixLoader
from kida.cli import main as kida_main
from kida.diagnostics import DiagnosticOptions
from kida.environment.filters import DEFAULT_FILTERS
from kida.inspection import TemplateRoot, diagnose_roots
from plume import Page

from elbysodic.web import create_app

REPO_ROOT = Path(__file__).resolve().parent.parent
PAGES_DIR = REPO_ROOT / "src" / "elbysodic" / "web" / "pages"
CHIRPUI_TEMPLATES = Path(chirp_ui.__file__).resolve().parent / "templates" / "chirpui"


def check_pages(root: Path, filters: dict) -> int:
    pages = FileSystemLoader(root)
    libraries = PrefixLoader({"app": pages, "chirpui": FileSystemLoader(CHIRPUI_TEMPLATES)})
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


def run() -> int:
    # The running app is the source of truth for registered filters.
    app = create_app(debug=False, db_path=":memory:")
    for path in sorted((PAGES_DIR.parent / "views").glob("*.plume")):
        Page.load(path)
    if not sys.argv[1:]:
        return check_pages(PAGES_DIR, app._template_filters)

    flags = [arg for arg in sys.argv[1:] if arg != "--include-dependencies"]
    DEFAULT_FILTERS.update(app._template_filters)

    with tempfile.TemporaryDirectory(prefix="elbysodic-kida-check-") as tmp:
        root = Path(tmp) / "pages"
        shutil.copytree(PAGES_DIR, root)
        shutil.copytree(CHIRPUI_TEMPLATES, root / "chirpui")
        return kida_main(["check", str(root), "--validate-calls", *flags])


if __name__ == "__main__":
    sys.exit(run())
