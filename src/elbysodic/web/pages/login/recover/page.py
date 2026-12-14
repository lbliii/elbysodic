"""Public account rescue, covered by the login rate limit and session CSRF."""

from __future__ import annotations

from contextlib import nullcontext
from dataclasses import dataclass

from chirp.contracts import FormContract, contract
from chirp.http.request import Request
from chirp.http.response import Response
from chirp.middleware.sessions import get_session
from chirp.templating.returns import Page

from elbysodic.services import account_recovery
from elbysodic.services.access import DEV_IDENTITY_COOKIE
from elbysodic.services.auth import SESSION_COOKIE
from elbysodic.web.security import clear_global_account, clear_session_cookie
from elbysodic.web.state import get_services, get_web_security_config


@dataclass(frozen=True, slots=True)
class RescueForm:
    email: str = ""
    recovery_code: str = ""
    new_password: str = ""
    confirm_password: str = ""


def get(request: Request) -> Page:
    return _render(request)


def _render(request: Request, error: str = "") -> Page:
    return Page.mounted(
        "login/recover/page.html",
        current_path=request.url,
        viewer=None,
        show_community_shell=False,
        error=error,
    )


@contract(form=FormContract(RescueForm, "login/recover/page.html"))
async def post(request: Request, form: RescueForm) -> Page | Response:
    services = get_services()
    database = services._database
    try:
        with database.repository() if database else nullcontext(services.repo) as repo:
            account_recovery.reset_password(
                repo, form.email, form.recovery_code, form.new_password, form.confirm_password
            )
    except ValueError as exc:
        return _render(request, str(exc))
    clear_global_account()
    get_session()["account_recovered"] = True
    security = get_web_security_config()
    return Response(
        "",
        status=303,
        headers=(("Location", "/login"),),
        cookies=(
            clear_session_cookie(SESSION_COOKIE, security=security),
            clear_session_cookie(DEV_IDENTITY_COOKIE, security=security),
        ),
    )
