"""Re-key users.phone_number_hash from plain SHA-256 to HMAC-SHA256.

Data-only migration: decrypts each phone number with FIELD_ENCRYPTION_KEY and
recomputes its lookup hash with app.security.encryption.hash_for_lookup.
Without this, every existing user would look "new" after the switch and get
the first-message welcome again.

Rows that can't be decrypted (e.g. written under an ephemeral dev key) are
left untouched. If FIELD_ENCRYPTION_KEY is unset, hash_for_lookup still uses
plain SHA-256, so there is nothing to do.

Revision ID: b9d1e4f7a2c3
Revises: c7f2a94e1b83
Create Date: 2026-12-04
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b9d1e4f7a2c3"
down_revision: Union[str, Sequence[str], None] = "c7f2a94e1b83"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    from cryptography.fernet import Fernet, InvalidToken

    from app.config import get_settings
    from app.security.encryption import hash_for_lookup

    key = get_settings().field_encryption_key
    if not key:
        return
    fernet = Fernet(key.encode("utf-8"))

    conn = op.get_bind()
    rows = conn.execute(sa.text("SELECT id, phone_number_encrypted FROM users")).fetchall()
    for row_id, encrypted in rows:
        try:
            phone = fernet.decrypt(encrypted.encode("utf-8")).decode("utf-8")
        except (InvalidToken, ValueError):
            continue
        conn.execute(
            sa.text("UPDATE users SET phone_number_hash = :h WHERE id = :id"),
            {"h": hash_for_lookup(phone), "id": row_id},
        )


def downgrade() -> None:
    # One-way on purpose: re-deriving the weaker unkeyed hash isn't useful.
    pass
