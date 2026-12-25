"""0008 - PDF reports of a case: who made which report, when, and its fingerprint."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "case_report" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "case_report",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("case_id", sa.Integer(), sa.ForeignKey("case.id", ondelete="CASCADE"), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("user.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("pages", sa.Integer(), nullable=True),
        sa.Column("file_size", sa.Integer(), nullable=True),
        sa.Column("sha256", sa.String(64), nullable=True),
        sa.Column("graph_version", sa.String(32), nullable=True),
        sa.Column("storage_path", sa.String(512), nullable=True),
        sa.UniqueConstraint("case_id", "number", name="uq_case_report_number"),
        sqlite_autoincrement=True,
    )


def downgrade() -> None:
    op.drop_table("case_report")
