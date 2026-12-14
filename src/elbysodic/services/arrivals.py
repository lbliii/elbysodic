"""Guide a director from a writer's invitation to their first shared scene."""

from dataclasses import dataclass

from elbysodic.db.repositories.arrivals import Arrival, invited_writers
from elbysodic.services import AppServices, policies
from elbysodic.services.forum import InvitationManagementItem


@dataclass(frozen=True, slots=True)
class WriterStep:
    name: str
    member_href: str
    stage: str
    action: str = ""
    href: str = ""


@dataclass(frozen=True, slots=True)
class InvitationDesk:
    pending: list[InvitationManagementItem]
    history: list[InvitationManagementItem]
    starting: list[WriterStep]
    writing: list[WriterStep]


def _step(row: Arrival) -> WriterStep:
    name = row.name or row.username
    member_href = f"/members/{row.username}"
    if row.post_number is not None:
        return WriterStep(
            name,
            member_href,
            "First exchange" if row.shared else "First post · No partner yet",
            row.title or "Read scene",
            f"/boards/{row.board_slug}/threads/{row.thread_slug}#post-{row.post_number}",
        )
    if row.application_status == "accepted":
        return WriterStep(
            name,
            member_href,
            "Ready for a scene",
            row.face or "Character",
            f"/characters/{row.face_slug}",
        )
    if row.application_status == "submitted":
        return WriterStep(
            name,
            member_href,
            "Awaiting review",
            f"Review {row.face}",
            f"/applications/{row.face_slug}",
        )
    if row.application_status == "revision_requested":
        return WriterStep(name, member_href, "Revising application")
    if row.application_status == "draft":
        return WriterStep(name, member_href, "Creating a character")
    return WriterStep(name, member_href, "Joined")


def invitation_desk(services: AppServices) -> InvitationDesk:
    # The existing invitation policy checks manage_world before returning any data.
    invitations = services.writer_invitations()
    pending = [item for item in invitations if item.can_revoke]
    history = [item for item in invitations if not item.can_revoke]
    starting: list[WriterStep] = []
    writing: list[WriterStep] = []
    if any(item.invitation.accepted_membership_id is not None for item in history):
        viewer = services.viewer()
        arrivals = invited_writers(
            services.repo,
            viewer.community.id,
            can_review=policies.can_manage_applications(viewer.membership, viewer.role),
        )
        for row in arrivals:
            (writing if row.shared else starting).append(_step(row))
    return InvitationDesk(pending, history, starting, writing)
