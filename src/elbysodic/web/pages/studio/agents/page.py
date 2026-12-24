"""Review board proposals as the director who issued the key."""

from chirp.errors import HTTPError
from chirp.http.request import Request
from chirp.http.response import JSONResponse, Redirect
from chirp.templating.returns import Page

from elbysodic.services import AppServices
from elbysodic.services.agents import can_manage_agents, studio_action, studio_agents
from elbysodic.web.agent_connections import provider_links
from elbysodic.web.state import get_services


def _signed_in(request: Request) -> AppServices:
    services = get_services(request)
    if not can_manage_agents(services, request):
        raise HTTPError(status=403, detail="Sign in with board management permission.")
    return services


def _page(request: Request, *, error: str = "") -> Page:
    services = _signed_in(request)
    try:
        panel = studio_agents(services)
    except PermissionError as exc:
        raise HTTPError(status=403, detail="Board management permission required.") from exc
    return Page.mounted(
        "studio/agents/page.html",
        viewer=services.viewer(),
        current_path=request.url,
        error=error,
        providers=provider_links(request),
        grants=panel["grants"],
        reviews=panel["reviews"],
        notice={
            "revoke": "Access revoked. Pending proposals from this connection are closed.",
            "apply": "Board changes published.",
            "decline": "Proposal declined.",
        }.get(str(request.query.get("done") or ""), ""),
    )


def get(request: Request) -> Page:
    return _page(request)


async def post(request: Request) -> Page | Redirect | JSONResponse:
    services = _signed_in(request)
    form = await request.form()
    action = str(form.get("intent") or "")
    target = str(form.get("target") or "0")
    try:
        secret = studio_action(
            services,
            action,
            label=str(form.get("label") or ""),
            scope=str(form.get("scope") or ""),
            target=int(target) if target.isdecimal() and len(target) < 19 else 0,
        )
    except PermissionError as exc:
        raise HTTPError(status=403, detail="Board management permission required.") from exc
    except ValueError as exc:
        if action == "issue":
            return JSONResponse.from_value({"error": str(exc)}, status=422)
        return _page(request, error=str(exc))
    if secret:
        return JSONResponse.from_value(
            {"key": secret}, headers={"Cache-Control": "private, no-store"}
        )
    return Redirect(f"/studio/agents?done={action}")
