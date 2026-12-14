"""Thread reader and reply handler."""

from __future__ import annotations

from chirp.errors import HTTPError
from chirp.http.request import Request
from chirp.http.response import Redirect
from chirp.templating.returns import Page

from elbysodic.domain import Character
from elbysodic.services import Mentionable, drafts
from elbysodic.services.forum import POSTING_MODES, THREAD_STATUSES, THREAD_VISIBILITIES
from elbysodic.services.identity import reply_character
from elbysodic.web.commands import draft_ack_path, idempotency_key
from elbysodic.web.composer import composer_config, draft_endpoint, mention_picker_config
from elbysodic.web.state import get_services
from elbysodic.web.tenant import request_scoped_path, request_tenant_slug
from elbysodic.web.writer_views import public_character, scene_heading


def get(request: Request, board_slug: str, thread_slug: str) -> Page:
    return _render_thread(request, board_slug, thread_slug)


async def post(request: Request, board_slug: str, thread_slug: str) -> Page | Redirect:
    services = get_services(request)
    form = await request.form()
    intent = str(form.get("intent") or "reply")
    if intent == "move":
        try:
            target_board, moved_thread = services.move_thread(
                board_slug,
                thread_slug,
                _parse_board_id(form.get("target_board_id")),
            )
        except LookupError as exc:
            raise HTTPError(status=404, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPError(status=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPError(status=400, detail=str(exc)) from exc
        return Redirect(f"/boards/{target_board.slug}/threads/{moved_thread.slug}#scene-title")

    if intent in {"watch", "unwatch"}:
        try:
            if intent == "watch":
                services.watch_thread(board_slug, thread_slug)
            else:
                services.unwatch_thread(board_slug, thread_slug)
        except LookupError as exc:
            raise HTTPError(status=404, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPError(status=403, detail=str(exc)) from exc
        return Redirect(request.path)

    if intent == "mark_caught_up":
        try:
            services.mark_thread_caught_up(board_slug, thread_slug)
        except LookupError as exc:
            raise HTTPError(status=404, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPError(status=403, detail=str(exc)) from exc
        return Redirect(request.path)

    if intent == "join_scene":
        try:
            services.join_thread_as_current_character(board_slug, thread_slug)
        except LookupError as exc:
            raise HTTPError(status=404, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPError(status=403, detail=str(exc)) from exc
        except ValueError as exc:
            return _render_thread(request, board_slug, thread_slug, error=str(exc))
        return Redirect(request.path)

    if intent in {"lock", "unlock", "pin", "unpin"}:
        try:
            services.update_thread_state(
                board_slug,
                thread_slug,
                is_locked=_locked_state(intent),
                is_pinned=_pinned_state(intent),
            )
        except LookupError as exc:
            raise HTTPError(status=404, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPError(status=403, detail=str(exc)) from exc
        return Redirect(f"{request.path}#scene-title")

    if intent == "scene":
        try:
            raw_visibility = form.get("visibility")
            services.update_thread_scene(
                board_slug,
                thread_slug,
                status=str(form.get("status") or "active"),
                visibility=None if raw_visibility is None else str(raw_visibility),
                location=str(form.get("location") or ""),
                timeline=str(form.get("timeline") or ""),
                summary=str(form.get("summary") or ""),
                posting_mode=str(form.get("posting_mode") or "freeform"),
                participant_ids=_parse_participant_ids(form),
            )
        except LookupError as exc:
            raise HTTPError(status=404, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPError(status=403, detail=str(exc)) from exc
        except ValueError as exc:
            return _render_thread(request, board_slug, thread_slug, error=str(exc))
        return Redirect(request.path)

    character_id: int | None = None
    raw_character_id = form.get("character_id")
    body = str(form.get("body") or "")
    key = str(form.get("idempotency_key") or "")
    command_key = f"reply:{board_slug}:{thread_slug}"
    try:

        def reply() -> str:
            nonlocal character_id
            character_id = _parse_character_id(raw_character_id)
            created_post = services.reply_to_thread(board_slug, thread_slug, character_id, body)
            drafts.published(
                services,
                "reply",
                created_post.thread_id,
                character_id,
                str(form.get("draft_version") or ""),
            )
            return draft_ack_path(
                f"{request.path}#post-{created_post.post_number}",
                key,
            )

        execution = services.execute_command(command_key, key, reply)
    except (LookupError, PermissionError, ValueError) as exc:
        return _render_thread(
            request,
            board_slug,
            thread_slug,
            error=str(exc),
            body=body,
            selected_character_id=character_id,
            command_token=key,
        )
    return Redirect(execution.result_path)


def _render_thread(
    request: Request,
    board_slug: str,
    thread_slug: str,
    *,
    error: str | None = None,
    body: str = "",
    selected_character_id: int | None = None,
    command_token: str | None = None,
) -> Page:
    tenant_slug = request_tenant_slug(request)
    try:
        services = get_services(request)
        services.viewer()
    except LookupError, PermissionError:
        if tenant_slug is None:
            raise
        return _render_public_thread(request, tenant_slug, board_slug, thread_slug)
    scene_context = services.read_scene_context(board_slug, thread_slug)
    thread_view = scene_context.thread_view
    # Marking the scene read invalidates sidebar counts.
    viewer = services.viewer()
    selected_cast = _character_mentionables(
        [
            character
            for character in thread_view.taggable_characters
            if character.id in thread_view.tagged_character_ids
        ]
    )
    mention_endpoint = request_scoped_path(request, "/mentionables/search")
    cast_picker_config = mention_picker_config(
        endpoint=mention_endpoint,
        hidden_name="participant_ids",
        scope="cast",
        selected=selected_cast,
    )
    if request.method == "GET" and thread_view.can_reply and request.query.get("as"):
        selected_character_id = next(
            (c.id for c in viewer.roster if c.slug == request.query.get("as")), None
        )
    selected_character = reply_character(
        viewer,
        thread_view,
        resume=request.method == "GET" and request.query.get("resume") == "1",
        submitted_id=selected_character_id,
    )
    if selected_character is None:
        return Page.mounted(
            "boards/{board_slug}/threads/{thread_slug}/page.html",
            current_path=request.url,
            viewer=viewer,
            heading=scene_heading(thread_view, has_face=False),
            selected_character=None,
            scene_context=scene_context,
            thread_view=thread_view,
            board=thread_view.board,
            current_board_section=thread_view.board.sidebar_section,
            parent_board=scene_context.parent_board,
            current_event=scene_context.current_event,
            error=error,
            body=body,
            composer_config={},
            composer_config_id="reply-composer-config",
            idempotency_key=command_token or idempotency_key(),
            thread_statuses=THREAD_STATUSES,
            thread_visibilities=THREAD_VISIBILITIES,
            posting_modes=POSTING_MODES,
            cast_picker_config_id="scene-cast-picker-config",
            cast_picker_config=cast_picker_config,
        )
    config_id = "reply-composer-config"
    return Page.mounted(
        "boards/{board_slug}/threads/{thread_slug}/page.html",
        current_path=request.url,
        viewer=viewer,
        heading=scene_heading(thread_view, has_face=True, reply_name=selected_character.name),
        selected_character=selected_character,
        scene_context=scene_context,
        thread_view=thread_view,
        board=thread_view.board,
        current_board_section=thread_view.board.sidebar_section,
        parent_board=scene_context.parent_board,
        current_event=scene_context.current_event,
        error=error,
        body=body,
        composer_config=composer_config(
            config_id=config_id,
            draft_endpoint=draft_endpoint(request),
            draft_key=f"reply:{viewer.community.id}:{thread_view.thread.id}",
            roster=viewer.roster,
            selected_character_id=selected_character.id,
            validation_failed=bool(error),
            initial_body=body,
            mention_endpoint=mention_endpoint,
        ),
        composer_config_id=config_id,
        idempotency_key=command_token or idempotency_key(),
        thread_statuses=THREAD_STATUSES,
        thread_visibilities=THREAD_VISIBILITIES,
        posting_modes=POSTING_MODES,
        cast_picker_config_id="scene-cast-picker-config",
        cast_picker_config=cast_picker_config,
    )


def _render_public_thread(
    request: Request,
    community_slug: str,
    board_slug: str,
    thread_slug: str,
) -> Page:
    services = get_services()
    try:
        preview = services.public_scene_preview(community_slug, board_slug, thread_slug)
    except LookupError as exc:
        raise HTTPError(status=404, detail=str(exc)) from exc
    scene_path = f"/boards/{preview.board_slug}/threads/{preview.thread_slug}"
    profile = None
    return_post = None
    title = preview.thread_title
    if slug := request.query.get("profile"):
        # No roster lookup. Only the faces already visible in this public scene qualify.
        faces = {face.slug: face for face in preview.cast}
        faces.update({item.author.slug: item.author for item in preview.posts})
        face = faces.get(slug)
        if face is None:
            raise HTTPError(status=404, detail="Character not in this preview")
        title = face.name
        profile = public_character(preview, face, scene_path)
        return_post = next(
            (
                item
                for item in preview.posts
                if item.anchor == request.query.get("from") and item.author.slug == slug
            ),
            None,
        )
    return Page.mounted(
        "boards/{board_slug}/threads/{thread_slug}/_public_page.html",
        current_path=request.url,
        scene_path=scene_path,
        profile=profile,
        return_post=return_post,
        page_title=f"{title} · {preview.community.name}",
        viewer=None,
        account_visitor=services.account_visitor(
            request,
            current_community=preview.community,
        ),
        community=preview.community,
        preview=preview,
        show_community_shell=False,
        robots_noindex=True,
    )


def _parse_character_id(raw: object) -> int:
    try:
        return int(str(raw or ""))
    except ValueError as exc:
        raise ValueError("choose a character before posting") from exc


def _parse_board_id(raw: object) -> int:
    try:
        return int(str(raw or ""))
    except ValueError as exc:
        raise ValueError("choose a board before moving the thread") from exc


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


def _locked_state(intent: str) -> bool | None:
    match intent:
        case "lock":
            return True
        case "unlock":
            return False
        case _:
            return None


def _pinned_state(intent: str) -> bool | None:
    match intent:
        case "pin":
            return True
        case "unpin":
            return False
        case _:
            return None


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
