"""Add local demo accounts and sessions."""

from alembic import op

revision = "0003_demo_accounts"
down_revision = "0002_audit"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE eke_demo.demo_accounts (
            id text PRIMARY KEY,
            email text NOT NULL UNIQUE,
            display_name text NOT NULL,
            password_hash text NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now()
        )
    """)
    op.execute("""
        CREATE TABLE eke_demo.demo_sessions (
            token_hash text PRIMARY KEY,
            account_id text NOT NULL REFERENCES eke_demo.demo_accounts(id) ON DELETE CASCADE,
            expires_at timestamptz NOT NULL
        )
    """)


def downgrade() -> None:
    op.execute("DROP TABLE eke_demo.demo_sessions")
    op.execute("DROP TABLE eke_demo.demo_accounts")
