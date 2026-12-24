"""Recover global accounts without changing any local membership, character or post."""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass

from elbysodic.db.repositories import account_recovery as storage
from elbysodic.db.repository import ForumRepository
from elbysodic.services.auth import (
    RequestLogin,
    hash_password,
    session_for_session_token,
    verify_password,
)


@dataclass(frozen=True, slots=True)
class AccountProtection:
    issued: str
    browsers: list[storage.BrowserSession]
    can_generate: bool


def protection(repo: ForumRepository, login: RequestLogin) -> AccountProtection:
    stored = login.user.password_hash
    return AccountProtection(
        issued=storage.issued_date(repo, login.user.id),
        browsers=storage.active_browsers(repo, login.user.id, login.session.id),
        can_generate=stored != "dev-password-hash",
    )


def _digest(code: str) -> str:
    normalized = "".join(code.split()).replace("-", "").lower()
    return hashlib.sha256(b"elbysodic:account-rescue:v1:" + normalized.encode()).hexdigest()


def _check_session(repo: ForumRepository, login: RequestLogin) -> None:
    current = session_for_session_token(repo, login.token)
    if current is None or current.id != login.session.id or current.user_id != login.user.id:
        raise PermissionError("Sign in again before updating your account.")


def issue_code(repo: ForumRepository, login: RequestLogin, password: str) -> str:
    expected = login.user.password_hash
    if expected == "dev-password-hash" or not verify_password(password, expected):
        raise PermissionError("Check your current password and try again.")
    # 128 random bits, grouped for offline transcription. Only the digest survives.
    raw = secrets.token_hex(16)
    code = "-".join(raw[i : i + 4] for i in range(0, len(raw), 4))
    with repo.transaction():
        _check_session(repo, login)
        if repo.get_user(login.user.id).password_hash != expected:
            raise PermissionError("Sign in again before updating your account.")
        storage.replace_code(repo, login.user.id, _digest(code))
    return code


def sign_out_everywhere(repo: ForumRepository, login: RequestLogin) -> None:
    with repo.transaction():
        _check_session(repo, login)
        storage.end_sessions(repo, login.user.id)


def reset_password(
    repo: ForumRepository, email: str, code: str, password: str, confirmation: str
) -> None:
    if not 15 <= len(password) <= 256 or not password.strip():
        raise ValueError("Choose a password between 15 and 256 characters.")
    if password != confirmation:
        raise ValueError("The two passwords must match.")
    invalid = "Check the email and recovery code. Used or replaced codes no longer work."
    digest = _digest(code)
    user_id = storage.matching_account(repo, email.strip().lower(), digest)
    if user_id is None:
        raise ValueError(invalid)
    # Keep password hashing outside the write lock. A concurrent use or replacement
    # must still win at the conditional delete before any credential is changed.
    new_hash = hash_password(password)
    with repo.transaction():
        if not storage.consume_code(repo, user_id, digest):
            raise ValueError(invalid)
        user = repo.get_user(user_id)
        if not repo.update_user_password_hash(
            user_id, expected_hash=user.password_hash, new_hash=new_hash
        ):
            raise ValueError(invalid)
        storage.disconnect_credentials(repo, user_id)
