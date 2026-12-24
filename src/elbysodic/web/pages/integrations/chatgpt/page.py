"""Public, credential-free import package for ChatGPT web."""

from chirp.http.request import Request
from chirp.http.response import Response

from elbysodic.web.agent_connections import plugin_zip
from elbysodic.web.oauth import issuer_for


def get(request: Request) -> Response:
    drafts = request.query.get("mode") == "drafts"
    filename = "elbysodic-drafts.zip" if drafts else "elbysodic.zip"
    try:
        package = plugin_zip(issuer_for(request), drafts=drafts)
    except ValueError:
        return Response(status=404)
    return Response(
        body=package,
        content_type="application/zip",
        headers=(
            ("Content-Disposition", f'attachment; filename="{filename}"'),
            ("Cache-Control", "no-store"),
            ("X-Content-Type-Options", "nosniff"),
        ),
    )
