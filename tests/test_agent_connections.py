"""Provider handoffs are deployment-specific and carry no user or realm context."""

import asyncio
import html
import json
import re
from io import BytesIO
from urllib.parse import parse_qs, urlsplit
from zipfile import ZipFile

import pytest
from chirp.testing import TestClient

from elbysodic.services import create_services
from elbysodic.services.auth import SESSION_COOKIE
from elbysodic.web import create_app

ORIGIN = "https://studio.example"
STUDIO = "/c/x-men-apocalypse/studio/agents"
PACKAGE = "/integrations/chatgpt"


def test_public_package_and_private_launchers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ELBYSODIC_OAUTH_ORIGIN", ORIGIN)
    monkeypatch.delenv("ELBYSODIC_CHATGPT_PLUGIN_URL", raising=False)

    async def run() -> None:
        services = create_services(":memory:")
        session, _ = services.login("moira@example.com", "password")
        cookie = {"Cookie": f"{SESSION_COOKIE}={session.token}"}
        async with TestClient(create_app(debug=False, services=services)) as client:
            assert "data-agent-launch" not in (await client.get(STUDIO)).text
            page = await client.get(STUDIO, headers=cookie)
            assert page.status == 200
            assert f'href="{PACKAGE}"' in page.text
            [url] = re.findall(r'href="(https://claude\.ai/[^"]+)"', page.text)
            parts = urlsplit(html.unescape(url))
            assert parts.path == "/customize/connectors"
            assert parse_qs(parts.query) == {
                "modal": ["add-custom-connector"],
                "connectorName": ["Elbysodic"],
                "connectorUrl": [ORIGIN + "/mcp/admin"],
            }
            assert page.text.count('rel="noopener noreferrer"') >= 2
            download = await client.get(PACKAGE, headers={"Host": "untrusted.example"})
            assert download.status == 200
            assert "elbysodic.zip" in str(download.headers)
            assert "no-store" in str(download.headers)
            assert (
                download.body == (await client.get(PACKAGE + "?realm=private", headers=cookie)).body
            )
            assert isinstance(download.body, bytes)
            assert session.token.encode() not in download.body
            with ZipFile(BytesIO(download.body)) as archive:
                assert set(archive.namelist()) == {"mcp.json", "plugin.json", "assets/mark.svg"}
                manifest = json.loads(archive.read("plugin.json"))
                assert manifest["homepage"] == ORIGIN
                interface = manifest["extensions"]["com.openai"]["interface"]
                assert archive.read(interface["logo"].removeprefix("./"))
                server = json.loads(archive.read("mcp.json"))["mcpServers"]["elbysodic"]
            metadata = json.loads(
                (await client.get("/.well-known/oauth-authorization-server")).text
            )
            assert server["url"] == ORIGIN + "/mcp/admin"
            assert server["type"] == "streamable-http"
            assert server["extensions"]["com.openai"]["auth"] == {
                "type": "oauth",
                "client": {"mode": "dcr"},
                "registrationUrl": metadata["registration_endpoint"],
                "authorizationUrl": metadata["authorization_endpoint"],
                "tokenUrl": metadata["token_endpoint"],
                "resource": server["url"],
                "defaultScopes": [],
                "baseScopes": metadata["scopes_supported"],
            }
            drafts = await client.get("/c/x-men-apocalypse/studio/intake", headers=cookie)
            assert f'href="{PACKAGE}?mode=drafts"' in drafts.text
            assert "connectorName=Elbysodic%20Drafts" in drafts.text
            assert "%2Fmcp%2Fadmin" not in drafts.text
            download = await client.get(PACKAGE + "?mode=drafts")
            assert isinstance(download.body, bytes)
            assert "elbysodic-drafts.zip" in str(download.headers)
            with ZipFile(BytesIO(download.body)) as archive:
                servers = json.loads(archive.read("mcp.json"))["mcpServers"]
                assert list(servers) == ["elbysodic-drafts"]
                draft = servers["elbysodic-drafts"]
                assert draft["url"] == ORIGIN + "/mcp"
                assert draft["extensions"]["com.openai"]["auth"] == {"type": "none"}
                assert "/mcp/admin" not in archive.read("mcp.json").decode()
            for invalid in (
                "https://chatgpt.com.evil.example/plugins/id",
                "https://chatgpt.com/plugins/id?redirect=x",
                "javascript:alert(1)",
            ):
                monkeypatch.setenv("ELBYSODIC_CHATGPT_PLUGIN_URL", invalid)
                assert f'href="{PACKAGE}"' in (await client.get(STUDIO, headers=cookie)).text
            listing = "https://chatgpt.com/plugins/elbysodic/example"
            monkeypatch.setenv("ELBYSODIC_CHATGPT_PLUGIN_URL", listing)
            direct = await client.get(STUDIO, headers=cookie)
            assert f'href="{listing}"' in direct.text
            assert PACKAGE not in direct.text
            monkeypatch.delenv("ELBYSODIC_OAUTH_ORIGIN")
            monkeypatch.delenv("RAILWAY_PUBLIC_DOMAIN", raising=False)
            assert (await client.get(PACKAGE)).status == 404
            local = await client.get(STUDIO, headers=cookie)
            assert "data-agent-launch" not in local.text
            assert 'id="agent-manual"' in local.text
        services.close()

    asyncio.run(run())
