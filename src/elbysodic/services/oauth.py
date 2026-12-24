"""OAuth authorization code flow for the board resource only."""

from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
import sqlite3
import time
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit

from elbysodic.db.repository import ForumRepository
from elbysodic.services import policies
from elbysodic.services.agents import _check_owner, _digest
from elbysodic.services.auth import RequestLogin

type Data = dict[str, Any]
READ = "boards:read"
PROPOSE = "boards:propose"
SCOPES = [READ, PROPOSE]
METHODS = ["none", "client_secret_basic", "client_secret_post"]
RESOURCE = "/mcp/admin"
METADATA = "/.well-known/oauth-protected-resource"
SERVER = "/.well-known/oauth-authorization-server"


def _opaque() -> str:
    return secrets.token_urlsafe(32)


def _redirect(value: object) -> str:
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= 1600
        or not value.isascii()
        or re.search(r'[\x00-\x20\x7f\\#<>"\x60]', value)
    ):
        raise ValueError("invalid_redirect_uri")
    parts = urlsplit(value)
    if not parts.hostname or parts.username is not None or "%" in parts.netloc or parts.port == 0:
        raise ValueError("invalid_redirect_uri")
    local = parts.hostname in {"localhost", "127.0.0.1", "::1"}
    if parts.scheme != "https" and not (local and parts.scheme == "http" and parts.port):
        raise ValueError("invalid_redirect_uri")
    if any(
        k in {"code", "state", "iss", "error"}
        for k, _ in parse_qsl(parts.query, keep_blank_values=True)
    ):
        raise ValueError("invalid_redirect_uri")
    return value


def _scopes(value: object) -> str:
    requested = set(value.split()) if isinstance(value, str) else set()
    if READ not in requested or requested.difference(SCOPES):
        raise ValueError("invalid_scope")
    return " ".join(s for s in SCOPES if s in requested)


def register(repo: ForumRepository, issuer: str, data: Data) -> Data:
    urls = data.get("redirect_uris")
    if not isinstance(urls, list) or not 1 <= len(urls) <= 8:
        raise ValueError("invalid_redirect_uri")
    redirects = [_redirect(url) for url in urls]
    name = data.get("client_name", urlsplit(redirects[0]).hostname)
    method = data.get("token_endpoint_auth_method", "client_secret_basic")
    grants = data.get("grant_types", ["authorization_code"])
    if (
        not isinstance(name, str)
        or not 1 <= len(name.strip()) <= 80
        or not name.isprintable()
        or method not in METHODS
        or not isinstance(grants, list)
        or "authorization_code" not in grants
        or any(g not in ("authorization_code", "refresh_token") for g in grants)
        or data.get("response_types", ["code"]) != ["code"]
    ):
        raise ValueError("invalid_client_metadata")
    scopes = _scopes(data.get("scope", " ".join(SCOPES)))
    client_id = _opaque()
    password = _opaque() if method != "none" else ""
    now = int(time.time())
    repo.register_client(
        client_id,
        issuer,
        name.strip(),
        redirects,
        method,
        _digest(password) if password else "",
        scopes,
        "refresh_token" in grants,
        now,
    )
    response: Data = {
        "client_id": client_id,
        "client_id_issued_at": now,
        "client_name": name.strip(),
        "redirect_uris": redirects,
        "token_endpoint_auth_method": method,
        "scope": scopes,
        "grant_types": grants,
        "response_types": ["code"],
    }
    if password:
        response.update(client_secret=password, client_secret_expires_at=0)
    return response


def _eligible(repo: ForumRepository, uid: int) -> list[Data]:
    choices = []
    for m in repo.list_memberships_for_user(uid):
        if m.is_active and policies.can_manage_navigation(
            m, repo.get_role(m.community_id, m.role_id)
        ):
            community = repo.get_community(m.community_id)
            choices.append(
                {
                    "id": m.id,
                    "name": community.name,
                    "slug": community.slug,
                    "cid": community.id,
                    "writer": m.display_name,
                }
            )
    return choices


def consent(
    repo: ForumRepository, issuer: str, login: RequestLogin, params: dict[str, str]
) -> Data:
    client = repo.oauth_client(params.get("client_id", ""), issuer)
    uri = params.get("redirect_uri", "")
    if (
        not client
        or uri not in json.loads(client["redirects"])
        or params.get("response_type") != "code"
        or params.get("response_mode", "query") != "query"
        or params.get("resource") != issuer + RESOURCE
        or params.get("code_challenge_method") != "S256"
        or not re.fullmatch(r"[A-Za-z0-9_-]{43}", params.get("code_challenge", ""))
        or len(params.get("state", "")) > 1024
    ):
        raise ValueError("invalid_request")
    scopes = _scopes(params.get("scope", READ))
    if set(scopes.split()).difference(client["scopes"].split()):
        raise ValueError("invalid_scope")
    choices = _eligible(repo, login.user.id)
    ticket = _opaque()
    details = {
        "redirect": uri,
        "state": params.get("state"),
        "challenge": params["code_challenge"],
        "propose": PROPOSE in scopes,
        "choices": {str(c["id"]): c["cid"] for c in choices},
    }
    repo.save_consent(
        _digest(ticket),
        client["id"],
        login.user.id,
        _digest(login.token),
        details,
        int(time.time()),
    )
    return {
        "ticket": ticket,
        "duration": "30 days" if client["refresh_allowed"] else "one hour",
        "choices": choices,
        "client_name": client["name"],
        "destination": urlsplit(uri).netloc,
        "propose": details["propose"],
        "account": login.user.email,
    }


def decide(
    repo: ForumRepository,
    issuer: str,
    login: RequestLogin,
    ticket: str,
    action: str,
    membership: str,
    scope: str,
) -> str:
    now = int(time.time())
    uid = login.user.id
    row = repo.take_consent(_digest(ticket), uid, _digest(login.token), now)
    if not row or not repo.oauth_client(row["client_id"], issuer):
        raise ValueError("invalid_request")
    details = json.loads(row["details"])
    params = {"iss": issuer}
    if details["state"] is not None:
        params["state"] = details["state"]
    if action == "deny":
        params["error"] = "access_denied"
    elif action == "connect":
        if (
            membership not in details["choices"]
            or scope not in ("inspect", "propose")
            or (scope == "propose" and not details["propose"])
        ):
            raise ValueError("invalid_scope")
        mid = int(membership)
        cid = details["choices"][membership]
        _check_owner(repo, cid, mid, uid)
        code = _opaque()
        repo.save_code(
            _digest(code),
            row["client_id"],
            uid,
            {
                "cid": cid,
                "mid": mid,
                "scope": scope,
                "redirect": details["redirect"],
                "challenge": details["challenge"],
            },
            now,
        )
        params["code"] = code
    else:
        raise ValueError("invalid_request")
    uri = details["redirect"]
    return uri + ("&" if "?" in uri else "?") + urlencode(params)


def _client(
    repo: ForumRepository, issuer: str, form: dict[str, str], authorization: str
) -> sqlite3.Row:
    client_id = form.get("client_id", "")
    password = form.get("client_secret", "")
    method = "client_secret_post" if "client_secret" in form else "none"
    if authorization:
        scheme, _, encoded = authorization.partition(" ")
        if scheme.lower() != "basic" or "client_secret" in form:
            raise ValueError("invalid_client")
        try:
            identity, _, password = (
                base64.b64decode(encoded, validate=True).decode("ascii").partition(":")
            )
        except ValueError as exc:
            raise ValueError("invalid_client") from exc
        if client_id and identity != client_id:
            raise ValueError("invalid_client")
        client_id = identity
        method = "client_secret_basic"
    client = repo.oauth_client(client_id, issuer)
    if (
        not client
        or method != client["method"]
        or (
            method != "none"
            and not secrets.compare_digest(client["secret_hash"], _digest(password))
        )
    ):
        raise ValueError("invalid_client")
    return client


def exchange(
    repo: ForumRepository,
    issuer: str,
    form: dict[str, str],
    authorization: str,
    *,
    revoke: bool = False,
) -> Data:
    """Called within BEGIN IMMEDIATE. Replay revocations must commit on error."""
    client = _client(repo, issuer, form, authorization)
    client_id = client["id"]
    now = int(time.time())
    if revoke:
        if not form.get("token"):
            raise ValueError("invalid_request")
        family = repo.token_grant(_digest(form["token"]), client_id)
        if family:
            repo.revoke_oauth_family(family, client_id)
        return {}
    if form.get("resource") != issuer + RESOURCE:
        raise ValueError("invalid_target")
    grant_type = form.get("grant_type")
    if grant_type == "authorization_code":
        digest = _digest(form.get("code", ""))
        row = repo.oauth_code(digest, client_id, now)
        verifier = form.get("code_verifier", "")
        if not row or not re.fullmatch(r"[a-zA-Z0-9._~-]{43,128}", verifier):
            raise ValueError("invalid_grant")
        details = json.loads(row["details"])
        challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
            .rstrip(b"=")
            .decode()
        )
        if details["redirect"] != form.get("redirect_uri") or not secrets.compare_digest(
            details["challenge"], challenge
        ):
            raise ValueError("invalid_grant")
        if row["grant_id"]:
            repo.revoke_oauth_family(row["grant_id"], client_id)
            return {"error": "invalid_grant"}
        cid, mid, uid = details["cid"], details["mid"], row["user_id"]
        _check_owner(repo, cid, mid, uid)
        scope = details["scope"]
        deadline = now + 30 * 86400 if client["refresh_allowed"] else now + 3600
        host = urlsplit(details["redirect"]).netloc
        label = f"{client['name']} · {host}"
        grant_id = repo.create_agent_grant(
            cid, mid, uid, label, scope, _digest(_opaque()), deadline
        )
        repo.redeem_code(digest, grant_id)
        repo.create_staff_audit_event(
            cid,
            mid,
            capability="manage_navigation",
            target_family="agent_grant",
            target_id=grant_id,
            action="oauth_connect",
            outcome="accepted",
        )
    elif grant_type == "refresh_token":
        digest = _digest(form.get("refresh_token", ""))
        grant = repo.oauth_refresh(digest, client_id, now)
        if not grant:
            raise ValueError("invalid_grant")
        grant_id = grant["id"]
        if grant["rotated"]:
            repo.revoke_oauth_family(grant_id, client_id)
            return {"error": "invalid_grant"}
        cid, mid, uid = grant["community_id"], grant["membership_id"], grant["user_id"]
        _check_owner(repo, cid, mid, uid)
        scope = grant["scope"]
        deadline = grant["expires"]
        if "scope" in form and _scopes(form["scope"]) != _scope_names(scope):
            raise ValueError("invalid_scope")
        repo.rotate_refresh(digest)
    else:
        raise ValueError("unsupported_grant_type")
    access = "eb_at_" + _opaque()
    refresh = "eb_rt_" + _opaque() if client["refresh_allowed"] else None
    expires = min(now + 3600, deadline)
    repo.save_tokens(
        _digest(access), _digest(refresh) if refresh else None, client_id, cid, grant_id, expires
    )
    result: Data = {
        "access_token": access,
        "token_type": "Bearer",
        "expires_in": expires - now,
        "scope": _scope_names(scope),
    }
    if refresh:
        result["refresh_token"] = refresh
    return result


def _scope_names(scope: str) -> str:
    return " ".join(SCOPES) if scope == "propose" else READ
