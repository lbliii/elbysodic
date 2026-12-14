"""Decrypt and verify a downloaded snapshot in a separate private directory."""

import argparse
from pathlib import Path

from cryptography.exceptions import InvalidTag

from elbysodic.services.archives import recover


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("archive", "key", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    try:
        recover(args.archive, args.output, args.key)
    except (OSError, ValueError, TypeError, InvalidTag, RuntimeError) as exc:
        parser.exit(
            1,
            f"Recovery stopped ({type(exc).__name__}). Check the archive, key and unused destination.\n",
        )
    print("Verified isolated SQLite candidate. Complete the restore drill before use.")


if __name__ == "__main__":
    main()
