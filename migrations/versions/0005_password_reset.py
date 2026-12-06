b"""Store one-time demo password reset tokens."""

from alembic import op

revision = "0005_password_reset"
down_revision = "0004_account_identity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""CREATE TABLE eke_demo.password_reset_tokens (
        token_hash text PRIMARY KEY,
        account_id text NOT NULL UNIQUE REFERENCES eke_demo.demo_accounts(id) ON DELETE CASCADE,
        expires_at timestamptz NOT NULL
    )""")


def downgrade() -> None:
    op.execute("DROP TABLE eke_demo.password_reset_tokens")
