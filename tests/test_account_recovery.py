"""A single offline key restores an existing global account without a realm role change."""

import asyncio
import re
import secrets
from types import SimpleNamespace
from urllib.parse import urlencode

import pytest
from chirp.testing import TestClient

from elbysodic.db.repositories import account_recovery as storage
from elbysodic.services import account_recovery, create_services
from elbysodic.services.auth import SESSION_COOKIE, request_login, session_for_session_token
from elbysodic.services.forum import bootstrap_first_realm
from elbysodic.web import create_app


@pytest.fixture
def realm(tmp_path, monkeypatch):
    monkeypatch.setenv("ELBYSODIC_ENV", "production")
    monkeypatch.setenv("ELBYSODIC_DEMO_MODE", "0")
    monkeypatch.setenv("ELBYSODIC_AUTO_SEED_DEMO", "0")
    monkeypatch.setenv("ELBYSODIC_SECRET_KEY", secrets.token_hex(32))
    monkeypatch.setenv("ELBYSODIC_ALLOWED_HOSTS", "*")
    path = tmp_path / "private.sqlite3"
    initial = secrets.token_hex(24)
    setup = bootstrap_first_realm(
        path,
        realm_name="Haven",
        realm_slug="haven",
        director_email="staff@example.com",
        director_password=initial,
        director_username="keeper",
        director_display_name="Keeper",
    )
    services = create_services(path, seed_demo=False)
    try:
        yield services, setup, initial
    finally:
        services.close()


def _start(services, email, initial):
    session, _ = services.login(email, initial)
    login = request_login(services.repo, SimpleNamespace(cookies={SESSION_COOKIE: session.token}))
    assert login is not None
    return login


def test_recovery_rotation_single_use_and_revocation(realm):
    services, setup, initial = realm
    repo = services.repo
    email = setup.user.email
    primary = _start(services, email, initial)
    other = _start(services, email, initial)
    repo.create_user_passkey_credential(
        setup.user.id, credential_id=b"device", public_key=b"public", sign_count=0
    )
    digest = secrets.token_hex(32)
    with repo.transaction():
        repo.create_agent_grant(
            setup.community.id, setup.membership.id, setup.user.id, "Drafts", "propose", digest, 100
        )
    with pytest.raises(PermissionError):
        account_recovery.issue_code(repo, primary, secrets.token_hex(8))
    replaced = account_recovery.issue_code(repo, primary, initial)
    current = account_recovery.issue_code(repo, primary, initial)
    state = account_recovery.protection(repo, primary)
    assert len(state.browsers) == 2
    assert state.issued
    assert current not in repr(state)
    record = repo.connection.execute("SELECT digest FROM account_recovery_codes").fetchone()
    assert record
    assert record[0] != current.replace("-", "")
    new = secrets.token_hex(24)
    for user, code in [(email, replaced), ("missing@example.com", current)]:
        with pytest.raises(ValueError, match="Check the email"):
            account_recovery.reset_password(repo, user, code, new, new)
    with pytest.raises(ValueError, match="match"):
        account_recovery.reset_password(repo, email, current, new, new + "x")
    account_recovery.reset_password(repo, email, current.upper(), new, new)
    with pytest.raises(ValueError, match="Check the email"):
        account_recovery.reset_password(repo, email, current, new, new)
    assert session_for_session_token(repo, primary.token) is None
    assert session_for_session_token(repo, other.token) is None
    with pytest.raises(PermissionError):
        account_recovery.issue_code(repo, primary, initial)
    assert not repo.list_user_passkey_credentials(setup.user.id)
    with pytest.raises(PermissionError):
        repo.active_agent_grant(digest, 10)
    with pytest.raises(PermissionError):
        services.login(email, initial)
    login, identity = services.login(email, new)
    assert login.user.id == setup.user.id
    assert identity.membership_id == setup.membership.id
    assert repo.get_membership(setup.community.id, identity.membership_id).role_id == setup.role.id


def test_failed_recovery_preserves_original_credentials(realm, monkeypatch):
    services, setup, initial = realm
    login = _start(services, setup.user.email, initial)
    code = account_recovery.issue_code(services.repo, login, initial)

    def fail(repo, user_id):
        storage.end_sessions(repo, user_id)
        raise RuntimeError("interrupted")

    new = secrets.token_hex(24)
    with monkeypatch.context() as m:
        m.setattr(storage, "disconnect_credentials", fail)
        with pytest.raises(RuntimeError, match="interrupted"):
            account_recovery.reset_password(services.repo, setup.user.email, code, new, new)
    assert session_for_session_token(services.repo, login.token)
    assert services.repo.get_user(setup.user.id).password_hash == setup.user.password_hash
    account_recovery.reset_password(services.repo, setup.user.email, code, new, new)


def _cookies(response):
    pairs = [v.split(";", 1)[0] for key, v in response.headers if key.lower() == "set-cookie"]
    return dict(pair.split("=", 1) for pair in pairs)


def _headers(cookies):
    return {
        "Cookie": "; ".join(f"{name}={value}" for name, value in cookies.items()),
        "Content-Type": "application/x-www-form-urlencoded",
    }


def _form(response, **fields):
    match = re.search(r'name="_csrf_token" value="([^"]+)"', response.text)
    assert match
    return urlencode(dict(fields, _csrf_token=match[1])).encode()


def test_rescue_pages_require_csrf_hide_code_and_keep_sessions_private(realm):
    services, setup, initial = realm
    app = create_app(debug=False, services=services)

    async def run():
        login = _start(services, setup.user.email, initial)
        cookies = {SESSION_COOKIE: login.token}
        async with TestClient(app) as client:
            identity = await client.get("/identity", headers=_headers(cookies))
            assert "Generate code" in identity.text
            assert "This session" in identity.text
            cookies.update(_cookies(identity))
            protected = await client.post(
                "/login/protect",
                headers=_headers(cookies),
                body=_form(identity, intent="generate", current_password=initial),
            )
            assert protected.status == 200
            assert any(
                k.lower() == "cache-control" and "no-store" in v for k, v in protected.headers
            )
            match = re.search(r'<code id="recovery-code">([^<]+)</code>', protected.text)
            assert match
            code = match[1]
            assert initial not in protected.text
            later = await client.get("/identity", headers=_headers(cookies))
            assert code not in later.text
            assert "Replace code" in later.text
            guest = await client.get("/login/recover")
            assert guest.status == 200
            new = secrets.token_hex(24)
            reset = {
                "email": setup.user.email,
                "recovery_code": code,
                "new_password": new,
                "confirm_password": new,
            }
            missing_csrf = await client.post(
                "/login/recover", headers=_headers(_cookies(guest)), body=urlencode(reset).encode()
            )
            assert missing_csrf.status == 403
            result = await client.post(
                "/login/recover", headers=_headers(_cookies(guest)), body=_form(guest, **reset)
            )
            assert result.status == 303
            assert any(k.lower() == "location" and v == "/login" for k, v in result.headers)
            success = await client.get("/login", headers=_headers(_cookies(result)))
            assert "Password reset." in success.text
            assert code not in success.text
            assert new not in success.text
            stale = await client.get("/identity", headers=_headers(cookies))
            assert stale.status == 302
            current = _start(services, setup.user.email, new)
            elsewhere = _start(services, setup.user.email, new)
            cookies = {SESSION_COOKIE: current.token}
            identity = await client.get("/identity", headers=_headers(cookies))
            cookies.update(_cookies(identity))
            ended = await client.post(
                "/login/protect",
                body=_form(identity, intent="signout_all"),
                headers=_headers(cookies),
            )
            assert ended.status == 303
            assert session_for_session_token(services.repo, current.token) is None
            assert session_for_session_token(services.repo, elsewhere.token) is None

    asyncio.run(run())


def test_recovery_during_login_retires_session_before_cookie(realm, monkeypatch):
    services, setup, initial = realm
    repo = services.repo
    login = _start(services, setup.user.email, initial)
    code = account_recovery.issue_code(repo, login, initial)
    new = secrets.token_hex(24)
    original = repo.create_user_session
    pending = []

    def issue(*args, **kwargs):
        account_recovery.reset_password(repo, setup.user.email, code, new, new)
        session = original(*args, **kwargs)
        pending.append(session.id)
        return session

    monkeypatch.setattr(repo, "create_user_session", issue)
    with pytest.raises(PermissionError):
        services.login(setup.user.email, initial)
    assert repo.get_user_session(pending[0]).revoked_at
