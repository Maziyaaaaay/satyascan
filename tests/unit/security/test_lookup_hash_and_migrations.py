import hashlib
import sqlite3
import subprocess
import sys
from pathlib import Path

from cryptography.fernet import Fernet

from app.config import get_settings
from app.security import encryption

ROOT = Path(__file__).resolve().parents[3]


def test_lookup_hash_is_keyed_when_encryption_key_set(monkeypatch):
    key = Fernet.generate_key().decode()
    monkeypatch.setenv("FIELD_ENCRYPTION_KEY", key)
    get_settings.cache_clear()
    try:
        keyed = encryption.hash_for_lookup("+911234567890")
        assert keyed != hashlib.sha256(b"+911234567890").hexdigest()
        assert keyed == encryption.hash_for_lookup("+911234567890")  # deterministic
    finally:
        get_settings.cache_clear()


def _alembic(db_path: Path, env_extra: dict, *args: str) -> None:
    import os

    env = {**os.environ, "DATABASE_URL": f"sqlite+aiosqlite:///{db_path}", **env_extra}
    subprocess.run(
        [sys.executable, "-m", "alembic", *args], cwd=ROOT, env=env, check=True, capture_output=True
    )


def test_migrations_upgrade_cleanly_and_rehash_existing_users(tmp_path):
    # The container runs `alembic upgrade head` on every boot, but test
    # fixtures use create_all - this catches migrations that break on a real
    # upgrade (cf. the earlier source_media_type crash-loop).
    db = tmp_path / "m.db"
    key = Fernet.generate_key().decode()
    _alembic(db, {"FIELD_ENCRYPTION_KEY": key}, "upgrade", "c7f2a94e1b83")

    phone = "+919876543210"
    token = Fernet(key.encode()).encrypt(phone.encode()).decode()
    con = sqlite3.connect(db)
    cols = [r[1] for r in con.execute("PRAGMA table_info(users)")]
    row = {c: None for c in cols}
    row.update(
        id="0" * 32, phone_number_encrypted=token,
        phone_number_hash=hashlib.sha256(phone.encode()).hexdigest(), channel="whatsapp",
        consent_given=0, preferred_language="en",
    )
    for c in ("created_at", "updated_at", "last_active_at"):
        if c in row:
            row[c] = "2026-01-01 00:00:00"
    row = {k: v for k, v in row.items() if v is not None}
    con.execute(
        f"INSERT INTO users ({','.join(row)}) VALUES ({','.join('?' * len(row))})", list(row.values())
    )
    con.commit()
    con.close()

    _alembic(db, {"FIELD_ENCRYPTION_KEY": key}, "upgrade", "head")
    _alembic(db, {"FIELD_ENCRYPTION_KEY": key}, "check")

    import hmac

    expected = hmac.new(key.encode(), phone.encode(), hashlib.sha256).hexdigest()
    con = sqlite3.connect(db)
    (stored,) = con.execute("SELECT phone_number_hash FROM users").fetchone()
    con.close()
    assert stored == expected
