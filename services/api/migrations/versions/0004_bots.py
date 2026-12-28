"""Bots and their draft settings"""

from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade() -> None:
    op.execute("""
        create table app.bots (
            id uuid primary key default gen_random_uuid(),
            tenant_id uuid not null references app.tenants (id) on delete cascade,
            public_id text not null unique,
            draft_config jsonb not null,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now(),
            -- Lets other tables link to a bot and its tenant together.
            unique (tenant_id, id)
        );

        alter table app.bots enable row level security;
        alter table app.bots force row level security;
        create policy tenant_isolation on app.bots
            using (tenant_id = app.current_tenant()) with check (tenant_id = app.current_tenant());

        grant select, insert, update, delete on app.bots to arkheaven_app;
    """)


def downgrade() -> None:
    op.execute("drop table app.bots")
