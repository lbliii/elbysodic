"""Small local authentication helpers for seed and browser QA flows."""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Protocol

from chirp.security.passwords import hash_password as _hash_current_password
from chirp.security.passwords import needs_rehash as _current_password_needs_rehash
from chirp.security.passwords import verify_login as _verify_current_login
from chirp.security.passwords import verify_password as _verify_current_password

from elbysodic.domain.models import User, UserSession

SESSION_COOKIE = "elbysodic_session"
REQUEST_LOGIN_CACHE_KEY = "elbysodic.request_login"
SESSION_TTL = timedelta(days=30)
HASH_SCHEME = "pbkdf2_sha256"
HASH_ITERATIONS = 210_000
SEED_LOGIN_PHRASE = "password"
ENVIRONMENT_ENV = "ELBYSODIC_ENV"
DEMO_MODE_ENV = "ELBYSODIC_DEMO_MODE"
PRODUCTION_ENVS = frozenset({"production", "prod", "staging"})
MIN_PRODUCTION_SECRET_KEY_LENGTH = 32


class AuthRepository(Protocol):
    def get_user_by_email(self, email: str) -> User: ...

    def get_user(self, user_id: int) -> User: ...

    def update_user_password_hash(
        self,
        user_id: int,
        *,
        expected_hash: str,
        new_hash: str,
    ) -> bool: ...

    def create_user_session(
        self,
        user_id: int,
        token_hash: str,
        *,
        expires_at: str | None = None,
    ) -> UserSession: ...

    def update_user_session_identity(
        self,
        session_id: int,
        *,
        community_id: int,
        membership_id: int,
    ) -> UserSession: ...

    def get_user_session_by_token_hash(self, token_hash: str) -> UserSession: ...

    def touch_user_session(self, session_id: int) -> UserSession: ...

    def revoke_user_session_by_token_hash(self, token_hash: str) -> None: ...


class SessionLookupRepository(Protocol):
    def get_user(self, user_id: int) -> User: ...

    def get_user_session_by_token_hash(self, token_hash: str) -> UserSession: ...

    def touch_user_session(self, session_id: int) -> UserSession: ...


@dataclass(frozen=True, slots=True)
class LoginSession:
    session_id: int
    user: User
    token: str
    expires_at: str


@dataclass(frozen=True, slots=True)
class RequestLogin:
    """One validated global-account login bound to the current request."""

    session: UserSession
    user: User
    token: str


@dataclass(frozen=True, slots=True)
class AuthTrustDiagnostic:
    code: str
    severity: str
    surface: str
    message: str
    recommended_fix: str
    production_blocking: bool
    local_development_exception: bool = False


@dataclass(frozen=True, slots=True)
class AuthTrustPosture:
    environment: str
    production: bool
    demo_mode_enabled: bool
    seed_passwords_enabled: bool
    secret_key_configured: bool
    secret_key_meets_minimum: bool
    session_cookie_name: str
    session_ttl_days: int
    development_identity_allowed: bool
    session_required_for_app_routes: bool

    @property
    def warnings(self) -> tuple[str, ...]:
        return tuple(diagnostic.message for diagnostic in self.warning_diagnostics)

    @property
    def warning_diagnostics(self) -> tuple[AuthTrustDiagnostic, ...]:
        return tuple(
            diagnostic
            for diagnostic in self.diagnostics
            if diagnostic.severity in {"blocker", "warning"}
            or diagnostic.code == "auth.development_identity.shortcuts"
        )

    @property
    def diagnostics(self) -> tuple[AuthTrustDiagnostic, ...]:
        diagnostics: list[AuthTrustDiagnostic] = []
        production_launch = self.environment in {"production", "prod"}
        if self.production and not self.secret_key_meets_minimum:
            diagnostics.append(
                AuthTrustDiagnostic(
                    code="auth.secret_key.too_short",
                    severity="blocker",
                    surface="session secret",
                    message="production secret key is missing or too short",
                    recommended_fix=(
                        "Set ELBYSODIC_SECRET_KEY to a random value with at least "
                        "32 characters before serving a shared environment."
                    ),
                    production_blocking=True,
                )
            )
        else:
            diagnostics.append(
                AuthTrustDiagnostic(
                    code="auth.secret_key.configured",
                    severity="ok",
                    surface="session secret",
                    message="session secret posture is acceptable for this environment",
                    recommended_fix="No action needed for the current environment.",
                    production_blocking=False,
                )
            )
        if self.production and self.demo_mode_enabled:
            diagnostics.append(
                AuthTrustDiagnostic(
                    code="auth.demo_mode.seed_passwords",
                    severity="warning",
                    surface="demo login",
                    message="production demo mode accepts seeded demo passwords",
                    recommended_fix=(
                        "Unset ELBYSODIC_DEMO_MODE for a real production launch; keep it "
                        "only for staging or seeded demo rehearsals."
                    ),
                    production_blocking=production_launch,
                    local_development_exception=self.environment == "staging",
                )
            )
        if not self.production and self.development_identity_allowed:
            diagnostics.append(
                AuthTrustDiagnostic(
                    code="auth.development_identity.shortcuts",
                    severity="note",
                    surface="local identity",
                    message="development identity shortcuts are enabled",
                    recommended_fix=(
                        "Accept this only for local development; use production or staging "
                        "environment mode before shared smoke runs."
                    ),
                    production_blocking=False,
                    local_development_exception=True,
                )
            )
        diagnostics.extend(
            (
                AuthTrustDiagnostic(
                    code="auth.secure_cookies.expected",
                    severity="ok" if self.production else "note",
                    surface="session cookie",
                    message=(
                        "secure session cookies are expected in production-like app configuration"
                        if self.production
                        else "local development may use non-secure cookies"
                    ),
                    recommended_fix=(
                        "Run shared deployments with ELBYSODIC_ENV=production or staging "
                        "and debug disabled so session cookies are Secure, HttpOnly, and "
                        "SameSite=Lax."
                    ),
                    production_blocking=False,
                    local_development_exception=not self.production,
                ),
                AuthTrustDiagnostic(
                    code="auth.csrf.configured",
                    severity="ok",
                    surface="mutating forms",
                    message="server-rendered mutating forms use Chirp CSRF middleware",
                    recommended_fix=(
                        "Keep POST forms rendering csrf_field() and keep CSRF middleware "
                        "enabled in the app factory."
                    ),
                    production_blocking=False,
                ),
                AuthTrustDiagnostic(
                    code="auth.forwarded_headers.not_trusted",
                    severity="ok",
                    surface="request origin",
                    message="login trust decisions do not depend on spoofable forwarded headers",
                    recommended_fix=(
                        "Do not add forwarded-header trust without pairing it with proxy "
                        "configuration and security tests."
                    ),
                    production_blocking=False,
                ),
                AuthTrustDiagnostic(
                    code="auth.invite_only.entry",
                    severity="ok",
                    surface="writer entry",
                    message="public self-registration is not part of the current auth posture",
                    recommended_fix=(
                        "Keep new writer entry behind request-access and invitation flows "
                        "until a separate registration policy is approved."
                    ),
                    production_blocking=False,
                ),
                AuthTrustDiagnostic(
                    code="auth.deployment_environment",
                    severity="ok",
                    surface="deployment mode",
                    message=f"auth posture evaluated for {self.environment or 'development'}",
                    recommended_fix=(
                        "Use ELBYSODIC_ENV=production for production and staging for "
                        "shared seeded smoke rehearsals."
                    ),
                    production_blocking=False,
                    local_development_exception=not self.production,
                ),
            )
        )
        return tuple(diagnostics)


def auth_trust_posture() -> AuthTrustPosture:
    env = (os.environ.get(ENVIRONMENT_ENV) or "development").strip().lower()
    production = env in PRODUCTION_ENVS
    demo_mode = _truthy_env(os.environ.get(DEMO_MODE_ENV))
    secret_key = (os.environ.get("ELBYSODIC_SECRET_KEY") or "").strip()
    return AuthTrustPosture(
        environment=env,
        production=production,
        demo_mode_enabled=demo_mode,
        seed_passwords_enabled=seed_passwords_enabled(),
        secret_key_configured=bool(secret_key),
        secret_key_meets_minimum=len(secret_key) >= MIN_PRODUCTION_SECRET_KEY_LENGTH,
        session_cookie_name=SESSION_COOKIE,
        session_ttl_days=SESSION_TTL.days,
        development_identity_allowed=not production,
        session_required_for_app_routes=production,
    )


def format_auth_trust_posture(posture: AuthTrustPosture) -> str:
    lines = [
        "auth trust posture",
        f"environment: {posture.environment}",
        f"production: {_yes_no(posture.production)}",
        f"demo_mode_enabled: {_yes_no(posture.demo_mode_enabled)}",
        f"seed_passwords_enabled: {_yes_no(posture.seed_passwords_enabled)}",
        f"secret_key_configured: {_yes_no(posture.secret_key_configured)}",
        f"secret_key_meets_minimum: {_yes_no(posture.secret_key_meets_minimum)}",
        f"session_cookie: {posture.session_cookie_name}",
        f"session_ttl_days: {posture.session_ttl_days}",
        f"development_identity_allowed: {_yes_no(posture.development_identity_allowed)}",
        f"session_required_for_app_routes: {_yes_no(posture.session_required_for_app_routes)}",
    ]
    if posture.warnings:
        lines.append("warnings:")
        lines.extend(
            (
                "- "
                f"[{diagnostic.code}] {diagnostic.severity}; "
                f"surface: {diagnostic.surface}; "
                f"production_blocking: {_yes_no(diagnostic.production_blocking)}; "
                f"local_dev_exception: {_yes_no(diagnostic.local_development_exception)}; "
                f"message: {diagnostic.message}; "
                f"fix: {diagnostic.recommended_fix}"
            )
            for diagnostic in posture.warning_diagnostics
        )
    return "\n".join(lines) + "\n"


def hash_password(password: str) -> str:
    """Hash a new real password with argon2id."""

    return _hash_argon2id(password)


def _hash_argon2id(password: str) -> str:
    password_hash = _hash_current_password(password)
    if not password_hash.startswith("$argon2id$"):
        raise RuntimeError("argon2id password hashing is unavailable")
    return password_hash


def _hash_legacy_pbkdf2(password: str, *, salt: str | None = None) -> str:
    normalized_salt = salt or secrets.token_urlsafe(16)
    derived = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        normalized_salt.encode("utf-8"),
        HASH_ITERATIONS,
    )
    digest = base64.urlsafe_b64encode(derived).decode("ascii").rstrip("=")
    return f"{HASH_SCHEME}${HASH_ITERATIONS}${normalized_salt}${digest}"


def verify_password(password: str, stored_hash: str) -> bool:
    if stored_hash == "dev-password-hash":
        if not seed_passwords_enabled():
            return False
        return hmac.compare_digest(password, SEED_LOGIN_PHRASE)
    if stored_hash.startswith(f"{HASH_SCHEME}$"):
        return _verify_legacy_pbkdf2(password, stored_hash)
    if not stored_hash.startswith(("$argon2", "$scrypt$")):
        return False
    try:
        return _verify_current_password(password, stored_hash)
    except RuntimeError, ValueError:
        return False


def _verify_login_password(password: str, stored_hash: str | None) -> bool:
    """Verify one login attempt, including Chirp's unknown-user decoy path."""

    if stored_hash is None:
        try:
            return _verify_current_login(password, None)
        except RuntimeError, ValueError:
            return False
    if stored_hash == "dev-password-hash" or stored_hash.startswith(f"{HASH_SCHEME}$"):
        return verify_password(password, stored_hash)
    if not stored_hash.startswith(("$argon2", "$scrypt$")):
        return False
    try:
        return _verify_current_login(password, stored_hash)
    except RuntimeError, ValueError:
        return False


def _verify_password_and_upgrade(
    password: str,
    stored_hash: str | None,
) -> tuple[bool, str | None]:
    if not _verify_login_password(password, stored_hash) or stored_hash is None:
        return False, None
    if stored_hash == "dev-password-hash":
        return True, None
    if stored_hash.startswith(f"{HASH_SCHEME}$"):
        return True, _hash_argon2id(password)
    if _current_password_needs_rehash(stored_hash, upgrade_algorithm=True):
        return True, _hash_argon2id(password)
    return True, None


def _verify_legacy_pbkdf2(password: str, stored_hash: str) -> bool:
    parts = stored_hash.split("$")
    if len(parts) != 4 or parts[0] != HASH_SCHEME:
        return False
    _scheme, raw_iterations, salt, expected = parts
    try:
        iterations = int(raw_iterations)
        derived = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt.encode("utf-8"),
            iterations,
        )
    except OverflowError, ValueError:
        return False
    actual = base64.urlsafe_b64encode(derived).decode("ascii").rstrip("=")
    return hmac.compare_digest(actual, expected)


def seed_passwords_enabled() -> bool:
    env = (os.environ.get(ENVIRONMENT_ENV) or "development").strip().lower()
    if env not in PRODUCTION_ENVS:
        return True
    return _truthy_env(os.environ.get(DEMO_MODE_ENV))


def create_login_session(repo: AuthRepository, email: str, password: str) -> LoginSession:
    normalized_email = email.strip().lower()
    if not normalized_email or not password:
        raise PermissionError("email and password are required")
    try:
        user: User | None = repo.get_user_by_email(normalized_email)
    except LookupError:
        user = None
    verified, replacement = _verify_password_and_upgrade(
        password,
        user.password_hash if user is not None else None,
    )
    if not verified or user is None:
        raise PermissionError("email or password is incorrect")
    if replacement is not None:
        updated = repo.update_user_password_hash(
            user.id,
            expected_hash=user.password_hash,
            new_hash=replacement,
        )
        user = repo.get_user(user.id)
        if not updated and not verify_password(password, user.password_hash):
            raise PermissionError("email or password is incorrect")
    session = _create_session_for_user(repo, user)
    # A password reset can finish during verification. In that case its sweep
    # may predate this session, so retire it before publishing the cookie.
    if repo.get_user(user.id).password_hash != user.password_hash:
        repo.revoke_user_session_by_token_hash(session_token_hash(session.token))
        raise PermissionError("email or password is incorrect")
    return session


def create_passkey_login_session(repo: AuthRepository, user_id: int) -> LoginSession:
    """Create an app session for a user already verified by a passkey ceremony.

    The WebAuthn assertion is the credential check; this helper only issues the
    same session material password login issues, so both entry paths share one
    session posture.
    """

    try:
        user = repo.get_user(user_id)
    except LookupError as exc:
        raise PermissionError("passkey account is no longer available") from exc
    return _create_session_for_user(repo, user)


def _create_session_for_user(repo: AuthRepository, user: User) -> LoginSession:
    token = secrets.token_urlsafe(32)
    expires_at = (datetime.now(UTC) + SESSION_TTL).isoformat(timespec="seconds")
    stored_session = repo.create_user_session(
        user.id,
        session_token_hash(token),
        expires_at=expires_at,
    )
    return LoginSession(
        session_id=stored_session.id,
        user=user,
        token=token,
        expires_at=expires_at,
    )


def session_token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def user_for_session_token(repo: SessionLookupRepository, token: str) -> User | None:
    session = session_for_session_token(repo, token)
    if session is None:
        return None
    return repo.get_user(session.user_id)


def request_login(
    repo: SessionLookupRepository,
    request: object | None,
) -> RequestLogin | None:
    """Resolve and cache the DB-backed global account for one request."""

    cache = getattr(request, "_cache", None)
    if isinstance(cache, dict) and REQUEST_LOGIN_CACHE_KEY in cache:
        cached = cache[REQUEST_LOGIN_CACHE_KEY]
        return cached if isinstance(cached, RequestLogin) else None

    token = request_session_token(request)
    resolved: RequestLogin | None = None
    if token is not None:
        session = session_for_session_token(repo, token)
        if session is not None:
            try:
                user = repo.get_user(session.user_id)
            except LookupError:
                pass
            else:
                resolved = RequestLogin(session=session, user=user, token=token)

    if isinstance(cache, dict):
        cache[REQUEST_LOGIN_CACHE_KEY] = resolved
    return resolved


def request_session_token(request: object | None) -> str | None:
    """Return the app-session token from the request without validating it."""

    cookies = getattr(request, "cookies", None)
    getter = getattr(cookies, "get", None)
    if getter is None:
        return None
    value = getter(SESSION_COOKIE)
    return str(value) if value is not None else None


def session_for_session_token(
    repo: SessionLookupRepository,
    token: str,
) -> UserSession | None:
    if not token:
        return None
    try:
        session = repo.get_user_session_by_token_hash(session_token_hash(token))
    except LookupError:
        return None
    if session.revoked_at is not None:
        return None
    if session.expires_at is not None:
        try:
            expires_at = datetime.fromisoformat(session.expires_at)
        except ValueError:
            return None
        if expires_at <= datetime.now(UTC):
            return None
    touched = repo.touch_user_session(session.id)
    return touched if touched.revoked_at is None else None


def _truthy_env(value: str | None) -> bool:
    return (value or "").strip().lower() in {"1", "true", "yes", "on"}


def _yes_no(value: bool) -> str:
    return "yes" if value else "no"
