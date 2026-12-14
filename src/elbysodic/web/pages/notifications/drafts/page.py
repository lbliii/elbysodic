"""Session and CSRF protected private draft exchange."""

from chirp.errors import HTTPError
from chirp.http.request import Request
from chirp.http.response import JSONResponse

from elbysodic.services import drafts
from elbysodic.web.composer import personal_account
from elbysodic.web.state import get_services


async def post(request: Request) -> JSONResponse:
    services = get_services(request)
    login = services.request_login(request)
    if not login or not personal_account(login.user.password_hash):
        raise HTTPError(status=403, detail="Sign in to a personal account to sync writing.")
    form = await request.form()
    if login.user.id != services.viewer().membership.user_id:
        raise HTTPError(status=403, detail="Sign in again.")
    try:
        result = drafts.sync(
            services,
            scope=str(form.get("scope") or ""),
            owner=int(str(form.get("owner") or "")),
            character=int(str(form.get("character") or "")),
            action=str(form.get("action") or ""),
            version=int(str(form.get("version") or "")),
            raw=str(form.get("payload") or ""),
        )
    except (PermissionError, LookupError) as exc:
        raise HTTPError(status=404, detail="Draft unavailable.") from exc
    except (ValueError, RecursionError, TypeError) as exc:
        raise HTTPError(status=400, detail="Check the draft and try again.") from exc
    return JSONResponse.from_value(result)
