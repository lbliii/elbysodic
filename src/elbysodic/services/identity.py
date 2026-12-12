"""Character and writer identity read-model helpers."""

from __future__ import annotations

from typing import Protocol

from elbysodic.domain.models import (
    Board,
    Character,
    CharacterPlotHook,
    CharacterReserve,
    CommunityMembership,
    Facet,
    PlottingRoom,
    PlottingRoomParticipant,
    Post,
    Role,
    Thread,
    WantedAd,
)
from elbysodic.services import policies
from elbysodic.services.applications import (
    application_status_label,
    application_status_variant,
)
from elbysodic.services.casting import (
    CastingReadRepository,
    character_reserve_view,
    wanted_ad_summary,
)
from elbysodic.services.facets import (
    character_accent_source,
    facet_choice_groups,
    facet_tags,
)
from elbysodic.services.plot_hooks import plot_hook_summary
from elbysodic.services.plotting import plotting_room_summary
from elbysodic.services.posts import post_view
from elbysodic.services.read_models import (
    CharacterAppearance,
    CharacterProfile,
    CharacterRosterCard,
    CharacterRosterDashboard,
    CharacterThreadActivity,
    ForumView,
    MemberDirectory,
    MemberDirectoryCard,
    MemberProfile,
    MyThreadsDashboard,
    ThreadObligationItem,
    ThreadView,
    WriterCollaborator,
)
from elbysodic.services.threads import ThreadReadRepository, thread_obligations, thread_queue
from elbysodic.services.timestamps import timestamp_key


class IdentityRepository(CastingReadRepository, ThreadReadRepository, Protocol):
    def get_character_by_slug(self, community_id: int, slug: str) -> Character: ...

    def get_thread(self, community_id: int, thread_id: int) -> Thread: ...

    def get_membership_by_username(
        self,
        community_id: int,
        username: str,
    ) -> CommunityMembership: ...

    def get_role(self, community_id: int, role_id: int) -> Role: ...

    def list_posts_by_character(self, community_id: int, character_id: int) -> list[Post]: ...

    def list_wanted_ads_for_character(
        self,
        community_id: int,
        character_id: int,
    ) -> list[WantedAd]: ...

    def list_character_plot_hooks_for_character(
        self,
        community_id: int,
        character_id: int,
        *,
        status: str | None = "open",
    ) -> list[CharacterPlotHook]: ...

    def get_character_plot_hook(
        self,
        community_id: int,
        plot_hook_id: int,
    ) -> CharacterPlotHook: ...

    def list_character_plot_hook_facets(
        self,
        community_id: int,
        plot_hook_id: int,
    ) -> list[Facet]: ...

    def list_character_reserves(
        self,
        community_id: int,
        character_id: int,
    ) -> list[CharacterReserve]: ...

    def list_plotting_rooms_for_character(
        self,
        community_id: int,
        character_id: int,
        *,
        status: str | None = None,
    ) -> list[PlottingRoom]: ...

    def list_plotting_room_participants(
        self,
        community_id: int,
        plotting_room_id: int,
    ) -> list[PlottingRoomParticipant]: ...


def selected_character(
    repo: IdentityRepository,
    viewer: ForumView,
    character_slug: str | None,
) -> Character | None:
    if not character_slug:
        return None
    character = repo.get_character_by_slug(viewer.community.id, character_slug)
    if character.membership_id != viewer.membership.id:
        raise PermissionError(
            f"membership {viewer.membership.id} cannot filter by character {character.id}"
        )
    return character


def character_roster_dashboard(
    repo: IdentityRepository,
    viewer: ForumView,
) -> CharacterRosterDashboard:
    queue = thread_queue(repo, viewer, {c.id for c in viewer.roster})
    return CharacterRosterDashboard(
        cards=[
            _character_roster_card(repo, viewer, _activity(c, queue.by_character[c.id]))
            for c in viewer.roster
        ]
    )


def _character_roster_card(
    repo: IdentityRepository,
    viewer: ForumView,
    activity: CharacterThreadActivity,
) -> CharacterRosterCard:
    character = activity.character
    accent = character_accent_source(repo, viewer.community, character)
    return CharacterRosterCard(
        character=character,
        accent_color=accent.color,
        accent_source_label=accent.label,
        accent_source_detail=accent.detail,
        is_default=viewer.membership.default_character_id == character.id,
        activity=activity,
        application_status_label=application_status_label(character.application_status),
        application_status_variant=application_status_variant(character.application_status),
    )


def member_directory(repo: IdentityRepository, viewer: ForumView) -> MemberDirectory:
    return MemberDirectory(
        cards=[
            member_directory_card(repo, viewer, membership)
            for membership in repo.list_memberships(viewer.community.id)
            if membership.is_active
        ]
    )


def member_profile(repo: IdentityRepository, viewer: ForumView, username: str) -> MemberProfile:
    membership = repo.get_membership_by_username(viewer.community.id, username)
    if not membership.is_active:
        raise LookupError(f"membership not found in community {viewer.community.id}: {username}")
    role = repo.get_role(viewer.community.id, membership.role_id)
    roster = repo.list_characters(viewer.community.id, membership.id)
    roster_ids = {character.id for character in roster}
    active_threads = thread_obligations(repo, viewer, roster_ids)
    return MemberProfile(
        membership=membership,
        role=role,
        role_badge_variant=_role_badge_variant(membership, role),
        roster=roster,
        default_character=default_character(roster, membership.default_character_id),
        known_for=known_for_characters(repo, viewer, roster, limit=3),
        collaborators=writer_collaborators(
            repo,
            viewer,
            membership,
            roster_ids,
            limit=4,
        ),
        visible_post_count=len(visible_character_posts(repo, viewer, roster_ids)),
        visible_thread_count=len(active_threads),
        active_threads=active_threads,
        started_threads=[item for item in active_threads if item.is_started_by_roster],
        recent_posts=recent_character_posts(repo, viewer, roster_ids, limit=8),
        is_current_member=membership.id == viewer.membership.id,
    )


def character_profile(
    repo: IdentityRepository,
    viewer: ForumView,
    character_slug: str,
) -> CharacterProfile:
    character = repo.get_character_by_slug(viewer.community.id, character_slug)
    owner_membership = repo.get_membership(viewer.community.id, character.membership_id)
    if not owner_membership.is_active:
        raise LookupError(
            f"character not found in community {viewer.community.id}: {character_slug}"
        )
    can_manage = character.membership_id == viewer.membership.id
    activity = character_activity(repo, viewer, character)
    character_facets = repo.list_character_facets(viewer.community.id, character.id)
    accent = character_accent_source(repo, viewer.community, character)
    return CharacterProfile(
        character=character,
        accent_color=accent.color,
        accent_source_label=accent.label,
        accent_source_detail=accent.detail,
        owner_membership=owner_membership,
        facets=facet_tags(repo, viewer.community.id, character_facets),
        facet_choices=facet_choice_groups(
            repo,
            viewer.community.id,
            {facet.id for facet in character_facets},
        ),
        plotting_rooms=[
            plotting_room_summary(repo, viewer.community.id, room)
            for room in repo.list_plotting_rooms_for_character(
                viewer.community.id,
                character.id,
            )
            if room.status != "done"
        ],
        plot_hooks=[
            plot_hook_summary(repo, viewer.community.id, plot_hook)
            for plot_hook in repo.list_character_plot_hooks_for_character(
                viewer.community.id,
                character.id,
                status=None if can_manage else "open",
            )
            if plot_hook.status != "archived" or can_manage
        ],
        wanted_ads=[
            wanted_ad_summary(repo, viewer.community.id, wanted_ad)
            for wanted_ad in repo.list_wanted_ads_for_character(
                viewer.community.id,
                character.id,
            )
        ],
        reserves=[
            character_reserve_view(repo, viewer.community.id, reserve)
            for reserve in repo.list_character_reserves(viewer.community.id, character.id)
        ],
        application_status_label=application_status_label(character.application_status),
        application_status_variant=application_status_variant(character.application_status),
        is_default=can_manage and viewer.membership.default_character_id == character.id,
        can_manage=can_manage,
        post_count=len(visible_character_posts(repo, viewer, {character.id})),
        thread_count=len(activity.started_by_character),
        activity=activity,
        recent_posts=recent_character_posts(repo, viewer, {character.id}, limit=5),
    )


def character_activity(
    repo: IdentityRepository,
    viewer: ForumView,
    character: Character,
) -> CharacterThreadActivity:
    return _activity(character, thread_obligations(repo, viewer, {character.id}))


def _activity(character: Character, items: list[ThreadObligationItem]) -> CharacterThreadActivity:
    return CharacterThreadActivity(
        character=character,
        needs_reply=[item for item in items if item.needs_reply],
        waiting_on_others=[item for item in items if item.waiting_on_others],
        started_by_character=[item for item in items if item.is_started_by_roster],
        participated=items,
    )


def my_threads_dashboard(
    repo: IdentityRepository,
    viewer: ForumView,
    character_slug: str | None = None,
) -> MyThreadsDashboard:
    selected = selected_character(repo, viewer, character_slug)
    queue = thread_queue(repo, viewer, {c.id for c in viewer.roster})
    items = queue.by_character[selected.id] if selected else queue.together
    return MyThreadsDashboard(
        needs_reply=[item for item in items if item.needs_reply],
        waiting_on_others=[item for item in items if item.waiting_on_others],
        started_by_me=[item for item in items if item.is_started_by_roster],
        participated=items,
        selected_character=selected,
        roster_activity=[_activity(c, queue.by_character[c.id]) for c in viewer.roster],
    )


def reply_character(
    viewer: ForumView,
    scene: ThreadView,
    *,
    resume: bool,
    submitted_id: int | None = None,
) -> Character | None:
    """Resolve a composer choice without changing the writer's active character."""
    current = viewer.current_character
    if current is None:
        return None
    owned = {
        c.id: c
        for c in viewer.roster
        if c.community_id == viewer.community.id and c.membership_id == viewer.membership.id
    }
    if submitted_id is not None:
        return owned.get(submitted_id, current)
    if resume and scene.can_reply:
        for entry in reversed(scene.posts):
            post = entry.post
            if (
                post.community_id == viewer.community.id
                and post.author_membership_id == viewer.membership.id
                and post.author_character_id in owned
            ):
                return owned[post.author_character_id]
    return current


def member_directory_card(
    repo: IdentityRepository,
    viewer: ForumView,
    membership: CommunityMembership,
) -> MemberDirectoryCard:
    role = repo.get_role(viewer.community.id, membership.role_id)
    roster = repo.list_characters(viewer.community.id, membership.id)
    roster_ids = {character.id for character in roster}
    active_threads = thread_obligations(repo, viewer, roster_ids)
    latest_posts = recent_character_posts(repo, viewer, roster_ids, limit=1)
    return MemberDirectoryCard(
        membership=membership,
        role=role,
        role_badge_variant=_role_badge_variant(membership, role),
        roster=roster,
        default_character=default_character(roster, membership.default_character_id),
        known_for=known_for_characters(repo, viewer, roster, limit=2),
        visible_post_count=len(visible_character_posts(repo, viewer, roster_ids)),
        active_thread_count=len(active_threads),
        latest_post=latest_posts[0] if latest_posts else None,
        is_current_member=membership.id == viewer.membership.id,
    )


def _role_badge_variant(membership: CommunityMembership, role: Role) -> str:
    if any(
        policies.has_capability(membership, role, capability)
        for capability in policies.ADMIN_CAPABILITIES
    ):
        return "warning"
    return "muted"


def default_character(
    roster: list[Character],
    default_character_id: int | None,
) -> Character | None:
    if default_character_id is None:
        return roster[0] if roster else None
    return next(
        (character for character in roster if character.id == default_character_id),
        roster[0] if roster else None,
    )


def visible_character_posts(
    repo: IdentityRepository,
    viewer: ForumView,
    character_ids: set[int],
) -> list[CharacterAppearance]:
    if not character_ids:
        return []
    visible_boards = {
        board.id: board
        for board in repo.list_boards(viewer.community.id)
        if policies.can_view_board(viewer.membership, board, viewer.role)
    }
    items: list[CharacterAppearance] = []
    for character_id in character_ids:
        for post in repo.list_posts_by_character(viewer.community.id, character_id):
            thread = repo.get_thread(viewer.community.id, post.thread_id)
            board = visible_boards.get(thread.board_id)
            if board is None:
                continue
            items.append(
                CharacterAppearance(
                    post=post_view(repo, viewer.community.id, post),
                    thread=thread,
                    board=board,
                )
            )
    return sorted(
        items,
        key=lambda item: (timestamp_key(item.post.post.created_at), item.post.post.id),
        reverse=True,
    )


def recent_character_posts(
    repo: IdentityRepository,
    viewer: ForumView,
    character_ids: set[int],
    *,
    limit: int,
) -> list[CharacterAppearance]:
    return visible_character_posts(repo, viewer, character_ids)[:limit]


def known_for_characters(
    repo: IdentityRepository,
    viewer: ForumView,
    roster: list[Character],
    *,
    limit: int,
) -> list[Character]:
    if not roster:
        return []
    appearances = visible_character_posts(
        repo,
        viewer,
        {character.id for character in roster},
    )
    counts: dict[int, int] = {}
    latest: dict[int, tuple[str, int]] = {}
    for appearance in appearances:
        character_id = appearance.post.author.id
        counts[character_id] = counts.get(character_id, 0) + 1
        latest[character_id] = max(
            latest.get(character_id, ("", 0)),
            (
                appearance.post.post.created_at,
                appearance.post.post.id,
            ),
        )
    ranked = sorted(
        roster,
        key=lambda character: (
            counts.get(character.id, 0),
            latest.get(character.id, ("", 0)),
            character.name.lower(),
        ),
        reverse=True,
    )
    return ranked[:limit]


def writer_collaborators(
    repo: IdentityRepository,
    viewer: ForumView,
    membership: CommunityMembership,
    roster_ids: set[int],
    *,
    limit: int,
) -> list[WriterCollaborator]:
    if not roster_ids:
        return []
    visible_boards = {
        board.id: board
        for board in repo.list_boards(viewer.community.id)
        if policies.can_view_board(viewer.membership, board, viewer.role)
    }
    counts: dict[int, int] = {}
    latest: dict[int, tuple[str, int, Thread, Board]] = {}
    for thread in repo.list_threads(viewer.community.id):
        board = visible_boards.get(thread.board_id)
        if board is None:
            continue
        posts = repo.list_posts(viewer.community.id, thread.id)
        if not any(
            post.author_membership_id == membership.id or post.author_character_id in roster_ids
            for post in posts
        ):
            continue
        other_membership_ids = {
            post.author_membership_id
            for post in posts
            if post.author_membership_id != membership.id
        }
        for other_id in other_membership_ids:
            counts[other_id] = counts.get(other_id, 0) + 1
            candidate = (thread.updated_at, thread.id, thread, board)
            if candidate[:2] > latest.get(other_id, ("", 0, thread, board))[:2]:
                latest[other_id] = candidate
    collaborators: list[WriterCollaborator] = []
    for membership_id, shared_thread_count in counts.items():
        try:
            collaborator = repo.get_membership(viewer.community.id, membership_id)
        except LookupError:
            continue
        if not collaborator.is_active:
            continue
        _stamp, _thread_id, latest_thread, latest_board = latest[membership_id]
        collaborators.append(
            WriterCollaborator(
                membership=collaborator,
                shared_thread_count=shared_thread_count,
                latest_thread=latest_thread,
                latest_board=latest_board,
            )
        )
    return sorted(
        collaborators,
        key=lambda item: (
            item.shared_thread_count,
            timestamp_key(item.latest_thread.updated_at),
            item.membership.display_name.lower(),
        ),
        reverse=True,
    )[:limit]
