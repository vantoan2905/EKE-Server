"""Associate demo accounts with server-assigned document identities."""

from alembic import op

revision = "0004_account_identity"
down_revision = "0003_demo_accounts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE eke_demo.demo_accounts ADD COLUMN demo_user_id text UNIQUE REFERENCES eke_demo.users(id)")


def downgrade() -> None:
    op.execute("ALTER TABLE eke_demo.demo_accounts DROP COLUMN demo_user_id")
