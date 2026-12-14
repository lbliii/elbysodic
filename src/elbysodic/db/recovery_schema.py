"""Global accounts can keep one offline recovery code. Never persist the plaintext."""

RECOVERY_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS account_recovery_codes (
        user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
        digest TEXT NOT NULL UNIQUE,
        created_at TEXT NOT NULL
    )""",
)
