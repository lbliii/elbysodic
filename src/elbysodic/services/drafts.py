"""Autosave for private writing. Access to a scene never grants access to another editor's draft."""

import json

from elbysodic.db.repositories import drafts as store
from elbysodic.services import AppServices, policies


def _key(services: AppServices, scope: str, owner: int, character: int) -> store.Key:
    viewer = services.viewer()
    repo = services.repo
    cid = viewer.community.id
    member = repo.get_membership(cid, viewer.membership.id)
    if not member.is_active or owner != member.id or member.user_id != viewer.membership.user_id:
        raise PermissionError
    role = repo.get_role(cid, member.role_id)
    kind, tenant, target = scope.split(":")
    if tenant != str(cid) or not target.isascii() or not target.isdecimal() or len(target) > 18:
        raise ValueError("Invalid draft scope")
    target_id = int(target)
    face = repo.get_character(cid, character)
    if kind == "edit-post":
        post = repo.get_post(cid, target_id)
        if post.author_character_id != face.id or not policies.can_edit_post(member, post, role):
            raise PermissionError
        board_id = repo.get_thread(cid, post.thread_id).board_id
    elif kind in {"reply", "thread"}:
        if not policies.can_story_act_as(member, face):
            raise PermissionError
        board_id = repo.get_thread(cid, target_id).board_id if kind == "reply" else target_id
    else:
        raise ValueError
    if not policies.can_view_board(member, repo.get_board(cid, board_id), role):
        raise PermissionError
    return (cid, owner, kind, target_id, character)


def _payload(raw: str, kind: str) -> dict[str, object]:
    if len(raw.encode()) > 256 * 1024:
        raise ValueError
    data = json.loads(raw)
    if (
        not isinstance(data, dict)
        or not isinstance(data.get("body"), str)
        or not isinstance(data.get("title"), str)
    ):
        raise TypeError
    fields = {"body", "title"}
    if kind == "thread":
        fields.add("scene")
        scene = data.get("scene")
        labels = {"status", "visibility", "posting_mode", "summary", "location", "timeline"}
        if not isinstance(scene, dict) or set(scene) != labels | {"cast", "review"}:
            raise ValueError
        if any(not isinstance(scene[k], str) for k in labels) or not isinstance(
            scene["review"], bool
        ):
            raise ValueError
        cast = scene["cast"]
        if not isinstance(cast, list) or any(type(i) is not int or not 0 < i < 2**53 for i in cast):
            raise ValueError
    elif kind == "edit-post":
        fields.add("postVersion")
        if not isinstance(data.get("postVersion"), str):
            raise ValueError
    if set(data) != fields:
        raise ValueError
    return data


def sync(
    services: AppServices,
    *,
    scope: str,
    owner: int,
    character: int,
    action: str,
    version: int,
    raw: str,
) -> dict[str, object]:
    repo = services.repo
    if (
        action not in {"read", "save", "discard"}
        or not 0 < character < 10**18
        or not 0 <= version < 10**18
    ):
        raise ValueError
    with repo.transaction():
        key = _key(services, scope, owner, character)
        current = store.read(repo, key)
        conflict = action != "read" and current.version != version
        if not conflict and action != "read":
            value = _payload(raw, key[2]) if action == "save" else None
            current = store.write(repo, key, version, value)
        return {
            "version": current.version,
            "payload": current.payload,
            "conflict": conflict,
            "recent": store.recent_face(repo, key) if action == "read" else None,
        }


def published(services: AppServices, kind: str, target: int, character: int, version: str) -> None:
    # A failed validation, replay or concurrent save must retain the newer copy.
    if not version.isascii() or not version.isdecimal() or len(version) > 18:
        return
    viewer = services.viewer()
    with services.repo.transaction():
        key = (viewer.community.id, viewer.membership.id, kind, target, character)
        store.write(services.repo, key, int(version), None)
