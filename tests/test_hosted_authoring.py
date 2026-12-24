"""Public authoring is stateless and separate from signed-in realm traffic."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from chirp.testing import TestClient

from elbysodic.blueprints import preview_program_blueprint_yaml
from elbysodic.web import create_app

_HEADERS = {"content-type": "application/json", "accept": "application/json, text/event-stream"}
_FACE = {"name": "Jun Park", "slug": "jun-park", "summary": "Remembers the hour everyone lost."}
_BOARD = {
    "kind": "location",
    "slug": "platform",
    "name": "Platform",
    "description": "The last train waits.",
}
_REALM = {
    "slug": "nocturne",
    "name": "Nocturne",
    "characters": [_FACE],
    "boards": [_BOARD],
    "materials": [
        {
            "type": "premise",
            "slug": "opening",
            "title": "Missing",
            "summary": "A lost hour",
            "body": "Where were you?",
        }
    ],
}


def test_public_authoring_round_trip() -> None:
    async def run() -> None:
        async with TestClient(create_app(debug=False, db_path=":memory:")) as client:

            async def rpc(method: str, **params: Any) -> dict[str, Any]:
                data = {"jsonrpc": "2.0", "method": method, "id": "story", "params": params}
                response = await client.post(
                    "/mcp", headers=_HEADERS, body=json.dumps(data).encode()
                )
                assert response.status == 200, response.text[:120]
                assert "no-store" in str(response.headers).lower()
                assert "set-cookie" not in str(response.headers).lower()
                packet = json.loads(response.text)
                assert packet["id"] == "story"
                return packet

            initialized = await rpc(
                "initialize",
                protocolVersion="2025-11-25",
                capabilities={},
                clientInfo={"name": "qa", "version": "1"},
            )
            assert initialized["result"]["protocolVersion"] == "2025-11-25"
            ready = await client.post(
                "/mcp",
                headers=_HEADERS,
                body=b'{"jsonrpc":"2.0","method":"notifications/initialized"}',
            )
            assert ready.status == 202
            assert not ready.text
            listing = await rpc("tools/list")
            assert {row["name"] for row in listing["result"]["tools"]} == {
                "draft_character",
                "draft_board",
                "draft_realm",
            }
            assert all(row["annotations"]["readOnlyHint"] for row in listing["result"]["tools"])
            for name, arg in [
                ("draft_character", _FACE),
                ("draft_board", _BOARD),
                ("draft_realm", _REALM),
            ]:
                packet = await rpc("tools/call", name=name, arguments=arg)
                result = packet["result"]
                assert result["isError"] is False
                if name == "draft_realm":
                    assert (
                        result["content"][0]["text"]
                        == result["structuredContent"]["blueprint_yaml"]
                    )
                else:
                    assert json.loads(result["content"][0]["text"]) == result["structuredContent"]
            preview = preview_program_blueprint_yaml(result["structuredContent"]["blueprint_yaml"])
            assert preview.is_valid
            assert preview.blueprint is not None
            assert not preview.blueprint.is_admin
            assert preview.blueprint.characters[0].name == _FACE["name"]
            for arg in [
                {**_REALM, "role": "admin"},
                {**_REALM, "characters": [_FACE, _FACE]},
                {**_REALM, "boards": [{**_BOARD, "image_url": "https://example.org/place"}]},
                {
                    **_REALM,
                    "boards": [{**_BOARD, "image_url": "data:text/plain,test", "image_alt": "X"}],
                },
            ]:
                invalid = await rpc("tools/call", name="draft_realm", arguments=arg)
                assert invalid["result"]["isError"]
                assert "structuredContent" not in invalid["result"]
            assert (await rpc("tools/call", name="apply_blueprint"))["error"]["code"] == -32602
            assert (await rpc("resources/list"))["error"]["code"] == -32601

    asyncio.run(run())


def test_authoring_transport_limits() -> None:
    async def run() -> None:
        async with TestClient(create_app(debug=False, db_path=":memory:")) as client:
            assert (await client.get("/mcp")).status == 405
            for headers, body, status in [
                ({"origin": "https://unrelated.invalid"}, b"{}", 403),
                ({"mcp-protocol-version": "unknown"}, b"{}", 400),
                ({"content-type": "text/plain"}, b"{}", 415),
                ({}, b" " * 65537, 413),
                ({}, b"[", 400),
                ({}, b"null", 400),
            ]:
                response = await client.post("/mcp", headers={**_HEADERS, **headers}, body=body)
                assert response.status == status
            scoped = await client.post(
                "/c/x-men-apocalypse/mcp",
                headers=_HEADERS,
                body=b'{"jsonrpc":"2.0","id":1,"method":"tools/list"}',
            )
            assert "draft_character" not in scoped.text

    asyncio.run(run())
