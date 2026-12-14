"""Realm reports are private, independent and reversible."""

import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from elbysodic.cli import backup_database
from elbysodic.db.migrations import apply_migrations
from elbysodic.db.schema import connect
from elbysodic.domain.context import RequestIdentityContext
from elbysodic.domain.models import Community, User
from elbysodic.services import reports, snapshots
from elbysodic.services.forum import AppServices, create_services, initialize_database


def _member(
    app: AppServices,
    realm: Community,
    user: User,
    role_name: str,
    *,
    admin: bool = False,
    moderator: bool = False,
) -> AppServices:
    repo = app.repo
    role = repo.create_role(
        realm.id,
        role_name,
        role_name,
        is_admin=admin,
        capabilities=["manage_threads"] if moderator else None,
    )
    member = repo.create_membership(realm.id, user.id, role.id, role_name, role_name)
    return AppServices(
        repo,
        None,
        identity_context=RequestIdentityContext(realm.id, user.id, member.id, realm.slug),
        owns_repo=False,
    )


def test_reported_moderator_is_excluded_and_access_change_stays_local():
    with closing(create_services(":memory:", seed_demo=False)) as app:
        repo = app.repo
        realm = repo.seed_default_community("Glass")
        other = repo.create_community("forest", "Forest")
        subject_user = repo.create_user("mod@example.com", "hash")
        subject = _member(app, realm, subject_user, "reviewer", moderator=True)
        other_identity = _member(app, other, subject_user, "reviewer", admin=True)
        staff_user = repo.create_user("keeper@example.com", "hash")
        director = _member(app, realm, staff_user, "director", admin=True)
        writer = _member(app, realm, repo.create_user("iris@example.com", "hash"), "member")
        second_staff = _member(
            app, realm, repo.create_user("staff@example.com", "hash"), "third", moderator=True
        )
        foreign = _member(app, other, staff_user, "other", admin=True)
        cid = realm.id
        mid = subject.viewer().membership.id
        face = repo.create_character(cid, mid, "delta", "Delta", make_default=True)
        board = repo.create_board(cid, "pier", "Pier")
        thread = repo.create_thread(cid, board.id, face.id, "bell", "Bell")
        post = repo.create_post(cid, thread.id, face.id, "Original text.")
        with pytest.raises(LookupError):
            reports.file_report(subject, post.id, "Own post")
        with pytest.raises(LookupError):
            reports.file_report(foreign, post.id, "Foreign post")
        reports.file_report(writer, post.id, "Boundary crossed.")
        with pytest.raises(ValueError, match="already"):
            reports.file_report(writer, post.id, "Again")
        repo.update_post_body(cid, post.id, "Later edit.")
        ticket = reports.inbox(director).review[0]
        assert ticket.source.body == "Original text."
        assert not reports.inbox(subject).review
        assert not reports.inbox(foreign).review
        for actor in [writer, foreign, subject]:
            with pytest.raises((LookupError, PermissionError)):
                reports.decide(actor, ticket.id, "dismissed", "Conflict of interest")
        with pytest.raises(PermissionError):
            reports.decide(second_staff, ticket.id, "suspended", "Not director", confirmed=True)
        with pytest.raises(ValueError, match="Confirm"):
            reports.decide(director, ticket.id, "suspended", "Check")
        reports.decide(director, ticket.id, "suspended", "Only for staff", confirmed=True)
        assert not repo.get_membership(cid, mid).is_active
        assert other_identity.viewer().membership.is_active
        assert "Only for staff" not in repr(reports.inbox(writer))
        assert reports.inbox(writer).mine[0].label == "Reviewed · action taken"
        with pytest.raises(PermissionError):
            reports.inbox(subject)
        reports.decide(director, ticket.id, "restored", "Resolved", confirmed=True)
        assert repo.get_membership(cid, mid).is_active
        assert repo.get_post(cid, post.id).body == "Later edit."
        assert [d.decision for d in reports.inbox(director).review[0].history] == [
            "suspended",
            "restored",
        ]
        assert not reports.inbox(subject).review
        with pytest.raises(ValueError, match="open report"):
            reports.decide(director, ticket.id, "resolved", "Stale decision")
        hidden = repo.create_board(cid, "vault", "Vault", is_private=True)
        secret = repo.create_thread(cid, hidden.id, face.id, "secret", "Secret")
        private = repo.create_post(cid, secret.id, face.id, "Hidden")
        with pytest.raises(LookupError):
            reports.preview(writer, private.id)
        reports.file_report(director, private.id, "Staff room")
        assert reports.inbox(second_staff).review[0].source.body != "Hidden"
        assert "No independent reviewer" in reports.inbox(director).mine[0].label
        assert len(reports.inbox(director).review) == 1
        with pytest.raises(LookupError):
            reports.decide(director, reports.inbox(director).mine[0].id, "resolved", "Own case")


def test_scheduled_snapshots_and_pre_upgrade_restore(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.delenv("RAILWAY_VOLUME_MOUNT_PATH", raising=False)
    source = initialize_database(tmp_path / "realm.db")
    assert snapshots.snapshot_directory(source) is None
    monkeypatch.setenv("RAILWAY_VOLUME_MOUNT_PATH", str(tmp_path))
    output = snapshots.snapshot_directory(source)
    assert output
    with closing(connect(source)) as db:
        db.executescript("""DROP TABLE writing_drafts; DROP TABLE post_withdrawals;
          DROP TABLE post_report_decisions; DROP TABLE post_reports;
          DROP TABLE account_recovery_codes; DELETE FROM schema_migrations;
          INSERT INTO schema_migrations VALUES(30,'board-oauth','now'); PRAGMA user_version=30;""")
    snapshots.before_upgrade(source, backup_database)
    before = next(output.glob("before-*.sqlite3"))
    with closing(connect(source)) as db:
        apply_migrations(db)
        db.commit()
        assert db.execute("PRAGMA user_version").fetchone()[0] >= 32
        assert db.execute("SELECT count(*) FROM writing_drafts").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM post_withdrawals").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM post_reports").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM account_recovery_codes").fetchone()[0] == 0
    with closing(sqlite3.connect(before)) as restored:
        assert restored.execute("PRAGMA user_version").fetchone()[0] == 30
    for day in range(16):
        now = datetime(2026, 1, 5, tzinfo=UTC) + timedelta(days=day)
        snapshots.run_due(source, backup_database, now)
        snapshots.run_due(source, backup_database, now)
    assert len(list(output.glob("weekly-*.sqlite3"))) == 2
    assert len(list(output.glob("daily-*.sqlite3"))) == 4
    assert before.is_file()
    assert "same volume" in snapshots.snapshot_summary(source)
