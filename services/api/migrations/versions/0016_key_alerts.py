"""When we last told an owner that their AI key does not work"""

from alembic import op

revision = "0016"
down_revision = "0015"


def upgrade() -> None:
    op.execute("alter table app.tenants add column key_alert_at timestamptz")


def downgrade() -> None:
    op.execute("alter table app.tenants drop column key_alert_at")
