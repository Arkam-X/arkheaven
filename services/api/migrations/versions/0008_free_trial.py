"""Free trial counters"""

from alembic import op

revision = "0008"
down_revision = "0007"


def upgrade() -> None:
    op.execute("""
        alter table app.tenants add column trial_replies_left integer not null default 10
            check (trial_replies_left >= 0);
        -- Owners who already use their own key do not get a trial.
        update app.tenants set trial_replies_left = 0
            where id in (select tenant_id from app.provider_credentials);

        -- One total for the whole platform, so it belongs to no tenant.
        create table app.trial_days (
            day date primary key,
            replies integer not null
        );
        grant select, insert, update on app.trial_days to arkheaven_app;
    """)


def downgrade() -> None:
    op.execute("""
        drop table app.trial_days;
        alter table app.tenants drop column trial_replies_left;
    """)
