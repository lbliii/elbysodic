"""Writer arrival, private feedback, and application correction."""

import asyncio
from urllib.parse import urlencode

from chirp.testing import TestClient

from elbysodic.db.seed import DemoSeed, resolve_seed_persona
from elbysodic.services import AppServices, create_services
from elbysodic.services.auth import hash_password
from elbysodic.web import create_app

_FORM = {"Content-Type": "application/x-www-form-urlencoded"}


def director(root: AppServices) -> AppServices:
    staff = resolve_seed_persona(root.repo, "xmen_staff")
    return AppServices(
        root.repo,
        DemoSeed(staff.community, staff.user, staff.membership, staff.character),
        owns_repo=False,
    )


def test_existing_account_chooses_password_mode_without_email_lookup() -> None:
    async def run() -> None:
        services = create_services(":memory:")
        email = "returning@example.com"
        existing = services.repo.create_user(email, hash_password("an-existing-password"))
        invitation = director(services).create_writer_invitation(email)
        path = f"/invite/{invitation.token}"
        returning = path + "?account=existing"
        form = {"username": "tide", "display_name": "Tide", "first_face_name": "Gull"}
        async with TestClient(create_app(debug=False, services=services)) as client:
            fresh = await client.get(path)
            reuse = await client.get(returning)
            refused = await client.post(
                returning,
                body=urlencode({**form, "password": "wrong-secret"}).encode(),
                headers=_FORM,
            )
            accepted = await client.post(
                returning,
                body=urlencode({**form, "password": "an-existing-password"}).encode(),
                headers=_FORM,
            )
            spent = await client.get(returning)
            missing = await client.get("/invite/missing-link", headers={"HX-Request": "true"})
        assert spent.status == 403
        assert missing.status == 404
        for page in (spent, missing):
            policy = {k.lower(): v for k, v in page.headers}
            assert "no-store" in policy["cache-control"]
            assert policy["referrer-policy"] == "no-referrer"
            assert "This invitation is unavailable" in page.text
            assert invitation.token not in page.text
        assert 'autocomplete="new-password"' in fresh.text
        assert 'href="?account=existing"' in fresh.text
        assert 'autocomplete="current-password"' in reuse.text
        assert 'href="/login/recover"' in reuse.text
        assert 'role="alert"' in refused.text
        assert "wrong-secret" not in refused.text
        assert 'value="Gull"' in refused.text
        assert 'value="Tide"' in refused.text
        assert accepted.status == 302
        local = services.repo.get_membership_for_user(
            invitation.invitation.community_id, existing.id
        )
        assert local.username == "tide"
        assert (
            services.repo.get_character_by_slug(local.community_id, "gull").application_status
            == "draft"
        )

    asyncio.run(run())


def test_review_shows_only_sent_feedback_and_brings_the_next_step_forward() -> None:
    async def run() -> None:
        writer = create_services(":memory:")
        lead = director(writer)
        face = writer.create_character(name="Tide Bell", application_body="Sailor")
        writer.submit_character_application(face.slug)
        url = f"/applications/{face.slug}"
        async with TestClient(create_app(debug=False, services=writer)) as client:
            lead.update_application_review(
                face.slug,
                revision_notes="Work in progress",
                staff_notes="Staff thoughts",
                checklist="Internal only",
            )
            waiting = await client.get(url)
            assert "With your director" in waiting.text
            assert "Work in progress" not in waiting.text
            assert "Staff thoughts" not in waiting.text
            assert "Internal only" not in waiting.text
            lead.request_character_application_revision(face.slug, note="Who waited on shore?")
            changes = await client.get(url)
            assert "Who waited on shore?" in changes.text
            assert "Resubmit application" in changes.text
            writer.update_application_draft(face.slug, summary="Sailor", body="Her sister.")
            writer.submit_character_application(face.slug)
            lead.accept_character_application(face.slug)
            approved = await client.get(url)
            before, after = approved.text.split("<summary>Status History</summary>")
            assert "Who waited on shore?" not in before
            assert "Who waited on shore?" in after
            assert before.index("Accepted face handoff") < before.index("Applicant Notes")
            assert "Her sister." in before

    asyncio.run(run())


def test_missing_required_choice_does_not_discard_other_director_fields() -> None:
    async def run() -> None:
        writer = create_services(":memory:")
        fields = {
            field.field_key: field.id
            for field in writer.repo.list_application_template_fields(writer.viewer().community.id)
        }
        async with TestClient(create_app(debug=False, services=writer)) as client:
            response = await client.post(
                "/applications/new",
                body=urlencode(
                    {
                        "name": "Harbor",
                        f"application_field_{fields['faction_claim']}": "X-Men",
                        "body": "A new arrival.",
                    }
                ).encode(),
                headers=_FORM,
            )
        assert "Face claim is required" in response.text
        assert 'value="X-Men" selected' in response.text
        assert "A new arrival." in response.text

    asyncio.run(run())
