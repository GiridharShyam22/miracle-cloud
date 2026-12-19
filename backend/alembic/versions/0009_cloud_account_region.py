"""Persist selected AWS region on live cloud_accounts."""

from alembic import op

revision = "0009_cloud_account_region"
down_revision = "0008_live_aws"


def upgrade():
    op.execute(
        "ALTER TABLE cloud_accounts ADD COLUMN IF NOT EXISTS aws_region varchar(32)"
    )


def downgrade():
    op.execute("ALTER TABLE cloud_accounts DROP COLUMN IF EXISTS aws_region")
