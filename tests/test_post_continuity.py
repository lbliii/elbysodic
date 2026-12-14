"""Recovery uses a fresh, editor-authorized revision of one post inside one realm."""

from contextlib import closing
from pathlib import Path

import pytest

from elbysodic.db.seed import DemoSeed, resolve_seed_persona
from elbysodic.domain.models import Post
from elbysodic.services import AppServices, create_services
from elbysodic.services.posting import PostConflictError


def _version(post: Post) -> str:
    return f"{post.id}:{post.updated_at}"


def test_author_and_director_withdrawals_preserve_scene_and_revision_scope() -> None:
    with closing(create_services(":memory:")) as author:
        repo = author.repo
        viewer = author.viewer()
        face = viewer.current_character
        assert face is not None
        staff = resolve_seed_persona(repo, "xmen_staff")
        director = AppServices(
            repo,
            DemoSeed(staff.community, staff.user, staff.membership, staff.character),
            owns_repo=False,
        )
        first = author.start_thread_with_post(
            board_slug="danger-room", character_id=face.id, title="Cove", body="Old map."
        )
        path = ("danger-room", first.thread.slug, 1)
        cid = viewer.community.id
        second = repo.create_post(cid, first.thread.id, face.id, "Read the compass.")
        edited = author.update_post(*path, "New map.", expected_version=_version(first.post))
        for stale in ("", _version(first.post)):
            with pytest.raises(PostConflictError):
                director.update_post(*path, "Stale draft", expected_version=stale)
        with pytest.raises(ValueError, match="Confirm"):
            author.update_post(*path, "", expected_version=_version(edited), action="withdraw")
        hidden = author.update_post(
            *path, "", expected_version=_version(edited), action="withdraw", confirmed=True
        )
        assert [p.body for p in repo.list_posts(cid, first.thread.id)] == [
            "This post has been withdrawn.",
            second.body,
        ]
        assert hidden.post_number == first.post.post_number
        assert hidden.author_character_id == first.post.author_character_id
        assert hidden.author_membership_id == first.post.author_membership_id
        assert hidden.id == first.post.id
        assert author.read_post_editor(*path).withdrawn
        assert not director.read_post_revisions(*path).can_restore
        history = author.read_post_revisions(*path)
        assert history.can_restore
        assert len(history.revisions) == 2
        saved = history.revisions[0].revision
        assert saved.previous_body == "New map."
        with pytest.raises(PermissionError):
            director.update_post(
                *path,
                "",
                expected_version=_version(hidden),
                action="restore",
                revision_id=saved.id,
                confirmed=True,
            )
        with pytest.raises(ValueError, match="withdrawn"):
            director.update_post(*path, "Overwrite", expected_version=_version(hidden))
        foreign = repo.create_post_revision(
            cid, second.id, viewer.membership.id, "Forged source", second.body
        )
        with pytest.raises(LookupError):
            author.update_post(
                *path,
                "",
                expected_version=_version(hidden),
                action="restore",
                revision_id=foreign.id,
                confirmed=True,
            )
        recovered = author.update_post(
            *path,
            "Ignored forged value",
            expected_version=_version(hidden),
            action="restore",
            revision_id=saved.id,
            confirmed=True,
        )
        assert recovered.body == "New map."
        assert repo.withdrawal_editor(cid, recovered.id) is None
        notice = author.read_post_revisions(*path).revisions[0].revision
        with pytest.raises(LookupError):
            author.update_post(
                *path,
                "",
                expected_version=_version(recovered),
                action="restore",
                revision_id=notice.id,
                confirmed=True,
            )
        redacted = director.update_post(
            *path, "", expected_version=_version(recovered), action="withdraw", confirmed=True
        )
        assert not author.read_post_revisions(*path).can_restore
        with pytest.raises(PermissionError):
            author.update_post(
                *path,
                "",
                expected_version=_version(redacted),
                action="restore",
                revision_id=saved.id,
                confirmed=True,
            )
        original = director.update_post(
            *path,
            "",
            expected_version=_version(redacted),
            action="restore",
            revision_id=history.revisions[-1].revision.id,
            confirmed=True,
        )
        assert original.body == first.post.body
        assert original.author_character_id == face.id
        assert (
            author.read_post_revisions(*path).revisions[0].editor_membership.id
            == staff.membership.id
        )
        assert repo.list_posts(cid, first.thread.id) == [original, second]
        with pytest.raises(PostConflictError):
            director.update_post(
                *path,
                "",
                expected_version=_version(redacted),
                action="restore",
                revision_id=saved.id,
                confirmed=True,
            )


def test_demo_restart_does_not_republish_withdrawn_or_edited_seed_posts(tmp_path: Path) -> None:
    db = tmp_path / "demo.sqlite3"
    with closing(create_services(db)) as author:
        repo = author.repo
        staff = resolve_seed_persona(repo, "xmen_staff")
        director = AppServices(
            repo,
            DemoSeed(staff.community, staff.user, staff.membership, staff.character),
            owns_repo=False,
        )
        scene = ("danger-room", "sentinel-drill")
        before = author.read_post_editor(*scene, 1).post.post
        reply = director.read_post_editor(*scene, 2).post.post
        edited = author.update_post(*scene, 1, "Rewritten.", expected_version=_version(before))
        hidden = director.update_post(
            *scene, 2, "", action="withdraw", confirmed=True, expected_version=_version(reply)
        )
    with closing(create_services(db)) as restarted:
        assert restarted.repo.list_posts(before.community_id, before.thread_id) == [edited, hidden]
