"""Tenant-bound moderation cases. The reported text is frozen at filing."""

REPORT_SCHEMA = (
    "CREATE UNIQUE INDEX IF NOT EXISTS report_membership_pair ON community_memberships(community_id,id)",
    "CREATE UNIQUE INDEX IF NOT EXISTS report_post_author ON posts(community_id,id,author_membership_id)",
    """CREATE TABLE IF NOT EXISTS post_reports (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        community_id INTEGER NOT NULL,
        post_id INTEGER NOT NULL,
        reporter_id INTEGER NOT NULL,
        subject_id INTEGER NOT NULL,
        concern TEXT NOT NULL,
        evidence TEXT NOT NULL,
        created_at TEXT NOT NULL,
        state TEXT NOT NULL DEFAULT 'open' CHECK(state IN ('open','resolved','dismissed','suspended','restored')),
        CHECK(reporter_id != subject_id),
        UNIQUE(community_id,id),
        FOREIGN KEY(community_id, reporter_id) REFERENCES community_memberships(community_id,id),
        FOREIGN KEY(community_id, subject_id) REFERENCES community_memberships(community_id,id),
        FOREIGN KEY(community_id, post_id, subject_id) REFERENCES posts(community_id,id,author_membership_id)
    )""",
    "CREATE UNIQUE INDEX IF NOT EXISTS report_open ON post_reports(community_id,post_id,reporter_id) WHERE state='open'",
    "CREATE INDEX IF NOT EXISTS report_queue ON post_reports(community_id,state,id)",
    """CREATE TABLE IF NOT EXISTS post_report_decisions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        community_id INTEGER NOT NULL,
        report_id INTEGER NOT NULL,
        reviewer_id INTEGER NOT NULL,
        decision TEXT NOT NULL CHECK(decision IN ('resolved','dismissed','suspended','restored')),
        staff_note TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY(community_id, reviewer_id) REFERENCES community_memberships(community_id,id),
        FOREIGN KEY(community_id, report_id) REFERENCES post_reports(community_id,id)
    )""",
    "CREATE INDEX IF NOT EXISTS report_decisions ON post_report_decisions(community_id,report_id,id)",
)
