"""View helpers for Alpine-backed posting composers."""

from __future__ import annotations

from chirp.http.request import Request

from elbysodic.domain import Character
from elbysodic.services import Mentionable
from elbysodic.web.state import get_services
from elbysodic.web.tenant import request_scoped_path


def personal_account(stored: str) -> bool:
    return stored != "dev-password-hash"


def draft_endpoint(request: Request) -> str:
    login = get_services(request).request_login(request)
    if not login or not personal_account(login.user.password_hash):
        return ""
    return request_scoped_path(request, "/notifications/drafts")


def composer_config(
    *,
    config_id: str,
    draft_key: str,
    roster: list[Character],
    selected_character_id: int,
    draft_endpoint: str = "",
    initial_body: str = "",
    validation_failed: bool = False,
    initial_title: str = "",
    editor_membership_id: int | None = None,
    mention_endpoint: str = "/mentionables/search",
    mention_scope: str = "all",
) -> dict[str, object]:
    return {
        "configId": config_id,
        "draftKey": draft_key,
        "draftEndpoint": draft_endpoint,
        "draftStorageKey": f"elbysodic:draft:{draft_key}",
        "draftStorageVersion": 3,
        # An editor can be a director acting on another writer's post.
        "draftOwnerId": editor_membership_id or (roster[0].membership_id if roster else None),
        "characters": [
            {
                "id": character.id,
                "name": character.name,
                "summary": character.summary,
                "avatar_url": character.avatar_url,
                "initial": character.name[:1],
            }
            for character in roster
        ],
        "selectedCharacterId": selected_character_id,
        "initialBody": initial_body,
        "validationFailed": validation_failed,
        "initialTitle": initial_title,
        "mentionEndpoint": mention_endpoint,
        "mentionScope": mention_scope,
    }


def mention_picker_config(
    *,
    endpoint: str,
    hidden_name: str,
    scope: str,
    selected: list[Mentionable],
    placeholder: str = "@character",
) -> dict[str, object]:
    return {
        "endpoint": endpoint,
        "hiddenName": hidden_name,
        "placeholder": placeholder,
        "scope": scope,
        "selected": [item.to_dict() for item in selected],
    }
