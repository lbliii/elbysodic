"""Prove online backups can recover the writers, the scene and its audience."""

import os
import secrets
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from elbysodic.cli import backup_database
from elbysodic.services.forum import (
    AppServices,
    bootstrap_first_realm,
    create_services,
    initialize_database,
)
from elbysodic.services.operations import restore_check_database


def test_overwrite_refuses_source_aliases_and_sqlite_sidecars(tmp_path: Path) -> None:
    source = initialize_database(tmp_path / "realm.db")
    linked = tmp_path / "linked"
    linked.hardlink_to(source)
    symbolic = tmp_path / "symbolic"
    symbolic.symlink_to(source)
    original = source.read_bytes()
    for alias in (source, linked, symbolic, tmp_path / "realm.db-wal"):
        with pytest.raises(ValueError, match="backup destination"):
            backup_database(source, alias, overwrite=True)
    assert source.read_bytes() == original
    assert linked.samefile(source)
    assert symbolic.is_symlink()
    stale = tmp_path / "previous.db-wal"
    stale.write_bytes(b"unfinished transaction")
    with pytest.raises(ValueError, match="journal files"):
        backup_database(source, tmp_path / "previous.db", overwrite=True)
    assert stale.read_bytes() == b"unfinished transaction"
    assert not (tmp_path / "previous.db").exists()


def test_bad_copy_cannot_destroy_previous_backup(tmp_path: Path) -> None:
    source = initialize_database(tmp_path / "realm.db")
    output = backup_database(source, tmp_path / "backups" / "good.db")
    original = output.read_bytes()
    with closing(sqlite3.connect(source)) as db:
        db.execute("PRAGMA foreign_keys=OFF")
        db.execute("CREATE TABLE bad_rows (user_id INTEGER REFERENCES users(id))")
        db.execute("INSERT INTO bad_rows VALUES (1)")
        db.commit()
    with pytest.raises(RuntimeError, match="foreign key"):
        backup_database(source, output, overwrite=True)
    assert output.read_bytes() == original
    assert list(output.parent.iterdir()) == [output]

    empty = tmp_path / "empty.db"
    empty.touch()
    with pytest.raises(RuntimeError, match="no database tables"):
        backup_database(empty, output, overwrite=True)
    assert output.read_bytes() == original


def test_competing_backup_keeps_first_complete_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = initialize_database(tmp_path / "realm.db")
    output = tmp_path / "copy.db"
    link = os.link

    def other_writer_finishes(candidate: Path, destination: Path) -> None:
        destination.write_bytes(b"finished first")
        link(candidate, destination)

    monkeypatch.setattr(os, "link", other_writer_finishes)
    with pytest.raises(FileExistsError):
        backup_database(source, output)
    assert output.read_bytes() == b"finished first"


def _login(app: AppServices, email: str, password: str) -> AppServices:
    _, identity = app.login(email, password)
    return AppServices(app.repo, None, identity_context=identity, owns_repo=False)


def test_restore_private_scene_from_online_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ELBYSODIC_DEMO_MODE", "0")
    monkeypatch.setenv("ELBYSODIC_AUTO_SEED_DEMO", "0")
    source = tmp_path / "low tide #1.db"
    director_password, writer_password = secrets.token_hex(16), secrets.token_hex(16)
    setup = bootstrap_first_realm(
        source,
        realm_name="Low Tide",
        realm_slug="low-tide",
        director_email="keeper@example.com",
        director_password=director_password,
        director_username="keeper",
        director_display_name="Keeper",
    )
    with closing(create_services(source, seed_demo=False)) as live:
        director = _login(live, setup.user.email, director_password)
        director.apply_guided_realm_builder_minimum(
            scene_hub_name="Harbor",
            premise_summary="A port returns from the depths.",
            application_summary="Give a reason to stay.",
        )
        director.update_realm_launch_status("invite-only")
        issued = director.create_writer_invitation("north@example.com")
        accepted = live.accept_invitation(
            issued.token,
            username="north",
            display_name="North",
            password=writer_password,
            first_face_name="Iris",
        )
        writer = _login(live, issued.invitation.email, writer_password)
        writer.update_application_draft("iris", summary="Sailor", body="To find her sister.")
        writer.submit_character_application("iris")
        iris = director.accept_character_application("iris")
        opening = writer.start_thread_with_post(
            board_slug="harbor",
            character_id=iris.id,
            title="Before dawn",
            body="A bell rang.",
            status="open",
            visibility="members",
        )
        latest = writer.reply_to_thread(
            "harbor", opening.thread.slug, iris.id, "The tide answered.\n\n“June?”"
        )
        pending = director.create_writer_invitation("south@example.com")
        assert Path(f"{source}-wal").stat().st_size > 0
        snapshot = backup_database(source, tmp_path / "snapshot.db")
        assert snapshot.stat().st_mode & 0o077 == 0
        director.revoke_writer_invitation(pending.invitation.id)
        writer.reply_to_thread("harbor", opening.thread.slug, iris.id, "After the snapshot.")

    # Validate read-only, then exercise a separate writable copy, never the archive.
    archive = snapshot.read_bytes()
    check = restore_check_database(snapshot)
    assert check.ok, check.failures
    assert check.opened_read_only
    assert check.journal_mode == "wal"
    restored = shutil.copy(snapshot, tmp_path / "isolated.db")
    with closing(create_services(restored, seed_demo=False)) as recovered:
        director = _login(recovered, setup.user.email, director_password)
        writer = _login(recovered, issued.invitation.email, writer_password)
        assert director.viewer().membership.id == setup.membership.id
        assert director.viewer().community.launch_status == "invite-only"
        assert not director.viewer().roster
        assert writer.viewer().membership.id == accepted.identity.membership_id
        assert writer.viewer().current_character == iris
        for member in (director, writer):
            scene = member.read_thread("harbor", opening.thread.slug)
            assert scene.thread.visibility == "members"
            assert [view.post for view in scene.posts] == [opening.post, latest]
            assert scene.latest_post is not None
            assert scene.latest_post.author == iris
            assert scene.latest_post.author_membership.id == accepted.identity.membership_id
        assert director.read_invitation(pending.token)[0].id == pending.invitation.id
        with pytest.raises(PermissionError):
            recovered.read_invitation(issued.token)
        with pytest.raises(PermissionError):
            writer.writer_invitations()
        with pytest.raises(LookupError):
            recovered.public_scene_preview("low-tide", "harbor", opening.thread.slug)
        assert not recovered.public_studio_network().programs
    assert snapshot.read_bytes() == archive
