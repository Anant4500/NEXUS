"""0009 - alerts: how far a person has read them, and which kinds are switched off."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

NEW = (("alerts_seen_id", sa.Integer()), ("alerts_off", sa.JSON()))


def upgrade() -> None:
    have = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("user")}
    for name, kind in NEW:
        if name not in have:
            op.add_column("user", sa.Column(name, kind, nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("user") as batch:
        for name, _ in NEW:
            batch.drop_column(name)
