"""Message limits, and suspending a bot"""

from alembic import op

revision = "0012"
down_revision = "0011"


def upgrade() -> None:
    op.execute("""
        -- Only we change this. Workspaces have had the same column from the start.
        alter table app.bots add column status text not null default 'active'
            check (status in ('active', 'suspended'));

        -- How many messages came from one visitor, address, API key or bot in one period.
        create table app.rate_counters (
            tenant_id uuid not null,
            bot_id uuid not null,
            scope text not null,
            subject_hash bytea not null,
            window_start timestamptz not null,
            count integer not null,
            primary key (tenant_id, bot_id, scope, subject_hash, window_start),
            foreign key (tenant_id, bot_id) references app.bots (tenant_id, id) on delete cascade
        );

        alter table app.rate_counters enable row level security;
        alter table app.rate_counters force row level security;
        create policy tenant_isolation on app.rate_counters
            using (tenant_id = app.current_tenant()) with check (tenant_id = app.current_tenant());

        grant select, insert, update on app.rate_counters to arkheaven_app;
    """)


def downgrade() -> None:
    op.execute("""
        drop table app.rate_counters;
        alter table app.bots drop column status;
    """)
