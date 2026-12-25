"""0007 - call lists, bank files and other tables.

Rows are grouped into one item with ``details`` (how many, when, which
rows), and a file remembers the column meanings an investigator picked.
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

NEW = (("document", "column_choice", sa.JSON()),
       ("document", "read_as", sa.String(16)),
       ("entity_candidate", "details", sa.JSON()),
       ("relationship_candidate", "details", sa.JSON()))


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    for table, column, kind in NEW:
        if column not in {c["name"] for c in inspector.get_columns(table)}:
            op.add_column(table, sa.Column(column, kind, nullable=True))


def downgrade() -> None:
    for table, column, _ in NEW:
        with op.batch_alter_table(table) as batch:
            batch.drop_column(column)
