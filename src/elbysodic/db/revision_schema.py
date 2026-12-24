"""Withdrawal records point to the private revision that retained the prose."""

REVISION_SCHEMA = (
    """CREATE UNIQUE INDEX IF NOT EXISTS revision_post_identity
        ON post_revisions(community_id, post_id, id)""",
    """CREATE TABLE IF NOT EXISTS post_withdrawals (
        community_id INTEGER NOT NULL,
        post_id INTEGER NOT NULL,
        revision_id INTEGER NOT NULL,
        restored_by_revision_id INTEGER,
        PRIMARY KEY (community_id, post_id, revision_id),
        FOREIGN KEY (community_id, post_id, revision_id)
            REFERENCES post_revisions(community_id, post_id, id) ON DELETE CASCADE,
        FOREIGN KEY (community_id, post_id, restored_by_revision_id)
            REFERENCES post_revisions(community_id, post_id, id) ON DELETE CASCADE
    )""",
    """CREATE UNIQUE INDEX IF NOT EXISTS current_withdrawal
        ON post_withdrawals(community_id, post_id) WHERE restored_by_revision_id IS NULL""",
)
