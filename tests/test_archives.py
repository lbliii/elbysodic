"""Exercise the encrypted archive boundary with a disposable S3 transport."""

import base64
import io
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from elbysodic.cli import backup_database
from elbysodic.services import archives, snapshots
from elbysodic.services.forum import initialize_database


class Bucket:
    def __init__(self):
        self.objects: dict[str, bytes] = {"keep": b"unrelated"}
        self.damaged = False
        self.puts = 0

    def get_paginator(self, operation):
        assert operation == "list_objects_v2"
        return self

    def paginate(self, **params):
        return [{"Contents": [{"Key": k} for k in self.objects if k.startswith(params["Prefix"])]}]

    def put_object(self, **params):
        self.puts += 1
        data = params["Body"].read()
        assert len(data) == params["ContentLength"]
        self.objects[params["Key"]] = data

    def get_object(self, **params):
        data = self.objects[params["Key"]]
        if self.damaged:
            data = data[:-1] + bytes([data[-1] ^ 1])
        return {"Body": io.BytesIO(data), "ContentLength": len(data)}

    def delete_object(self, **params):
        del self.objects[params["Key"]]


def test_archive_rehearsal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    private = tmp_path / "operator.pem"
    private.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    public = base64.b64encode(
        key.public_key().public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        )
    ).decode()
    store = Bucket()
    monkeypatch.setattr(archives, "_client", lambda _: store)
    monkeypatch.setenv("RAILWAY_VOLUME_MOUNT_PATH", str(tmp_path))
    for name in archives.SETTINGS:
        monkeypatch.setenv("ELB_BACKUP_" + name, public if name == "PUBLIC_KEY" else "test")
    db = initialize_database(tmp_path / "realm.db")
    directory = snapshots.snapshot_directory(db)
    assert directory
    with closing(sqlite3.connect(db)) as conn:
        conn.execute("CREATE TABLE drill (prose TEXT)")
        conn.execute("INSERT INTO drill VALUES ('Lanterns at sea')")
        conn.commit()
    now = datetime(2026, 1, 1, tzinfo=UTC)
    snapshots.run_due(db, backup_database, now)
    store.damaged = True
    with pytest.raises(InvalidTag):
        archives.sync(directory)
    assert "pending" in archives.status(directory)
    store.damaged = False
    archives.sync(directory)
    assert "off-volume copies checked" in archives.status(directory)
    uploads = store.puts
    archives.sync(directory)
    assert uploads == store.puts
    name = next(k for k in store.objects if "/daily-" in k)
    assert b"Lanterns at sea" not in store.objects[name]
    archive = tmp_path / "download.enc"
    archive.write_bytes(store.objects.pop(name))
    archives.sync(directory)
    assert name in store.objects
    restored = tmp_path / "isolated.db"
    archives.recover(archive, restored, private)
    assert restored.stat().st_mode & 0o077 == 0
    with closing(sqlite3.connect(restored)) as conn:
        assert conn.execute("SELECT * FROM drill").fetchone() == ("Lanterns at sea",)
    with pytest.raises(FileExistsError):
        archives.recover(archive, db, private)
    archive.write_bytes(archive.read_bytes()[:-1])
    with pytest.raises(InvalidTag):
        archives.recover(archive, tmp_path / "bad.db", private)
    assert not (tmp_path / "bad.db").exists()
    for day in range(1, 65):
        snapshots.run_due(db, backup_database, now + timedelta(days=day))
        archives.sync(directory)
    assert len([k for k in store.objects if "/daily-" in k]) == 14
    assert len([k for k in store.objects if "/weekly-" in k]) == 8
    assert store.objects["keep"] == b"unrelated"
