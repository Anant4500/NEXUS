"""0006 - case teams.

``case_member`` records who works on which case. For cases that already
exist, the person who opened the case becomes its lead. Demonstration cases
have no team: everyone signed in can see them.
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "case_member" not in sa.inspect(op.get_bind()).get_table_names():
        op.create_table(
            "case_member",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("case_id", sa.Integer(),
                      sa.ForeignKey("case.id", ondelete="CASCADE"), nullable=False),
            sa.Column("user_id", sa.Integer(),
                      sa.ForeignKey("user.id", ondelete="CASCADE"), nullable=False),
            sa.Column("role", sa.String(16), nullable=False),
            sa.Column("added_by", sa.Integer(),
                      sa.ForeignKey("user.id", ondelete="SET NULL"), nullable=True),
            sa.Column("added_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("case_id", "user_id", name="uq_case_member"),
            sqlite_autoincrement=True,
        )
        op.create_index("ix_case_member_user_id", "case_member", ["user_id"])

    op.execute(sa.text(
        "INSERT INTO case_member (case_id, user_id, role, added_by, added_at) "
        "SELECT c.id, c.created_by, 'LEAD', c.created_by, c.created_at "
        'FROM "case" c WHERE c.created_by IS NOT NULL AND NOT c.is_synthetic '
        "AND NOT EXISTS (SELECT 1 FROM case_member m WHERE m.case_id = c.id)"))


def downgrade() -> None:
    op.drop_table("case_member")
