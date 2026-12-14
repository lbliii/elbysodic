"""Step-up password confirmation and browser revocation for the signed-in global account."""

from __future__ import annotations

from dataclasses import dataclass

from chirp.contracts import FormContract, contract
from chirp.errors import HTTPError
from chirp.http.request import Request
from chirp.http.response import Redirect, Response
from chirp.templating.returns import Page

from elbysodic.services import account_recovery
from elbysodic.services.access import DEV_IDENTITY_COOKIE
from elbysodic.services.auth import SESSION_COOKIE
from elbysodic.web.security import clear_global_account, clear_session_cookie
from elbysodic.web.state import get_services, get_web_security_config


@dataclass(frozen=True, slots=True)
class ProtectForm:
    current_password: str = ""


def get(request: Request) -> Redirect:
    return Redirect("/identity")


@contract(form=FormContract(ProtectForm, "identity/page.html", block="protect_account"))
async def post(request: Request, form: ProtectForm) -> Page | Response:
    services = get_services(request)
    login = services.request_login(request)
    if not login:
        raise HTTPError(status=403, detail="Sign in again to update account security.")
    action = (await request.form()).get("intent")
    try:
        if action == "signout_all":
            account_recovery.sign_out_everywhere(services.repo, login)
            clear_global_account()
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
        if action != "generate":
            raise HTTPError(status=400, detail="Choose an account setting.")
        code = account_recovery.issue_code(services.repo, login, form.current_password)
    except PermissionError as exc:
        return Page.mounted(
            "login/protect/page.html",
            current_path=request.url,
            viewer=None,
            show_community_shell=False,
            code="",
            error=str(exc),
        )
    return Page.mounted(
        "login/protect/page.html",
        current_path=request.url,
        viewer=None,
        show_community_shell=False,
        code=code,
        error="",
    )
