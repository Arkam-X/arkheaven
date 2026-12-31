"""Contact details that visitors leave for the owner"""

from alembic import op

revision = "0015"
down_revision = "0014"


def upgrade() -> None:
    op.execute("""
        create table app.leads (
            id uuid primary key default gen_random_uuid(),
            tenant_id uuid not null,
            bot_id uuid not null,
            conversation_id uuid,
            -- The id the visitor's browser gave the form, so that sending it twice saves it once.
            client_id uuid not null,
            name text not null,
            contact text not null,
            message text not null,
            consent_text text not null,
            consent_at timestamptz not null default now(),
            unique (tenant_id, bot_id, client_id),
            foreign key (tenant_id, bot_id) references app.bots (tenant_id, id) on delete cascade,
            -- Leads are kept for longer than conversations.
            foreign key (tenant_id, conversation_id)
                references app.conversations (tenant_id, id) on delete set null (conversation_id)
        );
        create index leads_bot on app.leads (tenant_id, bot_id, consent_at);
        create index leads_conversation on app.leads (tenant_id, conversation_id);

        alter table app.leads enable row level security;
        alter table app.leads force row level security;
        create policy tenant_isolation on app.leads
            using (tenant_id = app.current_tenant()) with check (tenant_id = app.current_tenant());

        -- No update: a record of consent must stay as it was given.
        grant select, insert, delete on app.leads to arkheaven_app;
    """)


def downgrade() -> None:
    op.execute("drop table app.leads")
