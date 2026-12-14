"""Cross-device drafts belong to the editor, including when staff edit another author."""

import json
from contextlib import closing

import pytest

from elbysodic.domain.context import RequestIdentityContext
from elbysodic.services import AppServices, drafts
from elbysodic.services.forum import create_services


def test_scoped_draft_conflict_and_publication_fence():
    with closing(create_services(":memory:", seed_demo=False)) as root:
        repo = root.repo
        realm = repo.seed_default_community("Glass")
        cid = realm.id

        def account(name: str, *, admin: bool = False) -> AppServices:
            user = repo.create_user(name + "@example.com", "hash")
            role = repo.create_role(cid, name, name, is_admin=admin)
            member = repo.create_membership(cid, user.id, role.id, name, name)
            repo.create_character(cid, member.id, name, name, make_default=True)
            return AppServices(
                repo,
                None,
                identity_context=RequestIdentityContext(cid, user.id, member.id, realm.slug),
                owns_repo=False,
            )

        writer = account("north")
        director = account("director", admin=True)
        other = account("south")
        owner = writer.viewer().membership.id
        face = writer.viewer().roster[0].id
        board = repo.create_board(cid, "pier", "Pier")
        thread = repo.create_thread(cid, board.id, face, "bell", "Bell")
        post = repo.create_post(cid, thread.id, face, "The bell.")
        scope = f"reply:{cid}:{thread.id}"

        def call(
            actor: AppServices,
            action: str = "read",
            version: int = 0,
            body: str = "",
            *,
            target: str = scope,
            editor: int = owner,
        ):
            data = {"title": "", "body": body}
            if target.startswith("edit-post"):
                data["postVersion"] = post.updated_at
            return drafts.sync(
                actor,
                scope=target,
                owner=editor,
                character=face,
                action=action,
                version=version,
                raw=json.dumps(data),
            )

        assert call(writer, "save", 0, "A")["version"] == 1
        assert call(writer, "save", 0, "B")["conflict"]
        assert call(writer)["payload"] == {"title": "", "body": "A"}
        with pytest.raises(PermissionError):
            call(director)
        with pytest.raises(PermissionError):
            call(other, editor=other.viewer().membership.id)
        with pytest.raises(ValueError, match="Invalid draft scope"):
            call(writer, target=f"reply:{cid + 1}:{thread.id}")
        hidden = repo.create_board(cid, "vault", "Vault", is_private=True)
        with pytest.raises(PermissionError):
            call(writer, target=f"thread:{cid}:{hidden.id}")
        edit = f"edit-post:{cid}:{post.id}"
        call(
            director,
            "save",
            0,
            "Director's edit",
            target=edit,
            editor=director.viewer().membership.id,
        )
        assert call(writer, target=edit)["payload"] is None
        with pytest.raises(PermissionError):
            call(other, target=edit, editor=other.viewer().membership.id)
        assert call(writer, "save", 1, "B")["version"] == 2
        drafts.published(writer, "reply", thread.id, face, "1")
        assert call(writer)["payload"] == {"title": "", "body": "B"}
        drafts.published(writer, "reply", thread.id, face, "2")
        assert call(writer)["payload"] is None
        assert call(writer, "save", 2, "resurrect")["conflict"]
        assert call(writer, "save", 3, "new")["version"] == 4
        assert call(writer, "discard", 3)["conflict"]
        assert call(writer, "discard", 4)["payload"] is None
