"""Encrypted off-volume copies. Only operators hold the RSA recovery key."""

import base64
import hashlib
import logging
import os
import re
import secrets
import tempfile
from collections.abc import Iterator
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, BinaryIO

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from elbysodic.db.snapshot import verify_copy

logger = logging.getLogger(__name__)
HEADER = b"ELBYSODIC-1\x00"
WRAPPED = 384
CHUNK = 1024 * 1024
SETTINGS = ("ENDPOINT", "BUCKET", "REGION", "ACCESS_KEY_ID", "SECRET_ACCESS_KEY", "PUBLIC_KEY")
MARKER = ".verified-remote"


def _oaep() -> padding.OAEP:
    return padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=HEADER)


def _blocks(stream: BinaryIO) -> Iterator[bytes]:
    while block := stream.read(CHUNK):
        yield block


def _seal(source: Path, output: Path, public: rsa.RSAPublicKey) -> tuple[bytes, bytes]:
    if public.key_size != WRAPPED * 8:
        raise ValueError("Expected a 3072-bit recovery key")
    secret = secrets.token_bytes(32)
    nonce = secrets.token_bytes(12)
    envelope = HEADER + public.encrypt(secret, _oaep()) + nonce
    digest = hashlib.sha256()
    writer = Cipher(algorithms.AES(secret), modes.GCM(nonce)).encryptor()
    writer.authenticate_additional_data(envelope)
    with source.open("rb") as src, output.open("xb") as dest:
        dest.write(envelope)
        for block in _blocks(src):
            digest.update(block)
            dest.write(writer.update(block))
        dest.write(writer.finalize())
        dest.write(writer.tag)
    return secret, digest.digest()


def _open_copy(
    archive: Path,
    target: Path,
    *,
    recovery: rsa.RSAPrivateKey | None = None,
    upload_secret: bytes | None = None,
) -> bytes:
    """Target must be inside a fresh private temporary directory until authentication."""
    digest = hashlib.sha256()
    with archive.open("rb") as src:
        envelope = src.read(len(HEADER) + WRAPPED + 12)
        if not envelope.startswith(HEADER) or len(envelope) != len(HEADER) + WRAPPED + 12:
            raise ValueError("Invalid archive header")
        secret = (
            recovery.decrypt(envelope[len(HEADER) : -12], _oaep()) if recovery else upload_secret
        )
        if secret is None:
            raise ValueError("Missing recovery key")
        reader = Cipher(algorithms.AES(secret), modes.GCM(envelope[-12:])).decryptor()
        reader.authenticate_additional_data(envelope)
        tail = b""
        with target.open("xb") as dest:
            for block in _blocks(src):
                data = tail + block
                tail = data[-16:]
                clear = reader.update(data[:-16])
                dest.write(clear)
                digest.update(clear)
            dest.write(reader.finalize_with_tag(tail))
    verify_copy(target)
    return digest.digest()


def recover(archive: Path, output: Path, private_key: Path) -> None:
    """Authenticate and check SQLite before exposing a new isolated candidate."""
    key = serialization.load_pem_private_key(private_key.read_bytes(), password=None)
    if not isinstance(key, rsa.RSAPrivateKey):
        raise TypeError("Expected a private RSA key")
    if output.name.lower().endswith(("-shm", "-wal", "-journal")) or any(
        os.path.lexists(str(output) + s) for s in ("", "-shm", "-wal", "-journal")
    ):
        raise FileExistsError("Choose an unused path in an isolated directory")
    with tempfile.TemporaryDirectory(dir=output.parent) as work:
        candidate = Path(work) / "candidate.sqlite3"
        _open_copy(archive, candidate, recovery=key)
        candidate.chmod(0o600)
        os.link(candidate, output)


def _client(settings: dict[str, str]) -> Any:
    import boto3
    from botocore.config import Config

    if not settings["ENDPOINT"].startswith("https://"):
        raise ValueError("Expected a private HTTPS endpoint")
    return boto3.client(
        "s3",
        region_name=settings["REGION"],
        endpoint_url=settings["ENDPOINT"],
        aws_access_key_id=settings["ACCESS_KEY_ID"],
        aws_secret_access_key=settings["SECRET_ACCESS_KEY"],
        config=Config(
            s3={"addressing_style": "virtual"},
            connect_timeout=5,
            read_timeout=45,
            retries={"total_max_attempts": 3},
            request_checksum_calculation="when_required",
            response_checksum_validation="when_required",
        ),
    )


def _upload(client: Any, bucket: str, key: str, source: Path, public: rsa.RSAPublicKey) -> None:
    with tempfile.TemporaryDirectory() as work:
        sealed = Path(work) / "sealed"
        secret, digest = _seal(source, sealed, public)
        size = sealed.stat().st_size
        with sealed.open("rb") as body:
            client.put_object(Bucket=bucket, Key=key, Body=body, ContentLength=size)
        remote = client.get_object(Bucket=bucket, Key=key)
        with closing(remote["Body"]) as stream, sealed.open("wb") as dest:
            if remote["ContentLength"] != size:
                raise ValueError("Wrong archive length")
            for block in _blocks(stream):
                dest.write(block)
        restored = _open_copy(sealed, Path(work) / "verification.db", upload_secret=secret)
        if not secrets.compare_digest(restored, digest):
            raise ValueError("Archive readback mismatch")
        logger.warning("Verified encrypted SQLite readback %s", source.name)


def _objects(client: Any, bucket: str, prefix: str) -> list[str]:
    return [
        item["Key"]
        for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix)
        for item in page.get("Contents", [])
    ]


def sync(directory: Path) -> None:
    config = {k: os.getenv("ELB_BACKUP_" + k, "") for k in SETTINGS}
    if not any(config.values()):
        return
    if not all(config.values()):
        raise ValueError("Incomplete off-volume configuration")
    public_bytes = base64.b64decode(config["PUBLIC_KEY"], validate=True)
    public = serialization.load_der_public_key(public_bytes)
    if not isinstance(public, rsa.RSAPublicKey):
        raise TypeError("Expected an RSA recovery key")
    client = _client(config)
    bucket = config["BUCKET"]
    root = "writing/v1/" + hashlib.sha256(public_bytes).hexdigest()[:20] + "/"
    existing = _objects(client, bucket, root)
    for kind, pattern, retain in (
        ("daily", r"\d{8}", 14),
        ("weekly", r"\d{8}", 8),
        ("after", r"v\d+-\d{8}", 3),
        ("before", r"v\d+-\d{8}T\d{12}", 3),
    ):
        match = re.compile(kind + "-" + pattern + r"\.sqlite3")
        files = sorted(
            (
                p
                for p in directory.glob(kind + "-*.sqlite3")
                if match.fullmatch(p.name) and p.is_file() and not p.is_symlink()
            ),
            reverse=True,
        )
        if not files and kind in {"daily", "weekly"}:
            raise ValueError("Missing local snapshot")
        for source in files[:retain]:
            key = root + source.name + f".{source.stat().st_mtime_ns}.enc"
            receipt = directory / ("." + source.name + ".remote")
            stamp = f"{key} {source.stat().st_mtime_ns}"
            if key in existing and receipt.exists() and receipt.read_text() == stamp:
                continue
            _upload(client, bucket, key, source, public)
            receipt.write_text(stamp)
            if key not in existing:
                existing.append(key)
        owned = sorted(
            (
                k
                for k in existing
                if k.startswith(root)
                and k.endswith(".enc")
                and re.fullmatch(match.pattern + r"\.\d{15,21}\.enc", k[len(root) :])
            ),
            reverse=True,
        )
        for old in owned[retain:]:
            client.delete_object(Bucket=bucket, Key=old)
    for receipt in directory.glob(".*.sqlite3.remote"):
        if not (directory / receipt.name[1:-7]).exists():
            receipt.unlink()
    (directory / MARKER).touch()


def status(directory: Path) -> str:
    if not os.getenv("ELB_BACKUP_PUBLIC_KEY"):
        return "Off-volume copies not configured"
    marker = directory / MARKER
    if not marker.is_file():
        return "Encrypted copy pending"
    latest = datetime.fromtimestamp(marker.stat().st_mtime, UTC)
    if (datetime.now(UTC) - latest).total_seconds() > 7200:
        return "Off-volume check overdue"
    return f"Encrypted off-volume copies checked {latest:%Y-%m-%d %H:%M} UTC"
