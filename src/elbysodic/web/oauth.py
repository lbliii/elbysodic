"""Cookie-free OAuth discovery, dynamic registration and token endpoints."""

from __future__ import annotations

import asyncio
import json
import os
import re
from contextlib import nullcontext
from urllib.parse import parse_qsl, urlsplit

from chirp.http.request import Request
from chirp.http.response import JSONResponse, Response
from chirp.middleware.auth_rate_limit import AuthRateLimitConfig, AuthRateLimitMiddleware
from chirp.middleware.protocol import AnyResponse, Next

from elbysodic.services import AppServices, oauth

AUTHORIZE = "/oauth/authorize"
REGISTER = "/oauth/register"
EXCHANGE_PATH = "/oauth/token"
REVOKE = "/oauth/revoke"
_READ = {oauth.METADATA, oauth.METADATA + oauth.RESOURCE, oauth.SERVER}
_WRITE = {REGISTER, EXCHANGE_PATH, REVOKE}


def issuer_for(request: Request) -> str:
    configured = os.environ.get("ELBYSODIC_OAUTH_ORIGIN", "").rstrip("/")
    domain = os.environ.get("RAILWAY_PUBLIC_DOMAIN", "").strip()
    if not configured and domain:
        configured = "https://" + domain
    if configured:
        parts = urlsplit(configured)
        if (
            parts.scheme == "https"
            and parts.hostname
            and not parts.username
            and configured == "https://" + parts.netloc
        ):
            return configured
        raise ValueError("invalid_issuer")
    host = request.headers.get("host", "localhost")
    if re.fullmatch(r"(?:localhost|127\.0\.0\.1|\[::1\])(?::[0-9]{1,5})?", host):
        return (
            "https://"
            if os.environ.get("ELBYSODIC_ENV") in {"staging", "production", "prod"}
            else "http://"
        ) + host
    raise ValueError("invalid_issuer")


def discovery(path: str, issuer: str) -> oauth.Data:
    if path != oauth.SERVER:
        return {
            "resource": issuer + oauth.RESOURCE,
            "authorization_servers": [issuer],
            "scopes_supported": oauth.SCOPES,
            "bearer_methods_supported": ["header"],
            "resource_name": "Elbysodic boards",
        }
    return {
        "issuer": issuer,
        "authorization_endpoint": issuer + AUTHORIZE,
        "token_endpoint": issuer + EXCHANGE_PATH,
        "registration_endpoint": issuer + REGISTER,
        "revocation_endpoint": issuer + REVOKE,
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "scopes_supported": oauth.SCOPES,
        "token_endpoint_auth_methods_supported": oauth.METHODS,
        "revocation_endpoint_auth_methods_supported": oauth.METHODS,
        "authorization_response_iss_parameter_supported": True,
        "code_challenge_methods_supported": ["S256"],
    }


def _error(code: str) -> Response:
    if code == "invalid_client":
        return JSONResponse.from_value(
            {"error": code}, status=401, headers={"WWW-Authenticate": 'Basic realm="Elbysodic"'}
        )
    return JSONResponse.from_value({"error": code}, status=400)


class OAuthEndpoint:
    def __init__(self, services: AppServices) -> None:
        self.services = services
        self.limit = AuthRateLimitMiddleware(
            AuthRateLimitConfig(
                paths=(EXCHANGE_PATH, REVOKE), requests=90, window_seconds=60, block_seconds=30
            )
        )
        self.registrations = AuthRateLimitMiddleware(
            AuthRateLimitConfig(paths=(REGISTER,), requests=12, window_seconds=60, block_seconds=60)
        )

    async def __call__(self, request: Request, call_next: Next) -> AnyResponse:
        path = request.path
        if path not in _WRITE and path not in _READ:
            return await call_next(request)
        limiter = self.registrations if path == REGISTER else self.limit
        response = await limiter(request, self._handle)
        return response.with_headers(
            {"Cache-Control": "no-store", "Pragma": "no-cache", "X-Content-Type-Options": "nosniff"}
        )

    async def _handle(self, request: Request) -> Response:
        try:
            issuer = issuer_for(request)
        except ValueError:
            return Response(status=404)
        if request.path in _READ:
            if request.method != "GET":
                return Response(status=405, headers=(("Allow", "GET"),))
            return JSONResponse.from_value(
                discovery(request.path, issuer), headers={"Access-Control-Allow-Origin": "*"}
            )
        if request.method != "POST":
            return Response(status=405, headers=(("Allow", "POST"),))
        if request.headers.get("origin", issuer) != issuer:
            return Response(status=403)
        if len(request.headers.get_list("authorization")) > 1:
            return _error("invalid_request")
        content = (
            "application/json" if request.path == REGISTER else "application/x-www-form-urlencoded"
        )
        if request.headers.get("content-type", "").split(";")[0].lower().strip() != content:
            return Response(status=415)
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > 16384:
                return Response(status=413)
            raw.extend(chunk)
        return await asyncio.to_thread(
            self._process, issuer, request.path, raw, request.headers.get("authorization", "")
        )

    def _process(self, issuer: str, path: str, body: bytearray, authorization: str) -> Response:
        database = self.services._database
        context = database.repository() if database else nullcontext(self.services.repo)
        try:
            raw = body.decode("utf-8")
            with context as repo, repo.transaction():
                if path == REGISTER:
                    data = json.loads(raw)
                    if not isinstance(data, dict):
                        return _error("invalid_client_metadata")
                    return JSONResponse.from_value(
                        oauth.register(repo, issuer, {str(k): v for k, v in data.items()}),
                        status=201,
                    )
                pairs = parse_qsl(
                    raw, keep_blank_values=True, strict_parsing=True, max_num_fields=32
                )
                if len(dict(pairs)) != len(pairs):
                    return _error("invalid_request")
                result = oauth.exchange(
                    repo, issuer, dict(pairs), authorization, revoke=path == REVOKE
                )
                if "error" in result:
                    return _error(result["error"])
                return JSONResponse.from_value(result)
        except PermissionError, LookupError:
            return _error("invalid_grant")
        except (ValueError, RecursionError) as exc:
            known = {
                "invalid_target",
                "invalid_client",
                "invalid_redirect_uri",
                "invalid_client_metadata",
                "invalid_scope",
                "invalid_grant",
                "unsupported_grant_type",
            }
            return _error(str(exc) if str(exc) in known else "invalid_request")
