"""Published versions of a bot"""

from alembic import op

revision = "0011"
down_revision = "0010"


def upgrade() -> None:
    op.execute("""
        create table app.bot_versions (
            id uuid primary key default gen_random_uuid(),
            tenant_id uuid not null,
            bot_id uuid not null,
            number integer not null,
            config jsonb not null,
            published_at timestamptz not null default now(),
            unique (tenant_id, bot_id, number),
            unique (tenant_id, bot_id, id),
            unique (tenant_id, id),
            foreign key (tenant_id, bot_id) references app.bots (tenant_id, id) on delete cascade
        );

        alter table app.bot_versions enable row level security;
        alter table app.bot_versions force row level security;
        create policy tenant_isolation on app.bot_versions
            using (tenant_id = app.current_tenant()) with check (tenant_id = app.current_tenant());

        -- No update or delete: a published version never changes.
        grant select, insert on app.bot_versions to arkheaven_app;

        -- The version visitors talk to. Null while the bot is not published.
        alter table app.bots add column live_version_id uuid;
        alter table app.bots add constraint bots_live_version
            foreign key (tenant_id, id, live_version_id)
            references app.bot_versions (tenant_id, bot_id, id);

        -- Null for test chats, which use the draft.
        alter table app.runs add column bot_version_id uuid;
        alter table app.runs add constraint runs_bot_version
            foreign key (tenant_id, bot_version_id) references app.bot_versions (tenant_id, id);

        alter table app.conversations drop constraint conversations_channel_check;
        alter table app.conversations add constraint conversations_channel_check
            check (channel in ('test', 'link', 'widget', 'api'));
    """)


def downgrade() -> None:
    op.execute("""
        delete from app.conversations where channel <> 'test';
        alter table app.conversations drop constraint conversations_channel_check;
        alter table app.conversations add constraint conversations_channel_check
            check (channel in ('test'));
        alter table app.runs drop column bot_version_id;
        alter table app.bots drop column live_version_id;
        drop table app.bot_versions;
    """)
