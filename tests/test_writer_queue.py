"""Writer Desk keeps a single scene history across the writer's roster."""

from dataclasses import replace

from elbysodic.services import create_services
from elbysodic.services.identity import my_threads_dashboard, reply_character
from tests._sql_probe import trace_sql


def test_queue_loads_once_and_preserves_distinct_turns_in_a_shared_scene() -> None:
    services = create_services(path=":memory:")
    viewer = services.viewer()
    active = viewer.current_character
    assert active
    assert active.name == "Rogue"
    with trace_sql(services.repo.connection) as one:
        my_threads_dashboard(services.repo, replace(viewer, roster=[active]))
    with trace_sql(services.repo.connection) as all_faces:
        queue = my_threads_dashboard(services.repo, viewer)
    assert all_faces.count == one.count
    assert not all_faces.writes
    assert (
        sum(
            "FROM posts WHERE" in " ".join(sql.split())
            and "ORDER BY thread_id, post_number" in " ".join(sql.split())
            for sql in all_faces.statements
        )
        == 1
    )
    shared = next(item for item in queue.participated if item.thread.slug == "open-thread-roster")
    assert shared in queue.waiting_on_others
    desk = services.writer_desk()
    assert shared in desk.unread_scenes
    assert not any(item.needs_reply for item in desk.unread_scenes)
    assert [item.thread.id for item in desk.continuation] == [
        item.thread.id for item in (queue.needs_reply + queue.waiting_on_others)[:4]
    ]
    assert shared.last_own_post
    assert shared.last_own_post.author.name == "Magneto"
    selected = services.my_threads(character_slug=active.slug)
    as_rogue = next(item for item in selected.needs_reply if item.thread == shared.thread)
    assert as_rogue.last_own_post
    assert as_rogue.last_own_post.author == active
    assert as_rogue.is_started_by_roster
    assert selected.roster_activity == queue.roster_activity


def test_queue_includes_joined_faces_but_excludes_hidden_scenes_and_foreign_faces() -> None:
    services = create_services(path=":memory:")
    repo = services.repo
    viewer = services.viewer()
    realm = viewer.community.id
    other = next(c for c in repo.list_communities() if c.id != realm)
    foreign = repo.list_community_characters(other.id)
    assert foreign
    assert repo.list_threads_involving_characters(realm, [c.id for c in foreign]) == []
    face = next(c for c in viewer.roster if c.name == "Storm")
    scene = services.read_thread("danger-room", "sentinel-drill")
    repo.add_thread_participant(realm, scene.thread.id, face.id)
    joined = services.my_threads(character_slug=face.slug)
    assert [item.thread for item in joined.needs_reply] == [scene.thread]
    assert joined.needs_reply[0].last_own_post is None
    repo.connection.execute(
        "UPDATE boards SET is_private = 1 WHERE community_id = ? AND id = ?",
        (realm, scene.board.id),
    )
    member = replace(viewer, role=replace(viewer.role, is_admin=False, capabilities=frozenset()))
    queue = my_threads_dashboard(repo, member)
    assert all(i.board.id != scene.board.id for i in queue.participated)
    assert all(i.board.id != scene.board.id for a in queue.roster_activity for i in a.participated)


def test_resume_falls_back_to_active_face_when_ownership_changes() -> None:
    services = create_services(path=":memory:")
    viewer = services.viewer()
    active = viewer.current_character
    assert active
    scene = services.read_thread("plotting", "cerebro-after-hours")
    assert reply_character(replace(viewer, roster=[active]), scene, resume=True) == active
    assert reply_character(viewer, scene, resume=True, submitted_id=-1) == active
    assert (
        reply_character(replace(viewer, roster=[], current_character=None), scene, resume=True)
        is None
    )
