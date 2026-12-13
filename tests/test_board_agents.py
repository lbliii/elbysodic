"""Credential boundaries, current permissions and atomic Studio decisions."""

from __future__ import annotations

import asyncio
import json
import sqlite3
from typing import Any

import pytest
from chirp.testing import TestClient

from elbysodic.db.seed import DemoSeed, resolve_seed_persona
from elbysodic.services import AppServices, create_services
from elbysodic.services.agents import studio_action, studio_agents
from elbysodic.web import create_app


def _staff(services: AppServices, persona: str) -> AppServices:
    actor = resolve_seed_persona(services.repo, persona)
    return AppServices(
        services.repo,
        DemoSeed(actor.community, actor.user, actor.membership, actor.character),
        owns_repo=False,
    )


def test_agent_permission_and_review_boundaries() -> None:
    async def run() -> None:
        services = create_services(":memory:")
        director = _staff(services, "xmen_staff")
        other = _staff(services, "hp_director")
        repo = services.repo
        cid = director.seed.community.id
        mid = director.seed.membership.id
        parent = repo.create_board(cid, "agent-test", "Atrium")
        private = repo.create_board(cid, "secret-test", "Invisible", is_private=True)
        repo.create_board(cid, "secret-child", "Hidden child", parent_board_id=private.id)
        repo.create_board(other.seed.community.id, "agent-test", "Other realm")
        with pytest.raises(PermissionError):
            studio_action(services, "issue", scope="propose", label="Writer")
        key = studio_action(director, "issue", scope="propose", label="Worldsmith")
        inspect = studio_action(director, "issue", scope="inspect", label="Map")
        assert key not in str(studio_agents(director))
        assert not studio_agents(other)["grants"]
        assert key not in str(list(repo.connection.iterdump()))
        with pytest.raises(sqlite3.IntegrityError, match="tenant pair"), repo.transaction():
            repo.connection.execute(
                "UPDATE agent_grants SET membership_id=?", (other.seed.membership.id,)
            )
        async with TestClient(create_app(debug=False, services=services)) as client:

            async def rpc(
                method: str,
                credential: str = key,
                expected: int = 200,
                endpoint: str = "/mcp/admin",
                **params: Any,
            ) -> dict[str, Any]:
                response = await client.post(
                    endpoint,
                    headers={
                        "Content-Type": "application/json",
                        "Authorization": "Bearer " + credential,
                    },
                    body=json.dumps(
                        {"jsonrpc": "2.0", "method": method, "params": params, "id": 3}
                    ).encode(),
                )
                assert response.status == expected
                assert "no-store" in str(response.headers).lower()
                assert "set-cookie" not in str(response.headers).lower()
                return json.loads(response.text) if response.status == 200 else {}

            await rpc("tools/list", "", 401)
            await rpc("tools/list", key[:-1], 401)
            assert "propose_board_changes" not in str(await rpc("tools/list", endpoint="/mcp"))
            assert "propose_board_changes" not in str(await rpc("tools/list", inspect))
            assert "error" in await rpc("tools/call", inspect, name="propose_board_changes")
            visible = await rpc("tools/call", name="list_boards")
            for hidden in ["Invisible", "Hidden child", "Other realm"]:
                assert hidden not in str(visible)
            assert "Atrium" in str(visible)
            args = {
                "board": parent.slug,
                "changes": {
                    "name": "After hours",
                    "image_url": "https://example.org/art.jpg",
                    "image_alt": "Dusk",
                },
                "subzones": [
                    {"name": s.title(), "slug": s, "description": "Quiet"}
                    for s in ("foyer", "roof")
                ],
            }

            async def propose(**updates: Any) -> dict[str, Any]:
                return (
                    await rpc(
                        "tools/call", name="propose_board_changes", arguments={**args, **updates}
                    )
                )["result"]

            for bad in (
                {"board": private.slug},
                {"community_id": other.seed.community.id},
                {"changes": {"is_private": "false"}},
                {"changes": {"image_url": "javascript:bad", "image_alt": "x"}},
                {"changes": {"image_url": "https://example.org/x"}},
                {"subzones": [{"name": "X", "slug": "agent-test", "description": "duplicate"}]},
            ):
                assert (await propose(**bad))["isError"]
            proposal = await propose()
            assert proposal == await propose()
            assert not proposal["isError"]
            assert repo.get_board(cid, parent.id) == parent
            assert not repo.list_child_boards(cid, parent.id)
            panel = studio_agents(director)
            assert len(panel["reviews"]) == 1
            target = panel["reviews"][0]["id"]
            with pytest.raises(ValueError, match="no longer available"):
                studio_action(other, "apply", target=target)
            repo.connection.execute("UPDATE boards SET name='Changed' WHERE id=?", (parent.id,))
            repo.connection.commit()
            with pytest.raises(ValueError, match="changed"):
                studio_action(director, "apply", target=target)
            assert not repo.list_child_boards(cid, parent.id)
            studio_action(director, "decline", target=target)
            assert not (await propose())["isError"]
            target = studio_agents(director)["reviews"][0]["id"]
            studio_action(director, "apply", target=target)
            with pytest.raises(ValueError, match="no longer available"):
                studio_action(director, "apply", target=target)
            updated = repo.get_board(cid, parent.id)
            assert updated.name == "After hours"
            assert updated.image_alt == "Dusk"
            assert {b.slug for b in repo.list_child_boards(cid, parent.id)} == {"foyer", "roof"}
            assert (
                repo.get_board_by_slug(other.seed.community.id, parent.slug).name == "Other realm"
            )
            assert not (
                await propose(
                    changes={"tagline": "New"},
                    subzones=[{"name": "Tower", "slug": "tower", "description": "Tall"}],
                )
            )["isError"]
            pending = studio_agents(director)["reviews"][0]["id"]
            repo.connection.execute(
                "UPDATE community_memberships SET role_id=? WHERE id=?",
                (repo.get_role_by_slug(cid, "member").id, mid),
            )
            repo.connection.commit()
            await rpc("tools/list", key, 401)
            with pytest.raises(PermissionError):
                studio_action(director, "apply", target=pending)
            repo.connection.execute(
                "UPDATE community_memberships SET role_id=? WHERE id=?",
                (director.seed.membership.role_id, mid),
            )
            repo.connection.commit()
            grant = next(g for g in panel["grants"] if g["scope"] == "propose")
            studio_action(director, "revoke", target=grant["id"])
            await rpc("tools/list", key, 401)
            with pytest.raises(ValueError, match="no longer available"):
                studio_action(director, "apply", target=pending)
            repo.connection.execute("UPDATE agent_grants SET expires=0")
            repo.connection.commit()
            await rpc("tools/list", inspect, 401)
        services.close()

    asyncio.run(run())
