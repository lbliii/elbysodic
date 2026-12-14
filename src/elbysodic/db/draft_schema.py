"""Private working copies. Empty payloads retain a version fence after publication."""

DRAFT_SCHEMA = (
    "CREATE UNIQUE INDEX IF NOT EXISTS draft_face_pair ON characters(community_id,id)",
    """CREATE TABLE IF NOT EXISTS writing_drafts (
        community_id INTEGER NOT NULL,
        editor_id INTEGER NOT NULL,
        kind TEXT NOT NULL CHECK(kind IN ('thread','reply','edit-post')),
        target_id INTEGER NOT NULL,
        character_id INTEGER NOT NULL,
        version INTEGER NOT NULL CHECK(version > 0),
        payload TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        PRIMARY KEY(community_id,editor_id,kind,target_id,character_id),
        FOREIGN KEY(community_id,editor_id) REFERENCES community_memberships(community_id,id),
        FOREIGN KEY(community_id,character_id) REFERENCES characters(community_id,id)
    )""",
)
