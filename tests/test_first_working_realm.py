"""An invite-only opening with real memberships and no seed content."""

import json
import secrets
from collections.abc import Iterator
from pathlib import Path

import pytest

from elbysodic.services import drafts
from elbysodic.services.first_scene import arrival
from elbysodic.services.forum import AppServices, bootstrap_first_realm, create_services


@pytest.fixture
def director(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[AppServices]:
    db = tmp_path / "realm.db"
    password = secrets.token_hex(16)
    monkeypatch.setenv("ELBYSODIC_DEMO_MODE", "0")
    monkeypatch.setenv("ELBYSODIC_AUTO_SEED_DEMO", "0")
    setup = bootstrap_first_realm(
        db,
        realm_name="Low Tide",
        realm_slug="low-tide",
        director_email="keeper@example.com",
        director_password=password,
        director_username="keeper",
        director_display_name="Keeper",
    )
    services = create_services(db, seed_demo=False)
    try:
        _, identity = services.login(setup.user.email, password)
        yield AppServices(services.repo, None, identity_context=identity, owns_repo=False)
    finally:
        services.close()


def prepare(director: AppServices) -> None:
    director.apply_guided_realm_builder_minimum(
        scene_hub_name="Harbor",
        premise_summary="A port returns from the depths.",
        application_summary="Give a reason to stay.",
    )
    director.update_realm_launch_status("invite-only")


def test_opening_requires_an_actual_guide_and_pauses_links(director: AppServices) -> None:
    assert director.viewer().community.launch_status == "backstage"
    with pytest.raises(ValueError, match="Complete"):
        director.update_realm_launch_status("invite-only")
    with pytest.raises(ValueError, match="Complete"):
        director.update_realm_launch_status("public-preview")
    with pytest.raises(ValueError, match="premise"):
        director.apply_guided_realm_builder_minimum()
    with pytest.raises(ValueError, match="character application"):
        director.apply_guided_realm_builder_minimum(premise_summary="Opening")
    assert not director.list_boards()
    assert not director.director_studio().materials
    prepare(director)
    pending = director.create_writer_invitation("iris@example.com")
    director.update_realm_launch_status("backstage")
    with pytest.raises(PermissionError, match="paused"):
        director.read_invitation(pending.token)
    with pytest.raises(ValueError, match="Invite-only"):
        director.reissue_writer_invitation(pending.invitation.id)
    director.update_realm_launch_status("invite-only")
    assert director.read_invitation(pending.token)[0].id == pending.invitation.id


def test_unpublished_guidance_stays_backstage(director: AppServices) -> None:
    prepare(director)
    director.update_realm_launch_status("backstage")
    director.update_material(
        "application-guide",
        title="Draft notes",
        material_type="application",
        summary="Internal draft",
        body="",
        status="draft",
    )
    packet = director.apply_guided_realm_builder_minimum()
    assert not packet.created_labels
    assert packet.application_guide.status == "draft"
    with pytest.raises(ValueError, match="Application setup"):
        director.update_realm_launch_status("invite-only")
    director.update_material(
        "application-guide",
        title="Guide",
        material_type="application",
        summary="What did you lose at sea?",
        body="Write a scene hook.",
    )
    assert director.update_realm_launch_status("invite-only").launch_status == "invite-only"


def join(director: AppServices, username: str, name: str = "") -> AppServices:
    pending = director.create_writer_invitation(f"{username}@example.com")
    accepted = director.accept_invitation(
        pending.token,
        password=secrets.token_hex(16),
        username=username,
        display_name=username.title(),
        first_face_name=name,
    )
    return AppServices(director.repo, None, identity_context=accepted.identity, owns_repo=False)


def test_director_reviews_two_writers_and_play_continues(director: AppServices) -> None:
    prepare(director)
    assert not director.viewer().roster
    first = join(director, "north", "Iris")
    second = join(director, "south")
    assert first.writer_activation().primary_href == "/applications/iris"
    assert second.writer_activation().primary_href == "/applications/new"
    iris = first.viewer().roster[0]
    assert iris.application_status == "draft"
    with pytest.raises(PermissionError):
        first.start_thread(
            board_slug="harbor", character_id=iris.id, title="Early", body="Too early."
        )
    first.update_application_draft("iris", summary="Sailor", body="Lost at sea")
    first.submit_character_application("iris")
    director.request_character_application_revision("iris", note="Who is waiting?")
    assert (
        first.read_application_review_room("iris").application.revision_notes == "Who is waiting?"
    )
    first.update_application_draft("iris", summary="Sailor", body="Her sister awaits.")
    first.submit_character_application("iris")
    assert director.read_application_review_room("iris").application.body == "Her sister awaits."
    director.accept_character_application("iris")
    second.create_character(
        name="June", summary="Keeper", application_body="On the pier.", make_default=True
    )
    second.submit_character_application("june")
    june = director.accept_character_application("june")
    assert not director.viewer().roster
    # Each new page resolves a fresh viewer after a staff decision.
    first._invalidate_viewer()
    second._invalidate_viewer()
    assert first.writer_activation().primary_href == "/boards/harbor/threads/new?open=1"
    scene = first.start_thread(
        board_slug="harbor", character_id=iris.id, title="Fog", body="A bell rang.", status="open"
    )
    assert second.writer_activation().primary_href == "/boards/harbor/threads/fog"
    step = arrival(second, second.viewer(), second.writer_activation())
    assert step is not None
    assert step.excerpt == "A bell rang."
    assert step.href.endswith("/fog")
    reply = {
        "scope": f"reply:{scene.community_id}:{scene.id}",
        "owner": second.viewer().membership.id,
        "character": june.id,
    }
    drafts.sync(
        second,
        **reply,
        action="save",
        version=0,
        raw=json.dumps({"title": "", "body": "Private reply."}),
    )
    resume = arrival(second, second.viewer(), second.writer_activation())
    assert resume is not None
    assert resume.label == "Resume draft"
    assert resume.href.endswith("/fog?as=june#reply-composer")
    assert "Private reply." not in repr(resume)
    assert arrival(first, first.viewer(), first.writer_activation()) is None
    drafts.sync(second, **reply, action="discard", version=1, raw="")
    assert arrival(second, second.viewer(), second.writer_activation()) == step
    second.reply_to_thread("harbor", scene.slug, june.id, "It rang twice.")
    assert arrival(second, second.viewer(), second.writer_activation()) is None
    assert first.my_threads().needs_reply[0].thread.id == scene.id
    assert second.my_threads().waiting_on_others[0].thread.id == scene.id
    assert first.realm_gateway()
    assert second.member_search("Harbor")
    assert not director.public_studio_network().programs
    with pytest.raises(LookupError):
        director.community_search("low-tide", "Harbor")
