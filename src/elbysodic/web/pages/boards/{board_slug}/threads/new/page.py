"""Start a new thread with an opening character post."""

from __future__ import annotations

from chirp.http.request import Request
from chirp.http.response import Redirect
from chirp.templating.returns import Page

from elbysodic.domain import Character
from elbysodic.services import Mentionable, drafts
from elbysodic.services.forum import POSTING_MODES, THREAD_STATUSES, THREAD_VISIBILITIES
from elbysodic.services.threads import taggable_characters
from elbysodic.web.commands import draft_ack_path, idempotency_key
from elbysodic.web.composer import composer_config, draft_endpoint, mention_picker_config
from elbysodic.web.state import get_services
from elbysodic.web.tenant import request_scoped_path


def get(request: Request, board_slug: str) -> Page:
    return _render_form(
        request, board_slug, status="open" if request.query.get("open") == "1" else "active"
    )


async def post(request: Request, board_slug: str) -> Page | Redirect:
    form = await request.form()
    character_id: int | None = None
    raw_character_id = form.get("character_id")
    participant_ids = _parse_participant_ids(form)
    title = str(form.get("title") or "")
    status = str(form.get("status") or "active")
    visibility = str(form.get("visibility") or "members")
    location = str(form.get("location") or "")
    timeline = str(form.get("timeline") or "")
    summary = str(form.get("summary") or "")
    posting_mode = str(form.get("posting_mode") or "freeform")
    body = str(form.get("body") or "")
    key = str(form.get("idempotency_key") or "")
    services = get_services(request)
    command_key = f"start-thread:{board_slug}"
    try:

        def start() -> str:
            nonlocal character_id
            character_id = _parse_character_id(raw_character_id)
            created = services.start_thread_with_post(
                board_slug=board_slug,
                character_id=character_id,
                title=title,
                body=body,
                status=status,
                visibility=visibility,
                location=location,
                timeline=timeline,
                summary=summary,
                posting_mode=posting_mode,
                participant_ids=participant_ids,
            )
            result_path = (
                f"/boards/{board_slug}/threads/{created.thread.slug}"
                f"#post-{created.post.post_number}"
            )
            drafts.published(
                services,
                "thread",
                created.thread.board_id,
                character_id,
                str(form.get("draft_version") or ""),
            )
            return draft_ack_path(result_path, key)

        execution = services.execute_command(command_key, key, start)
    except (LookupError, PermissionError, ValueError) as exc:
        return _render_form(
            request,
            board_slug,
            error=str(exc),
            character_id=character_id,
            participant_ids=participant_ids,
            title=title,
            status=status,
            visibility=visibility,
            location=location,
            timeline=timeline,
            summary=summary,
            posting_mode=posting_mode,
            body=body,
            command_token=key,
        )
    return Redirect(execution.result_path)


def _render_form(
    request: Request,
    board_slug: str,
    *,
    error: str | None = None,
    character_id: int | None = None,
    participant_ids: list[int] | None = None,
    title: str = "",
    status: str = "active",
    visibility: str = "members",
    location: str = "",
    timeline: str = "",
    summary: str = "",
    posting_mode: str = "freeform",
    body: str = "",
    command_token: str | None = None,
) -> Page:
    services = get_services(request)
    viewer = services.viewer()
    board, _threads = services.board_threads(board_slug)
    mention_endpoint = request_scoped_path(request, "/mentionables/search")
    playable = services.playable_roster()
    if not playable:
        return Page.mounted(
            "boards/{board_slug}/threads/new/page.html",
            current_path=request.url,
            viewer=viewer,
            board=board,
            audience_locked=board.is_private,
            selected_character=None,
            selected_character_id=None,
            error=error,
            title=title,
            status=status,
            visibility="private" if board.is_private else visibility,
            location=location,
            timeline=timeline,
            summary=summary,
            posting_mode=posting_mode,
            thread_statuses=THREAD_STATUSES,
            thread_visibilities=THREAD_VISIBILITIES,
            posting_modes=POSTING_MODES,
            taggable_characters=[],
            selected_participant_ids=set(),
            cast_picker_config_id="thread-cast-picker-config",
            cast_picker_config=mention_picker_config(
                endpoint=mention_endpoint,
                hidden_name="participant_ids",
                scope="cast",
                selected=[],
            ),
            body=body,
            composer_config={},
            composer_config_id="thread-composer-config",
            idempotency_key=command_token or idempotency_key(),
        )
    if request.method == "GET" and request.query.get("as"):
        character_id = next(
            (face.id for face in playable if face.slug == request.query.get("as")), None
        )
    selected_character = _select_character(
        playable,
        character_id
        or (viewer.current_character.id if viewer.current_character else playable[0].id),
    )
    config_id = "thread-composer-config"
    taggable = taggable_characters(
        services.repo.list_community_characters(viewer.community.id), viewer.roster
    )
    active = {
        member.id
        for member in services.repo.list_memberships(viewer.community.id)
        if member.is_active
    }
    cast_by_id = {
        face.id: face
        for face in taggable
        if face.membership_id in active and face.application_status == "accepted"
    }
    # Keep the writer's posting order through validation and recovery.
    selected_participant_ids = [
        face_id for face_id in participant_ids or [] if face_id in cast_by_id
    ]
    selected_cast = _character_mentionables(
        [cast_by_id[face_id] for face_id in selected_participant_ids]
    )
    visibility_choices = (
        ["private"]
        if board.is_private
        else [value for value in THREAD_VISIBILITIES if value != "private"]
    )
    config = composer_config(
        config_id=config_id,
        draft_endpoint=draft_endpoint(request),
        draft_key=f"thread:{viewer.community.id}:{board.id}",
        roster=playable,
        selected_character_id=selected_character.id,
        validation_failed=bool(error),
        initial_body=body,
        initial_title=title,
        mention_endpoint=mention_endpoint,
    )
    config["scene"] = {
        "status": status if status in THREAD_STATUSES else "active",
        "visibility": visibility
        if visibility in visibility_choices
        else ("private" if board.is_private else "members"),
        "posting_mode": posting_mode if posting_mode in POSTING_MODES else "freeform",
        "location": location,
        "timeline": timeline,
        "summary": summary,
        "cast": [item.to_dict() for item in selected_cast],
    }
    config["sceneOptions"] = {
        "status": THREAD_STATUSES,
        "visibility": visibility_choices,
        "posting_mode": POSTING_MODES,
        "cast": {str(face.id): face.slug for face in cast_by_id.values()},
    }
    return Page.mounted(
        "boards/{board_slug}/threads/new/page.html",
        current_path=request.url,
        viewer=viewer,
        board=board,
        audience_locked=board.is_private,
        playable=playable,
        selected_character=selected_character,
        selected_character_id=selected_character.id,
        error=error,
        title=title,
        status=status,
        visibility="private" if board.is_private else visibility,
        location=location,
        timeline=timeline,
        summary=summary,
        posting_mode=posting_mode,
        thread_statuses=THREAD_STATUSES,
        thread_visibilities=THREAD_VISIBILITIES,
        posting_modes=POSTING_MODES,
        taggable_characters=taggable,
        selected_participant_ids=selected_participant_ids,
        cast_picker_config_id="thread-cast-picker-config",
        cast_picker_config=mention_picker_config(
            endpoint=mention_endpoint,
            hidden_name="participant_ids",
            scope="cast",
            selected=selected_cast,
        ),
        body=body,
        composer_config=config,
        composer_config_id=config_id,
        idempotency_key=command_token or idempotency_key(),
    )


def _parse_character_id(raw: object) -> int:
    try:
        return int(str(raw or ""))
    except ValueError as exc:
        raise ValueError("choose a character before starting a thread") from exc


def _parse_participant_ids(form: object) -> list[int]:
    values: list[object]
    get_list = getattr(form, "get_list", None)
    getlist = getattr(form, "getlist", None)
    if callable(get_list):
        values = list(get_list("participant_ids"))
    elif callable(getlist):
        values = list(getlist("participant_ids"))
    else:
        raw = getattr(form, "get", lambda _name: None)("participant_ids")
        values = [] if raw is None else [raw]
    parsed: list[int] = []
    for value in values:
        try:
            character_id = int(str(value))
        except ValueError:
            continue
        if character_id not in parsed:
            parsed.append(character_id)
    return parsed


def _select_character(roster: list[Character], character_id: int) -> Character:
    for character in roster:
        if character.id == character_id:
            return character
    for character in roster:
        return character
    raise LookupError("membership does not have a character roster")


def _character_mentionables(characters: list[Character]) -> list[Mentionable]:
    return [
        Mentionable(
            kind="character",
            id=character.id,
            handle=character.slug,
            label=character.name,
            detail="Character",
            avatar_url=character.avatar_url,
            href=f"/characters/{character.slug}",
        )
        for character in characters
    ]
