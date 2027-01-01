"""Canonical developer verification shared by the CLI, Make, and Poe."""

from __future__ import annotations

import argparse
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def _client_test_command(repo_root: Path | None = None) -> list[str]:
    root = repo_root or REPO_ROOT
    client_root = root / "tests" / "client"
    paths = sorted(client_root.glob("*.test.cjs"))
    if not paths:
        # The tooling leaf integrates before the composer test leaf.
        paths = [client_root / "composer.test.cjs"]
    return [
        "node",
        "--test",
        *(path.relative_to(root).as_posix() for path in paths),
    ]


def check_commands(
    *, full: bool = False, quick: bool = False, base: str = "origin/main"
) -> list[list[str]]:
    commands = [
        ["uv", "run", "ruff", "check", "."],
        ["uv", "run", "ruff", "format", ".", "--check"],
        ["uv", "run", "ty", "check", "src/elbysodic/", "tests/"],
        [
            "uv",
            "run",
            "python",
            "-c",
            "from elbysodic.web import create_app; "
            "create_app(debug=False, db_path=':memory:').check(warnings_as_errors=True)",
        ],
        ["uv", "run", "python", "scripts/kida_check.py"],
        ["uv", "run", "milo", "verify", "src/elbysodic/cli.py"],
        [
            "uv",
            "run",
            "--group",
            "docs",
            "--frozen",
            "python",
            "scripts/bengal_docs.py",
            "check",
        ],
        [
            "uv",
            "run",
            "chirp",
            "check",
            "elbysodic.web.contract_app:app",
            "--baseline",
            "tests/fixtures/chirp_hypermedia_baseline.json",
        ],
        _client_test_command(),
    ]
    if full:
        tests = ["tests/test_cli.py"] if quick else []
        commands.append(["uv", "run", "pytest", *tests, "-q", "--tb=short"])
        if not quick:
            commands.append(
                ["uv", "run", "chirp", "diff", "elbysodic.web.contract_app:app", "--base", base]
            )
    return commands


FAST_PYTEST_TARGETS = (
    "tests/test_template_lint.py",
    "tests/test_page_snapshots.py",
    "tests/test_render_budget.py",
)


def changed_python_files(base: str = "origin/main", repo_root: Path | None = None) -> list[str]:
    """Python files changed against the merge base with base, plus local edits.

    Returns an empty list when git or the base ref is unavailable, so callers
    can fall back to checking the whole project.
    """
    root = repo_root or REPO_ROOT
    names: set[str] = set()
    commands = (
        ["git", "diff", "--name-only", "--diff-filter=ACMR", f"{base}...HEAD"],
        ["git", "diff", "--name-only", "--diff-filter=ACMR", "HEAD"],
        ["git", "ls-files", "--others", "--exclude-standard"],
    )
    for command in commands:
        try:
            result = subprocess.run(  # noqa: S603 -- fixed git queries
                command, cwd=root, check=False, capture_output=True, text=True
            )
        except FileNotFoundError:
            return []
        if result.returncode:
            return []
        names.update(line for line in result.stdout.splitlines() if line.endswith(".py"))
    return sorted(name for name in names if (root / name).is_file())


def fast_commands(*, base: str = "origin/main") -> list[list[str]]:
    """The fast tier: lint, format, types, template checks, snapshots, and budgets."""
    changed = changed_python_files(base)
    ty = ["uv", "run", "ty", "check", *(changed or ["src/elbysodic/", "tests/"])]
    return [
        ["uv", "run", "ruff", "check", "."],
        ["uv", "run", "ruff", "format", ".", "--check"],
        ty,
        ["uv", "run", "python", "scripts/kida_check.py"],
        # TODO(kida-strict-warnings): add "uv run kida check src/elbysodic/web/pages
        # --strict-warnings" once Kida recognizes blocks that Chirp's
        # register_oob_region renders by name. K-WARN-003 currently flags the
        # OOB blocks in _layout.html (title_oob, program_theme_oob,
        # product_shell_oob, sidebar_oob), which must stay. The upcoming Kida
        # fix also adds a {# kida: noqa: K-WARN-003 #} opt-out.
        ["uv", "run", "pytest", *FAST_PYTEST_TARGETS, "-q", "--tb=short"],
    ]


def run_commands(commands: list[list[str]], *, log: Callable[[str], None] | None = None) -> None:
    for command in commands:
        message = f"$ {' '.join(command)}"
        if log is None:
            sys.stdout.write(f"{message}\n")
            sys.stdout.flush()
        else:
            log(message)
        try:
            if log is None:
                result = subprocess.run(  # noqa: S603 -- fixed gate commands
                    command,
                    check=False,
                )
            else:
                result = subprocess.run(  # noqa: S603 -- fixed gate commands
                    command,
                    check=False,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                )
        except FileNotFoundError as exc:
            message = f"Developer check requires {command[0]!r} on PATH."
            if log is None:
                sys.stderr.write(f"{message}\n")
            else:
                log(message)
            raise SystemExit(127) from exc
        if log is not None and result.stdout:
            output = result.stdout
            if isinstance(output, bytes):
                output = output.decode(errors="replace")
            log(output.rstrip())
        if result.returncode:
            raise SystemExit(result.returncode)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true", help="Also run pytest and contract diff.")
    parser.add_argument("--quick", action="store_true", help="Narrow full pytest to CLI tests.")
    parser.add_argument("--base", default="origin/main", help="Contract diff base ref.")
    parser.add_argument(
        "--fast",
        action="store_true",
        help=(
            "Fast tier: ruff, format check, ty on files changed against --base, "
            "the template lint, and the page snapshot tests."
        ),
    )
    args = parser.parse_args(argv)
    if args.fast:
        if args.full or args.quick:
            parser.error("--fast cannot be combined with --full or --quick")
        run_commands(fast_commands(base=args.base))
        return
    run_commands(check_commands(full=args.full, quick=args.quick, base=args.base))


if __name__ == "__main__":
    main()
