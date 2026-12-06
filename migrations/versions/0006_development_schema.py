"""Rename the application schema while preserving existing data."""

from alembic import op

revision = "0006_development_schema"
down_revision = "0005_password_reset"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER SCHEMA eke_demo RENAME TO eke_dev")


def downgrade() -> None:
    op.execute("ALTER SCHEMA eke_dev RENAME TO eke_demo")
