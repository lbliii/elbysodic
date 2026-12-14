"""Post editing form."""

from __future__ import annotations

from dataclasses import dataclass

from chirp.contracts import FormContract, contract
from chirp.errors import HTTPError
from chirp.http.request import Request
from chirp.http.response import Redirect
from chirp.templating.returns import Page

from elbysodic.services import drafts
from elbysodic.services.posting import PostConflictError
from elbysodic.web.commands import draft_ack_path, idempotency_key
from elbysodic.web.composer import composer_config, draft_endpoint
from elbysodic.web.state import get_services
from elbysodic.web.tenant import request_scoped_path


@dataclass(frozen=True, slots=True)
class PostEditForm:
    post_version: str
    body: str = ""
    draft_token: str = ""
    intent: str = "edit"
    confirm: str = ""


def get(request: Request, board_slug: str, thread_slug: str, post_id: str) -> Page:
    return _render_form(request, board_slug, thread_slug, post_id)


@contract(
    form=FormContract(
        PostEditForm,
        "boards/{board_slug}/threads/{thread_slug}/posts/{post_id}/edit/page.html",
    )
)
async def post(
    request: Request,
    board_slug: str,
    thread_slug: str,
    post_id: str,
) -> Page | Redirect:
    parsed_post_number = _parse_post_number(post_id)
    form = await request.form()
    body = str(form.get("body") or "")
    action = str(form.get("intent") or "edit")
    draft_token = str(form.get("draft_token") or "") if action == "edit" else ""
    revision = str(form.get("revision_id") or "")
    revision_id = int(revision) if len(revision) <= 18 and revision.isdecimal() else 0

    try:
        post_view = get_services(request).update_post(
            board_slug,
            thread_slug,
            parsed_post_number,
            body,
            expected_version=str(form.get("post_version") or ""),
            action=action,
            revision_id=revision_id,
            confirmed=form.get("confirm") == "yes",
        )
    except ValueError as exc:
        return _render_form(
            request,
            board_slug,
            thread_slug,
            post_id,
            error=str(exc),
            body=body if action == "edit" else None,
            conflict=isinstance(exc, PostConflictError) and action == "edit",
            draft_token=draft_token,
        )
    except LookupError as exc:
        raise HTTPError(status=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPError(status=403, detail=str(exc)) from exc

    if action == "edit":
        drafts.published(
            get_services(request),
            "edit-post",
            post_view.id,
            post_view.author_character_id,
            str(form.get("draft_version") or ""),
        )
    return Redirect(
        draft_ack_path(
            f"/boards/{board_slug}/threads/{thread_slug}#post-{post_view.post_number}",
            draft_token,
        )
    )


def _render_form(
    request: Request,
    board_slug: str,
    thread_slug: str,
    post_id: str,
    *,
    error: str | None = None,
    conflict: bool = False,
    body: str | None = None,
    draft_token: str | None = None,
) -> Page:
    parsed_post_number = _parse_post_number(post_id)
    services = get_services(request)
    viewer = services.viewer()
    try:
        edit_view = services.read_post_editor(board_slug, thread_slug, parsed_post_number)
    except LookupError as exc:
        raise HTTPError(status=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPError(status=403, detail=str(exc)) from exc

    config_id = "edit-post-composer-config"
    initial_body = edit_view.post.post.body if body is None else body
    return Page.mounted(
        "boards/{board_slug}/threads/{thread_slug}/posts/{post_id}/edit/page.html",
        current_path=request.url,
        viewer=viewer,
        edit_view=edit_view,
        conflict=conflict,
        error=error,
        body=initial_body,
        composer_config=composer_config(
            config_id=config_id,
            draft_endpoint=draft_endpoint(request),
            draft_key=f"edit-post:{viewer.community.id}:{edit_view.post.post.id}",
            roster=[edit_view.post.author],
            editor_membership_id=viewer.membership.id,
            selected_character_id=edit_view.post.author.id,
            validation_failed=bool(error),
            initial_body=initial_body,
            mention_endpoint=request_scoped_path(request, "/mentionables/search"),
        ),
        composer_config_id=config_id,
        draft_receipt=draft_token or idempotency_key(),
    )


def _parse_post_number(raw: object) -> int:
    try:
        return int(str(raw or ""))
    except ValueError as exc:
        raise HTTPError(status=404, detail=f"post not found: {raw}") from exc
