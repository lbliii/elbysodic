"""Security configuration helpers for the Elbysodic web app."""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass
from urllib.parse import quote

from chirp.http.cookies import SetCookie
from chirp.http.request import Request
from chirp.http.response import Response
from chirp.middleware.auth import AuthConfig
from chirp.middleware.auth import login as chirp_login
from chirp.middleware.auth import logout as chirp_logout
from chirp.middleware.protocol import AnyResponse, Next
from chirp.middleware.sessions import get_session

from elbysodic.domain.models import User
from elbysodic.web.errors import error_response

ELBYSODIC_ENV = "ELBYSODIC_ENV"
ELBYSODIC_SECRET_KEY = "ELBYSODIC_SECRET_KEY"  # noqa: S105
ELBYSODIC_ALLOWED_HOSTS = "ELBYSODIC_ALLOWED_HOSTS"
ELBYSODIC_HSTS = "ELBYSODIC_HSTS"
MIN_SECRET_KEY_LENGTH = 32
CHIRP_GLOBAL_USER_SESSION_KEY = "elbysodic_global_user_id"
CHIRP_SESSION_COOKIE = "chirp_session"
CHIRP_CSRF_SESSION_KEY = "_csrf_token"
PRODUCTION_ENVS = frozenset({"production", "prod", "staging"})
DEFAULT_PRODUCTION_ALLOWED_HOSTS = (".up.railway.app", ".railway.app")
PUBLIC_PATHS = frozenset(
    {
        "/",
        "/health",
        "/integrations/chatgpt",
        "/login",
        "/login/recover",
        "/logout",
        "/network",
        "/request-access",
        "/search",
    }
)
PUBLIC_PREFIXES = ("/elbysodic-static/", "/invite/", "/login/passkeys/")
PUBLIC_TENANT_GET_PATHS = frozenset({"/", "/request-access", "/search", "/world", "/wanted"})
PUBLIC_TENANT_GET_PREFIXES = ("/world/", "/wanted/")
PRODUCTION_CONTENT_SECURITY_POLICY = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline' 'unsafe-eval' https://unpkg.com https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; "
    "connect-src 'self'; "
    "base-uri 'self'; "
    "frame-ancestors 'none'; "
    "object-src 'none'"
)


@dataclass(frozen=True, slots=True)
class WebSecurityConfig:
    env: str
    secret_key: str
    allowed_hosts: tuple[str, ...]
    strict_transport_security: str | None
    secure_cookies: bool

    @property
    def production(self) -> bool:
        return self.env in PRODUCTION_ENVS


@dataclass(frozen=True, slots=True)
class ChirpGlobalAccount:
    """Chirp auth adapter for an Elbysodic global login account."""

    account: User

    @property
    def id(self) -> str:
        return str(self.account.id)

    @property
    def is_authenticated(self) -> bool:
        return True


def request_auth_config() -> AuthConfig:
    """Build Chirp auth around the existing DB-backed app session."""

    return AuthConfig(
        session_key=CHIRP_GLOBAL_USER_SESSION_KEY,
        load_user=_load_request_global_account,
        login_url=None,
    )


def expose_global_account(user: User) -> None:
    """Rotate Chirp's session and expose a newly authenticated account."""

    chirp_login(ChirpGlobalAccount(user))


def clear_global_account() -> None:
    """Rotate Chirp's session and clear its request-global auth account."""

    chirp_logout()


class AppSessionIdentityMiddleware:
    """Bridge one validated app login into Chirp's request auth context."""

    __slots__ = ()

    async def __call__(self, request: Request, call_next: Next) -> AnyResponse:
        from elbysodic.web.state import get_services

        login = get_services().request_login(request)
        session = get_session()
        if login is None:
            session.pop(CHIRP_GLOBAL_USER_SESSION_KEY, None)
        else:
            session[CHIRP_GLOBAL_USER_SESSION_KEY] = str(login.user.id)
        return await call_next(request)


class AnonymousCatalogSessionMiddleware:
    """Keep untouched anonymous public reads free of session cookies."""

    __slots__ = ()

    async def __call__(self, request: Request, call_next: Next) -> AnyResponse:
        had_session_cookie = CHIRP_SESSION_COOKIE in request.cookies
        response = await call_next(request)
        if (
            not had_session_cookie
            and not request.user.is_authenticated
            and _is_public_request(request)
            and not _public_request_requires_session(request)
        ):
            # Chirp CSRF eagerly provisions a token. Catalog reads render no
            # mutating form, so remove that untouched token before the outer
            # SessionMiddleware decides whether a cookie must be written.
            get_session().pop(CHIRP_CSRF_SESSION_KEY, None)
        return response


async def _load_request_global_account(user_id: str) -> ChirpGlobalAccount | None:
    from chirp.context import get_request

    from elbysodic.web.state import get_services

    login = get_services().request_login(get_request())
    if login is None or str(login.user.id) != user_id:
        return None
    return ChirpGlobalAccount(login.user)


def resolve_web_security_config(*, debug: bool) -> WebSecurityConfig:
    env = (os.environ.get(ELBYSODIC_ENV) or "development").strip().lower()
    if env == "prod":
        # Chirp's env-keyed "auto" knobs (session cookie Secure, secret-key
        # gates) only recognise "production"/"staging"; normalise the shorthand
        # so posture never silently downgrades.
        env = "production"
    production = env in PRODUCTION_ENVS
    secret_key = (os.environ.get(ELBYSODIC_SECRET_KEY) or "").strip()

    if production and not debug and len(secret_key) < MIN_SECRET_KEY_LENGTH:
        raise RuntimeError(
            f"{ELBYSODIC_SECRET_KEY} must be at least {MIN_SECRET_KEY_LENGTH} characters "
            "when ELBYSODIC_ENV is production or staging."
        )
    if not secret_key and not production:
        # Sessions + CSRF run in every environment (secure_stack parity), and
        # SessionMiddleware requires a signing key. Local development gets an
        # ephemeral per-process key: dev sessions/CSRF tokens simply reset on
        # restart, and nothing durable is ever signed with it.
        secret_key = secrets.token_urlsafe(48)

    allowed_hosts = _parse_allowed_hosts(os.environ.get(ELBYSODIC_ALLOWED_HOSTS))
    if not allowed_hosts:
        allowed_hosts = DEFAULT_PRODUCTION_ALLOWED_HOSTS if production else ("*",)

    return WebSecurityConfig(
        env=env,
        secret_key=secret_key,
        allowed_hosts=allowed_hosts,
        strict_transport_security=_strict_transport_security(production=production),
        secure_cookies=production and not debug,
    )


def session_cookie(
    name: str,
    value: str,
    *,
    max_age: int | None = None,
    security: WebSecurityConfig,
) -> SetCookie:
    return SetCookie(
        name,
        value,
        max_age=max_age,
        path="/",
        secure=security.secure_cookies,
        httponly=True,
        samesite="lax",
    )


def clear_session_cookie(name: str, *, security: WebSecurityConfig) -> SetCookie:
    return session_cookie(name, "", max_age=0, security=security)


class RequireLoginMiddleware:
    """Require a valid app session for normal production routes."""

    __slots__ = ("_security",)

    def __init__(self, security: WebSecurityConfig) -> None:
        self._security = security

    async def __call__(self, request: Request, call_next: Next) -> AnyResponse:
        if not self._security.production or _is_public_request(request):
            return await call_next(request)

        if request.user.is_authenticated:
            return await call_next(request)

        if request.method in {"GET", "HEAD"}:
            next_url = request.path
            raw_query = getattr(request.query, "_raw", b"")
            if isinstance(raw_query, bytes) and raw_query:
                next_url = f"{next_url}?{raw_query.decode('latin-1')}"
            location = f"/login?next={quote(next_url, safe='/')}"
            return Response("", status=302, headers=(("Location", location),))
        return error_response(request, status=403, detail="Login required")


class IdentityFailureMiddleware:
    """Render controlled auth/identity failures raised during page work."""

    __slots__ = ()

    async def __call__(self, request: Request, call_next: Next) -> AnyResponse:
        try:
            return await call_next(request)
        except PermissionError as exc:
            return error_response(request, status=403, detail=str(exc))


def _parse_allowed_hosts(raw: str | None) -> tuple[str, ...]:
    if raw is None:
        return ()
    hosts = tuple(host.strip().lower() for host in raw.replace("\n", ",").split(","))
    return tuple(host for host in hosts if host)


def _strict_transport_security(*, production: bool = False) -> str | None:
    raw = os.environ.get(ELBYSODIC_HSTS)
    if raw is None:
        # Railway terminates TLS for every deployment, so HSTS is safe to pin
        # by default in production; opt out with ELBYSODIC_HSTS=off.
        return "max-age=31536000; includeSubDomains" if production else None
    normalized = raw.strip()
    if not normalized or normalized.lower() in {"0", "false", "no", "off"}:
        return None
    if normalized.lower() in {"1", "true", "yes", "on"}:
        return "max-age=31536000; includeSubDomains"
    return normalized


def _is_public_request(request: Request) -> bool:
    from elbysodic.web.tenant import request_tenant_slug, split_tenant_path

    tenant_local_path = request.path if request_tenant_slug(request) is not None else None
    split = split_tenant_path(request.path)
    if split is not None:
        _community_slug, tenant_local_path = split
    if tenant_local_path is not None:
        return request.method in {"GET", "HEAD"} and (
            tenant_local_path in PUBLIC_TENANT_GET_PATHS
            or any(tenant_local_path.startswith(prefix) for prefix in PUBLIC_TENANT_GET_PREFIXES)
            or _is_public_thread_preview_path(tenant_local_path)
        )
    return request.path in PUBLIC_PATHS or any(
        request.path.startswith(prefix) for prefix in PUBLIC_PREFIXES
    )


def _is_public_thread_preview_path(path: str) -> bool:
    parts = path.strip("/").split("/")
    return (
        len(parts) == 4
        and parts[0] == "boards"
        and bool(parts[1])
        and parts[2] == "threads"
        and bool(parts[3])
    )


def _public_request_requires_session(request: Request) -> bool:
    """Return whether a public route intentionally needs CSRF/session state."""

    from elbysodic.web.tenant import request_tenant_slug, split_tenant_path

    if request.path in {"/login", "/login/recover", "/request-access"} or request.path.startswith(
        ("/invite/", "/login/passkeys/")
    ):
        return True
    tenant_local_path = request.path if request_tenant_slug(request) is not None else None
    split = split_tenant_path(request.path)
    if split is not None:
        _community_slug, tenant_local_path = split
    return tenant_local_path == "/request-access"
