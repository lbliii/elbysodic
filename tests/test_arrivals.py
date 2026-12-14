"""Only active invitees, submitted reviews and shared visible writing reach Launch."""

import asyncio
import secrets
from contextlib import closing

import pytest
from chirp.testing import TestClient

from elbysodic.db.seed import DemoSeed, resolve_seed_persona
from elbysodic.domain.context import RequestIdentityContext
from elbysodic.services import AppServices, create_services
from elbysodic.services.arrivals import invitation_desk
from elbysodic.web import create_app


def test_arrivals_are_tenant_scoped_and_require_distinct_writers():
    with closing(create_services(":memory:", seed_demo=False)) as root:
        repo = root.repo
        realm = repo.seed_default_community("Glass")
        cid = realm.id

        def actor(name: str, *grants: str) -> AppServices:
            user = repo.create_user(f"{name}@example.com", "unused")
            role = repo.create_role(cid, name, name, capabilities=grants)
            member = repo.create_membership(cid, user.id, role.id, name, name.title())
            return AppServices(
                repo,
                None,
                identity_context=RequestIdentityContext(cid, user.id, member.id, realm.slug),
                owns_repo=False,
            )

        director = actor("keeper", "manage_world", "manage_applications")
        manager = actor("host", "manage_world")
        writer = actor("north")
        reviewer = actor("reviewer", "manage_applications")
        for visitor in writer, reviewer:
            with pytest.raises(PermissionError):
                invitation_desk(visitor)
        member = writer.viewer().membership
        invitation = repo.create_community_invitation(
            cid,
            email="north@example.com",
            role_id=member.role_id,
            invited_by_membership_id=director.viewer().membership.id,
            token_hash=secrets.token_hex(32),
            expires_at=None,
        )
        assert not invitation_desk(director).starting
        repo.accept_community_invitation(
            invitation.id, user_id=member.user_id, membership_id=member.id
        )
        assert invitation_desk(director).starting[0].stage == "Joined"
        face = repo.create_character(cid, member.id, "iris", "Iris", application_status="draft")
        assert invitation_desk(director).starting[0].stage == "Creating a character"
        assert "Iris" not in repr(invitation_desk(director).starting)
        repo.update_character_application_status(cid, face.id, "submitted")
        assert invitation_desk(director).starting[0].href == "/applications/iris"
        assert invitation_desk(manager).starting[0].stage == "Joined"
        repo.update_character_application_status(cid, face.id, "revision_requested")
        assert invitation_desk(director).starting[0].stage == "Revising application"
        repo.update_character_application_status(cid, face.id, "accepted")

        other = repo.create_community("other", "Other")
        role = repo.create_role(other.id, "director", "Director", is_admin=True)
        cross = repo.create_membership(other.id, member.user_id, role.id, "foreign", "Foreign")
        foreign = AppServices(
            repo,
            None,
            identity_context=RequestIdentityContext(other.id, member.user_id, cross.id, other.slug),
            owns_repo=False,
        )
        assert not invitation_desk(foreign).starting

        board = repo.create_board(cid, "port", "Port")
        hidden = repo.create_board(cid, "hidden", "Hidden", is_private=True)
        for location, visibility in [(board, "private"), (hidden, "members")]:
            private = repo.create_thread(
                cid, location.id, face.id, "secret", "Secret", visibility=visibility
            )
            repo.create_post(cid, private.id, face.id, "Hidden writing")
        assert invitation_desk(director).starting[0].href == "/characters/iris"
        scene = repo.create_thread(cid, board.id, face.id, "dawn", "Dawn")
        repo.create_post(cid, scene.id, face.id, "My opening")
        alt = repo.create_character(cid, member.id, "jon", "Jon")
        repo.create_post(cid, scene.id, alt.id, "Another face")
        assert invitation_desk(director).starting[0].stage.startswith("First post")
        partner = repo.create_character(cid, manager.viewer().membership.id, "may", "May")
        reply = repo.create_post(cid, scene.id, partner.id, "A second writer")
        desk = invitation_desk(director)
        assert not desk.starting
        assert desk.writing[0].href == "/boards/port/threads/dawn#post-1"
        assert "A second writer" not in repr(desk.writing)
        manager.update_post(
            "port",
            "dawn",
            3,
            "",
            action="withdraw",
            confirmed=True,
            expected_version=f"{reply.id}:{reply.updated_at}",
        )
        assert not invitation_desk(director).writing
        repo.connection.execute(
            "UPDATE community_memberships SET is_active=0 WHERE community_id=? AND id=?",
            (cid, member.id),
        )
        assert not invitation_desk(director).starting


def test_director_launch_shows_the_review_action_without_private_text():
    async def run():
        with closing(create_services(":memory:")) as root:
            staff = resolve_seed_persona(root.repo, "xmen_staff")
            director = AppServices(
                root.repo,
                DemoSeed(staff.community, staff.user, staff.membership, staff.character),
                owns_repo=False,
            )
            invitation = director.create_writer_invitation("signup@example.com")
            arrival = director.accept_invitation(
                invitation.token,
                username="north",
                display_name="North",
                password=secrets.token_hex(24),
                first_face_name="Silver Bell",
            )
            member = AppServices(
                root.repo, None, identity_context=arrival.identity, owns_repo=False
            )
            member.update_application_draft(
                "silver-bell", summary="Private context", body="Private prose"
            )
            member.submit_character_application("silver-bell")
            app = create_app(debug=False, services=director)
            async with TestClient(app) as client:
                page = await client.get("/c/x-men-apocalypse/studio/launch")
            assert page.status == 200
            assert "Awaiting review" in page.text
            assert 'href="/c/x-men-apocalypse/applications/silver-bell"' in page.text
            assert 'href="/c/x-men-apocalypse/members/north"' in page.text
            for private in (
                "Private context",
                "Private prose",
                invitation.token,
                invitation.invitation.token_hash,
            ):
                assert private not in page.text

    asyncio.run(run())
