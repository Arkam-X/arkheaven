"""Conversations, messages, runs and usage"""

from alembic import op

revision = "0007"
down_revision = "0006"

TABLES = ("conversations", "messages", "runs", "usage_events")


def upgrade() -> None:
    op.execute("""
        create table app.conversations (
            id uuid primary key default gen_random_uuid(),
            tenant_id uuid not null,
            bot_id uuid not null,
            channel text not null check (channel in ('test')),
            -- The reply being written now. After lease_until it is taken to have crashed.
            active_run_id uuid,
            lease_until timestamptz,
            created_at timestamptz not null default now(),
            unique (tenant_id, id),
            foreign key (tenant_id, bot_id) references app.bots (tenant_id, id) on delete cascade
        );
        create index conversations_bot on app.conversations (tenant_id, bot_id, created_at);

        create table app.messages (
            id uuid primary key default gen_random_uuid(),
            tenant_id uuid not null,
            conversation_id uuid not null,
            role text not null check (role in ('user', 'assistant')),
            content text not null,
            sources jsonb not null default '[]',
            created_at timestamptz not null default now(),
            foreign key (tenant_id, conversation_id)
                references app.conversations (tenant_id, id) on delete cascade
        );
        create index messages_conversation
            on app.messages (tenant_id, conversation_id, created_at);

        create table app.runs (
            id uuid primary key,
            tenant_id uuid not null,
            conversation_id uuid not null,
            status text not null default 'running'
                check (status in ('running', 'done', 'failed', 'cancelled')),
            error text,
            started_at timestamptz not null default now(),
            finished_at timestamptz,
            foreign key (tenant_id, conversation_id)
                references app.conversations (tenant_id, id) on delete cascade
        );
        create index runs_conversation on app.runs (tenant_id, conversation_id);

        -- Append-only. Kept when a conversation is deleted, so run_id is not a foreign key.
        create table app.usage_events (
            id uuid primary key default gen_random_uuid(),
            tenant_id uuid not null references app.tenants (id) on delete cascade,
            run_id uuid not null,
            provider text not null,
            model text not null,
            input_tokens integer not null,
            output_tokens integer not null,
            est_cost numeric(12, 6) not null,
            created_at timestamptz not null default now()
        );
        create index usage_events_tenant on app.usage_events (tenant_id, created_at);
    """)
    for table in TABLES:
        op.execute(f"""
            alter table app.{table} enable row level security;
            alter table app.{table} force row level security;
            create policy tenant_isolation on app.{table}
                using (tenant_id = app.current_tenant())
                with check (tenant_id = app.current_tenant());
        """)
    op.execute("""
        grant select, insert, update, delete on app.conversations, app.messages, app.runs
            to arkheaven_app;
        grant select, insert on app.usage_events to arkheaven_app;
    """)


def downgrade() -> None:
    for table in reversed(TABLES):
        op.execute(f"drop table app.{table}")
