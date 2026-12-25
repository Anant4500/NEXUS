"""0005 - built-in login.

NEXUS signs users in itself instead of relying on an external provider:

* ``user`` gains ``password_hash``, ``must_change_password``, ``approved_at``
  and ``last_login_at``, and loses ``supabase_id``.
* ``user_session`` is a new table holding live login sessions.

Every step checks the current state first, so it works on a new database and
on an existing one. No user is deleted. Accounts that existed before have no
password; an administrator sets one with "Reset password".
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

_NEW_COLUMNS = [
    ("password_hash", lambda: sa.Column("password_hash", sa.String(255), nullable=True)),
    ("must_change_password", lambda: sa.Column(
        "must_change_password", sa.Boolean(), nullable=False, server_default=sa.false())),
    ("approved_at", lambda: sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True)),
    ("last_login_at", lambda: sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True)),
]


def _inspector() -> sa.Inspector:
    return sa.inspect(op.get_bind())


def _columns() -> set[str]:
    return {c["name"] for c in _inspector().get_columns("user")}


def upgrade() -> None:
    have = _columns()
    for name, column in _NEW_COLUMNS:
        if name not in have:
            op.add_column("user", column())
    # Accounts that were already in use stay approved.
    op.execute(sa.text(
        'UPDATE "user" SET approved_at = created_at '
        "WHERE approved_at IS NULL AND is_active"))

    if "supabase_id" in have:
        for index in _inspector().get_indexes("user"):
            if index["column_names"] == ["supabase_id"]:
                op.drop_index(index["name"], table_name="user")
        op.drop_column("user", "supabase_id")

    if "user_session" not in _inspector().get_table_names():
        op.create_table(
            "user_session",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("user_id", sa.Integer(),
                      sa.ForeignKey("user.id", ondelete="CASCADE"), nullable=False),
            sa.Column("token_hash", sa.String(64), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sqlite_autoincrement=True,
        )
        op.create_index("ix_user_session_user_id", "user_session", ["user_id"])
        op.create_index("ix_user_session_token_hash", "user_session", ["token_hash"], unique=True)


def downgrade() -> None:
    op.drop_table("user_session")
    for name, _ in _NEW_COLUMNS:
        op.drop_column("user", name)
    op.add_column("user", sa.Column("supabase_id", sa.Uuid(as_uuid=True), nullable=True))
    op.create_index("ix_user_supabase_id", "user", ["supabase_id"], unique=True)
