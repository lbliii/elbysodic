"""Network-free authoring tools. Only supplied text enters these functions."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlsplit

import yaml

from elbysodic.blueprints import preview_program_blueprint_yaml
from elbysodic.domain.boards import (
    BOARD_IMAGE_FOCAL_POINTS,
    BOARD_IMAGE_OVERLAYS,
    BOARD_IMAGE_TREATMENTS,
    BOARD_KINDS,
)
from elbysodic.domain.vocabulary import MATERIAL_TYPES, WANTED_TYPES

type Schema = dict[str, Any]


def _fields(required: str, **fields: Schema) -> Schema:
    return {
        "type": "object",
        "properties": fields,
        "required": required.split(),
        "additionalProperties": False,
    }


def _choice(values: frozenset[str]) -> Schema:
    return {"type": "string", "enum": sorted(values)}


def _rows(schema: Schema, minimum: int = 1) -> Schema:
    return {"type": "array", "items": schema, "minItems": minimum, "maxItems": 40}


_TEXT = {"type": "string", "minLength": 1, "maxLength": 4000}
_NAME = {**_TEXT, "maxLength": 120}
_SLUG = {**_NAME, "pattern": "^[a-z0-9]+(?:-[a-z0-9]+)*$"}
_CHARACTER = _fields("slug name summary", slug=_SLUG, name=_NAME, summary=_TEXT, tagline=_TEXT)
_BOARD = _fields(
    "slug name kind description",
    slug=_SLUG,
    name=_NAME,
    kind=_choice(BOARD_KINDS),
    description=_TEXT,
    tagline=_TEXT,
    image_url={
        **_TEXT,
        "description": "Public HTTPS art URL or /elbysodic-static/ path. Provide image_alt too.",
    },
    image_alt=_TEXT,
    image_treatment=_choice(BOARD_IMAGE_TREATMENTS),
    image_focal_point=_choice(BOARD_IMAGE_FOCAL_POINTS),
    image_overlay=_choice(BOARD_IMAGE_OVERLAYS),
)
BOARD_CHANGE = _fields(
    "board",
    board=_SLUG,
    changes=_fields(
        "", **{k: v for k, v in _BOARD["properties"].items() if k not in {"kind", "slug"}}
    ),
    subzones={
        **_rows(_fields("slug name description", slug=_SLUG, name=_NAME, description=_TEXT)),
        "maxItems": 5,
    },
)
_MATERIAL = _fields(
    "slug title type summary body",
    slug=_SLUG,
    title=_NAME,
    type=_choice(MATERIAL_TYPES),
    summary=_TEXT,
    body=_TEXT,
)
_WANTED = _fields(
    "slug title type summary body",
    slug=_SLUG,
    title=_NAME,
    type=_choice(WANTED_TYPES),
    summary=_TEXT,
    body=_TEXT,
    related_material=_SLUG,
)
_REALM = _fields(
    "slug name characters boards materials",
    slug=_SLUG,
    name=_NAME,
    characters=_rows(_CHARACTER),
    boards=_rows(_BOARD),
    materials=_rows(_MATERIAL),
    wanted=_rows(_WANTED, 0),
)
_TOOLS = {
    "draft_character": (
        "Prepare a roster face and a portrait brief. Pass the returned character to draft_realm.",
        _CHARACTER,
    ),
    "draft_board": (
        "Prepare a playable board and an artwork brief. Pass the returned board to draft_realm.",
        _BOARD,
    ),
    "draft_realm": (
        "Build and validate Studio Program Blueprint YAML from supplied characters, places, lore and optional wanted ads. Use the target realm slug. Does not publish or read a realm.",
        _REALM,
    ),
}


def authoring_tools() -> list[Schema]:
    return [
        {
            "name": name,
            "description": description,
            "inputSchema": schema,
            "annotations": {
                "readOnlyHint": True,
                "destructiveHint": False,
                "openWorldHint": False,
                "idempotentHint": True,
            },
        }
        for name, (description, schema) in _TOOLS.items()
    ]


def check_arguments(schema: Schema, value: object, path: str) -> None:
    """Enforce our closed subset of the advertised tool contract before rendering YAML."""
    if schema["type"] == "object":
        if not isinstance(value, dict):
            raise ValueError(f"{path} must be an object.")
        if value.keys() - schema["properties"].keys():
            raise ValueError(f"{path} contains unsupported fields. Check tools/list.")
        for key in schema["required"]:
            if key not in value:
                raise ValueError(f"{path}.{key} is required.")
        for key, child in value.items():
            check_arguments(schema["properties"][key], child, f"{path}.{key}")
    elif schema["type"] == "array":
        if (
            not isinstance(value, list)
            or not schema["minItems"] <= len(value) <= schema["maxItems"]
        ):
            raise ValueError(
                f"{path} requires {schema['minItems']} to {schema['maxItems']} entries."
            )
        for index, child in enumerate(value):
            check_arguments(schema["items"], child, f"{path}[{index}]")
    elif (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > schema.get("maxLength", 4000)
    ):
        raise ValueError(
            f"{path} requires nonempty text up to {schema.get('maxLength', 4000)} characters."
        )
    elif "pattern" in schema and not re.fullmatch(schema["pattern"], value):
        raise ValueError(f"{path} must use lowercase letters, digits and single hyphens.")
    elif "enum" in schema and value not in schema["enum"]:
        raise ValueError(f"{path} must be one of {', '.join(schema['enum'])}.")


def check_media(board: Schema) -> None:
    url = board.get("image_url")
    if bool(url) != bool(board.get("image_alt")):
        raise ValueError("Pair board image_url and image_alt.")
    if not url:
        return
    parts = urlsplit(url)
    if (
        not (url.startswith("/elbysodic-static/") or (parts.scheme == "https" and parts.hostname))
        or parts.username is not None
        or parts.password is not None
        or any(c in url for c in "<>\\\r\n\t ")
        or ".." in parts.path.split("/")
    ):
        raise ValueError("Use a public HTTPS image URL or an Elbysodic static image path.")


def author(name: str, arguments: Schema) -> Schema:
    """Return a draft with no session, database, filesystem, generation or URL access."""
    if name not in _TOOLS:
        raise ValueError("Unknown authoring tool.")
    check_arguments(_TOOLS[name][1], arguments, name)
    if name == "draft_character":
        return {
            "character": arguments,
            "portrait_brief": {
                "subject": arguments["name"],
                "direction": arguments["summary"],
                "composition": "Vertical portrait, eyes in the upper third. Keep the face legible in a square avatar crop. No lettering.",
                "handoff": "Choose artwork in the character editor. Blueprint faces contain text only.",
            },
        }
    if name == "draft_board":
        check_media(arguments)
        return {
            "board": arguments,
            "art_brief": {
                "subject": arguments["name"],
                "direction": arguments["description"],
                "composition": "Wide establishing shot. Keep important detail away from the lower title area. No lettering.",
                "focal_point": arguments.get("image_focal_point", "center"),
                "handoff": "Supply image_url and descriptive image_alt together. No image was fetched or uploaded.",
            },
        }
    for board in arguments["boards"]:
        check_media(board)
    packet = {
        "elbysodic_blueprint": 1,
        "program": {
            "slug": arguments["slug"],
            "name": arguments["name"],
            "role": {"slug": "member", "name": "Member", "is_admin": False},
        },
        **{
            field: arguments.get(field, [])
            for field in ("characters", "boards", "materials", "wanted")
        },
    }
    source = yaml.safe_dump(packet, sort_keys=False, allow_unicode=True)
    preview = preview_program_blueprint_yaml(source)
    if not preview.is_valid:
        raise ValueError(" ".join(preview.errors[:5]))
    return {
        "blueprint_yaml": source,
        "validated": True,
        "published": False,
        "review": "Open Studio → Intake → Program Blueprint in the target realm. Paste the YAML and preview the changes. Permissions and existing records are checked there.",
    }
