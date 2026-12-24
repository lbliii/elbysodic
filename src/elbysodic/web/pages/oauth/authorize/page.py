"""Global account consent. Never infer the chosen realm from the active face."""

from contextlib import nullcontext
from dataclasses import dataclass
from urllib.parse import quote, urlencode

from chirp.contracts import FormContract, contract
from chirp.errors import HTTPError
from chirp.http.request import Request
from chirp.http.response import Response
from chirp.templating.returns import Page

from elbysodic.services import oauth
from elbysodic.web.oauth import AUTHORIZE, issuer_for
from elbysodic.web.state import get_services


@dataclass(frozen=True, slots=True)
class ConsentForm:
    """Consent fields. The clicked submit button selects the action separately."""

    ticket: str = ""
    membership: str = ""
    scope: str = "inspect"


def get(request: Request) -> Page | Response:
    services = get_services()
    login = services.request_login(request)
    if any(len(request.query.get_list(k)) != 1 for k in request.query):
        raise HTTPError(status=400, detail="Duplicate authorization parameter.")
    if not login:
        resume = AUTHORIZE + "?" + urlencode(dict(request.query))
        return Response(
            status=302, headers=(("Location", "/login?next=" + quote(resume, safe="/")),)
        )
    try:
        database = services._database
        context = database.repository() if database else nullcontext(services.repo)
        with context as repo, repo.transaction():
            panel = oauth.consent(repo, issuer_for(request), login, dict(request.query))
    except (ValueError, LookupError) as exc:
        raise HTTPError(
            status=400, detail="Invalid connection request. Start again from your MCP client."
        ) from exc
    return Page.mounted(
        "oauth/authorize/page.html",
        current_path=AUTHORIZE,
        viewer=None,
        account_visitor=services.account_visitor(request),
        show_community_shell=False,
        panel=panel,
    )


@contract(form=FormContract(ConsentForm, "oauth/authorize/page.html"))
async def post(request: Request) -> Response:
    services = get_services()
    login = services.request_login(request)
    if not login:
        raise HTTPError(status=403, detail="Sign in again to connect your agent.")
    form = await request.form()
    if any(len(form.get_list(k)) != 1 for k in form):
        raise HTTPError(status=400, detail="Duplicate consent field.")
    try:
        database = services._database
        context = database.repository() if database else nullcontext(services.repo)
        with context as repo, repo.transaction():
            url = oauth.decide(
                repo,
                issuer_for(request),
                login,
                str(form.get("ticket") or ""),
                str(form.get("intent") or ""),
                str(form.get("membership") or ""),
                str(form.get("scope") or "inspect"),
            )
    except (ValueError, LookupError, PermissionError) as exc:
        raise HTTPError(
            status=400, detail="This approval is no longer valid. Start again from your MCP client."
        ) from exc
    return Response(status=303, headers=(("Location", url),))
