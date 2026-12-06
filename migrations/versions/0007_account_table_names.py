"""Rename account tables and their linked user column."""

from alembic import op

revision = "0007_account_table_names"
down_revision = "0006_development_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE eke_dev.demo_accounts RENAME TO accounts")
    op.execute("ALTER TABLE eke_dev.demo_sessions RENAME TO account_sessions")
    op.execute("ALTER TABLE eke_dev.accounts RENAME COLUMN demo_user_id TO user_id")
    op.execute("ALTER TABLE eke_dev.accounts RENAME CONSTRAINT demo_accounts_pkey TO accounts_pkey")
    op.execute("ALTER TABLE eke_dev.accounts RENAME CONSTRAINT demo_accounts_email_key TO accounts_email_key")
    op.execute("ALTER TABLE eke_dev.accounts RENAME CONSTRAINT demo_accounts_demo_user_id_key TO accounts_user_id_key")
    op.execute("ALTER TABLE eke_dev.accounts RENAME CONSTRAINT demo_accounts_demo_user_id_fkey TO accounts_user_id_fkey")
    op.execute("ALTER TABLE eke_dev.account_sessions RENAME CONSTRAINT demo_sessions_pkey TO account_sessions_pkey")
    op.execute("ALTER TABLE eke_dev.account_sessions RENAME CONSTRAINT demo_sessions_account_id_fkey TO account_sessions_account_id_fkey")


def downgrade() -> None:
    op.execute("ALTER TABLE eke_dev.account_sessions RENAME CONSTRAINT account_sessions_account_id_fkey TO demo_sessions_account_id_fkey")
    op.execute("ALTER TABLE eke_dev.account_sessions RENAME CONSTRAINT account_sessions_pkey TO demo_sessions_pkey")
    op.execute("ALTER TABLE eke_dev.accounts RENAME CONSTRAINT accounts_user_id_fkey TO demo_accounts_demo_user_id_fkey")
    op.execute("ALTER TABLE eke_dev.accounts RENAME CONSTRAINT accounts_user_id_key TO demo_accounts_demo_user_id_key")
    op.execute("ALTER TABLE eke_dev.accounts RENAME CONSTRAINT accounts_email_key TO demo_accounts_email_key")
    op.execute("ALTER TABLE eke_dev.accounts RENAME CONSTRAINT accounts_pkey TO demo_accounts_pkey")
    op.execute("ALTER TABLE eke_dev.accounts RENAME COLUMN user_id TO demo_user_id")
    op.execute("ALTER TABLE eke_dev.account_sessions RENAME TO demo_sessions")
    op.execute("ALTER TABLE eke_dev.accounts RENAME TO demo_accounts")
