"""Provider handoffs contain only public deployment metadata, never realm state."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit
from zipfile import ZipFile, ZipInfo

from chirp.http.request import Request

from elbysodic.services.oauth import RESOURCE, SCOPES
from elbysodic.web.oauth import AUTHORIZE, EXCHANGE_PATH, REGISTER, issuer_for

PACKAGE_PATH = "/integrations/chatgpt"
PLUGINS = "https://chatgpt.com/plugins"
CLAUDE = "https://claude.ai/customize/connectors"
_SCHEMA = "https://agent-plugins.org/schemas/1.0.0/"
_MARK = Path(__file__).parent / "static/brand/elbysodic-mark.svg"


@dataclass(frozen=True, slots=True)
class ProviderLinks:
    endpoint: str
    claude: str
    listing: str
    filename: str = "elbysodic.zip"
    package: str = PACKAGE_PATH
    plugins: str = PLUGINS


def provider_links(request: Request, *, drafts: bool = False) -> ProviderLinks:
    resource = "/mcp" if drafts else RESOURCE
    try:
        issuer = issuer_for(request)
    except ValueError:
        return ProviderLinks(resource, "", "")
    endpoint = issuer + resource
    if not _hosted(issuer):
        return ProviderLinks(endpoint, "", "")
    query = urlencode(
        {
            "modal": "add-custom-connector",
            "connectorName": "Elbysodic Drafts" if drafts else "Elbysodic",
            "connectorUrl": endpoint,
        },
        quote_via=quote,
    )
    setting = "ELBYSODIC_CHATGPT_DRAFTS_URL" if drafts else "ELBYSODIC_CHATGPT_PLUGIN_URL"
    listing = os.environ.get(setting, "").strip()
    if not re.fullmatch(
        r"https://chatgpt\.com/(?:plugins|apps)/[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*/?", listing
    ):
        listing = ""
    return ProviderLinks(
        endpoint,
        f"{CLAUDE}?{query}",
        listing,
        filename="elbysodic-drafts.zip" if drafts else "elbysodic.zip",
        package=PACKAGE_PATH + ("?mode=drafts" if drafts else ""),
    )


def _hosted(issuer: str) -> bool:
    parts = urlsplit(issuer)
    return parts.scheme == "https" and parts.hostname not in (None, "localhost", "127.0.0.1", "::1")


def plugin_zip(issuer: str, *, drafts: bool = False) -> bytes:
    """Generate the ChatGPT import package from the same issuer as MCP discovery."""
    if not _hosted(issuer):
        raise ValueError("A hosted HTTPS server is required.")
    name = "elbysodic-drafts" if drafts else "elbysodic"
    manifest = {
        "$schema": _SCHEMA + "plugin.schema.json",
        "name": name,
        "version": "1.0.0",
        "description": "Draft realms and characters from your notes without connecting a realm."
        if drafts
        else "Explore one Elbysodic realm's board map and propose board edits and subzones for review in Studio.",
        "homepage": issuer,
        "author": {"name": "Elbysodic", "url": issuer},
        "extensions": {
            "com.openai": {
                "interface": {
                    "displayName": "Elbysodic Drafts" if drafts else "Elbysodic",
                    "shortDescription": "Draft realms and characters from notes."
                    if drafts
                    else "Explore your realm and propose board edits.",
                    "defaultPrompt": [
                        "Turn my notes into a realm blueprint.",
                        "Help me draft a character.",
                    ]
                    if drafts
                    else [
                        "Show me the locations in my realm.",
                        "Suggest two subzones for one of my locations.",
                    ],
                    "brandColor": "#B8C2FB",
                    "logo": "./assets/mark.svg",
                }
            }
        },
    }
    auth = (
        {"type": "none"}
        if drafts
        else {
            "type": "oauth",
            "authorizationUrl": issuer + AUTHORIZE,
            "tokenUrl": issuer + EXCHANGE_PATH,
            "registrationUrl": issuer + REGISTER,
            "client": {"mode": "dcr"},
            "resource": issuer + RESOURCE,
            "defaultScopes": [],
            "baseScopes": SCOPES,
        }
    )
    mcp = {
        "$schema": _SCHEMA + "mcp.schema.json",
        "mcpServers": {
            name: {
                "type": "streamable-http",
                "url": issuer + ("/mcp" if drafts else RESOURCE),
                "extensions": {"com.openai": {"auth": auth}},
            }
        },
    }
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        for name, doc in (("plugin.json", manifest), ("mcp.json", mcp)):
            archive.writestr(ZipInfo(name), json.dumps(doc, indent=2, ensure_ascii=False) + "\n")
        archive.writestr(ZipInfo("assets/mark.svg"), _MARK.read_bytes())
    return buffer.getvalue()
