"""Run Plume visual checks against Elbysodic's static gallery fixtures."""

import os
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src/elbysodic/web/static"


class GalleryServer(ThreadingHTTPServer):
    # A fresh browser context requests the entire split theme at once.
    request_queue_size = 128


class GalleryHandler(SimpleHTTPRequestHandler):
    def translate_path(self, path: str) -> str:
        # Fixture HTML includes the same absolute asset URLs as the app.
        return super().translate_path(path.removeprefix("/elbysodic-static"))

    def log_request(self, code: int | str = "-", size: int | str = "-") -> None:
        if isinstance(code, int) and code >= 400:
            super().log_request(code, size)


@contextmanager
def gallery_server() -> Iterator[str]:
    handler = partial(GalleryHandler, directory=STATIC)
    with GalleryServer(("127.0.0.1", 0), handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


def main() -> int:
    with gallery_server() as url:
        command = [os.environ.get("PLUME", "plume"), "theme", *sys.argv[1:], "--url", url]
        try:
            return subprocess.run(command, cwd=ROOT, check=False).returncode  # noqa: S603
        except FileNotFoundError:
            sys.exit("Set PLUME to the Plume executable with its visual extra. See README.md.")


if __name__ == "__main__":
    sys.exit(main())
