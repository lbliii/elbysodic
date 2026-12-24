"""Exercise OAuth grants across account, tenant, browser and client boundaries."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import re
import secrets
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
from chirp.testing import TestClient

from elbysodic.db.seed import resolve_seed_persona
from elbysodic.services import create_services, oauth
from elbysodic.services.agents import BoardAgent
from elbysodic.services.auth import SESSION_COOKIE, RequestLogin
from elbysodic.web import create_app

ORIGIN = "https://app.example"
RESOURCE = ORIGIN + "/mcp/admin"
REDIRECT = "https://client.example/complete?client=orbit"


def test_grants_require_fresh_consent_and_rotate() -> None:
    services = create_services(":memory:")
    repo = services.repo
    staff = resolve_seed_persona(repo, "harbor_director")
    other = resolve_seed_persona(repo, "hp_director")

    def login(email: str) -> RequestLogin:
        session, _ = services.login(email, "password")
        return RequestLogin(repo.get_user_session(session.session_id), session.user, session.token)

    director = login(staff.user.email)
    writer = login("simon@example.com")
    second = login(staff.user.email)
    verifier = secrets.token_urlsafe(38)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    )
    with repo.transaction():
        client = oauth.register(
            repo,
            ORIGIN,
            {
                "redirect_uris": [REDIRECT],
                "client_name": "Atlas",
                "grant_types": ["authorization_code", "refresh_token"],
            },
        )
        params = {
            "redirect_uri": REDIRECT,
            "client_id": client["client_id"],
            "resource": RESOURCE,
            "response_type": "code",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": "one & two",
        }
        for invalid in [
            {"redirect_uri": REDIRECT + "x"},
            {"resource": "https://elsewhere.example/mcp/admin"},
            {"code_challenge_method": "plain"},
            {"scope": "boards:read publish"},
        ]:
            with pytest.raises(ValueError, match="invalid_"):
                oauth.consent(repo, ORIGIN, director, params | invalid)
        assert not oauth.consent(repo, ORIGIN, writer, params)["choices"]
        panel = oauth.consent(repo, ORIGIN, director, params)
        ids = {c["id"] for c in panel["choices"]}
        assert staff.membership.id in ids
        assert other.membership.id in ids
        assert services.seed.membership.id not in ids
        mid = str(other.membership.id)
        for user in (second, writer):
            with pytest.raises(ValueError, match="invalid_request"):
                oauth.decide(repo, ORIGIN, user, panel["ticket"], "connect", mid, "inspect")
        with pytest.raises(ValueError, match="invalid_scope"):
            oauth.decide(repo, ORIGIN, director, panel["ticket"], "connect", mid, "propose")
        forged = oauth.consent(repo, ORIGIN, director, params)
        with pytest.raises(ValueError, match="invalid_scope"):
            oauth.decide(
                repo,
                ORIGIN,
                director,
                forged["ticket"],
                "connect",
                str(services.seed.membership.id),
                "inspect",
            )
        panel = oauth.consent(repo, ORIGIN, director, params)
        cancel = oauth.decide(repo, ORIGIN, director, panel["ticket"], "deny", "", "")
        assert parse_qs(urlsplit(cancel).query) == {
            "client": ["orbit"],
            "state": ["one & two"],
            "error": ["access_denied"],
            "iss": [ORIGIN],
        }
        with pytest.raises(ValueError, match="invalid_request"):
            oauth.decide(repo, ORIGIN, director, panel["ticket"], "connect", mid, "inspect")
        stale = oauth.consent(repo, ORIGIN, director, params)
        repo.connection.execute("UPDATE oauth_requests SET expires=0")
        with pytest.raises(ValueError, match="invalid_request"):
            oauth.decide(repo, ORIGIN, director, stale["ticket"], "connect", mid, "inspect")
        basic = (
            "Basic "
            + base64.b64encode(f"{client['client_id']}:{client['client_secret']}".encode()).decode()
        )

        def issue() -> dict[str, str]:
            panel = oauth.consent(repo, ORIGIN, director, params)
            target = oauth.decide(
                repo, ORIGIN, director, panel["ticket"], "connect", mid, "inspect"
            )
            return {
                "grant_type": "authorization_code",
                "code": parse_qs(urlsplit(target).query)["code"][0],
                "code_verifier": verifier,
                "redirect_uri": REDIRECT,
                "resource": RESOURCE,
            }

        form = issue()
        for wrong in [
            {"redirect_uri": REDIRECT + "!"},
            {"code_verifier": secrets.token_urlsafe(32)},
            {"resource": "https://elsewhere.example"},
        ]:
            with pytest.raises(ValueError, match="invalid_"):
                oauth.exchange(repo, ORIGIN, form | wrong, basic)
        with pytest.raises(ValueError, match="invalid_client"):
            oauth.exchange(repo, ORIGIN, form, "")
        original = oauth.exchange(repo, ORIGIN, form, basic)
        assert original["scope"] == "boards:read"
        header = "Bearer " + original["access_token"]
        agent = BoardAgent.authenticate(repo, header, ORIGIN)
        assert agent.cid == other.community.id
        assert [t["name"] for t in agent.tools()] == ["list_boards"]
        with pytest.raises(PermissionError):
            BoardAgent.authenticate(repo, header, "https://other.example")
        assert oauth.exchange(repo, ORIGIN, form, basic) == {"error": "invalid_grant"}
        with pytest.raises(PermissionError):
            BoardAgent.authenticate(repo, header, ORIGIN)
        original = oauth.exchange(repo, ORIGIN, issue(), basic)
        refresh = {
            "grant_type": "refresh_token",
            "resource": RESOURCE,
            "refresh_token": original["refresh_token"],
        }
        with pytest.raises(ValueError, match="invalid_scope"):
            oauth.exchange(repo, ORIGIN, refresh | {"scope": "boards:read boards:propose"}, basic)
        new = oauth.exchange(repo, ORIGIN, refresh, basic)
        assert new["refresh_token"] != original["refresh_token"]
        with pytest.raises(PermissionError):
            BoardAgent.authenticate(repo, "Bearer " + original["access_token"], ORIGIN)
        header = "Bearer " + new["access_token"]
        assert BoardAgent.authenticate(repo, header, ORIGIN).cid == other.community.id
        assert oauth.exchange(repo, ORIGIN, refresh, basic) == {"error": "invalid_grant"}
        with pytest.raises(PermissionError):
            BoardAgent.authenticate(repo, header, ORIGIN)
        active = oauth.exchange(repo, ORIGIN, issue(), basic)
        oauth.exchange(repo, ORIGIN, {"token": active["refresh_token"]}, basic, revoke=True)
        with pytest.raises(PermissionError):
            BoardAgent.authenticate(repo, "Bearer " + active["access_token"], ORIGIN)
        dump = str(list(repo.connection.iterdump()))
        for value in [
            form["code"],
            client["client_secret"],
            active["refresh_token"],
            active["access_token"],
            verifier,
            panel["ticket"],
        ]:
            assert value not in dump
    services.close()


def test_discovery_and_browser_consent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ELBYSODIC_OAUTH_ORIGIN", ORIGIN)

    async def run() -> None:
        services = create_services(":memory:")
        session, _ = services.login("writer@example.com", "password")
        cookie = {"Cookie": f"{SESSION_COOKIE}={session.token}"}
        app = create_app(debug=False, services=services)
        async with TestClient(app) as client:
            headers = {"Content-Type": "application/json"}
            rpc = await client.post(
                "/mcp/admin",
                headers={**headers, **cookie},
                body=b'{"jsonrpc":"2.0","method":"tools/list","id":1}',
            )
            assert rpc.status == 401
            assert "resource_metadata" in str(rpc.headers)
            doc = await client.get("/.well-known/oauth-protected-resource/mcp/admin")
            assert json.loads(doc.text)["resource"] == RESOURCE
            server = await client.get("/.well-known/oauth-authorization-server")
            assert json.loads(server.text)["code_challenge_methods_supported"] == ["S256"]
            for uri in [
                "http://external.example/cb",
                "https://a.example@evil.example",
                "javascript:alert(1)",
                "https://host/cb#foo",
                "https://host/cb?state=other",
            ]:
                res = await client.post(
                    "/oauth/register",
                    headers=headers,
                    body=json.dumps({"redirect_uris": [uri]}).encode(),
                )
                assert res.status == 400
            res = await client.post(
                "/oauth/register",
                headers=headers,
                body=json.dumps(
                    {"redirect_uris": [REDIRECT], "token_endpoint_auth_method": "none"}
                ).encode(),
            )
            assert res.status == 201
            assert "client_secret" not in res.text
            info = json.loads(res.text)
            params = {
                "client_id": info["client_id"],
                "resource": RESOURCE,
                "redirect_uri": REDIRECT,
                "response_type": "code",
                "code_challenge_method": "S256",
                "code_challenge": secrets.token_urlsafe(32),
            }
            url = "/oauth/authorize?" + urlencode(params)
            consent = await client.get(url, headers=cookie)
            assert consent.status == 200
            assert "no-store" in str(consent.headers)
            assert (
                "x-men-apocalypse" not in consent.text.split('id="realm"')[1].split("</select>")[0]
            )
            assert "harbor-society" in consent.text
            assert "hp-universe" in consent.text
            assert "Read and propose edits" not in consent.text
            match = re.search('name="ticket" value="([^"]+)"', consent.text)
            assert match
            request = {"ticket": match[1], "intent": "deny"}
            denied = await client.post(
                "/oauth/authorize",
                headers={
                    **cookie,
                    "Content-Type": "application/x-www-form-urlencoded",
                    "X-CSRF-Token": "wrong",
                },
                body=urlencode(request).encode(),
            )
            assert denied.status == 403
            cancelled = await client.post(
                "/oauth/authorize",
                headers={**cookie, "Content-Type": "application/x-www-form-urlencoded"},
                body=urlencode(request).encode(),
            )
            assert cancelled.status == 303
            assert "access_denied" in str(cancelled.headers)
            replay = await client.post(
                "/oauth/authorize",
                headers={**cookie, "Content-Type": "application/x-www-form-urlencoded"},
                body=urlencode(request).encode(),
            )
            assert replay.status == 400
        services.close()

    asyncio.run(run())
