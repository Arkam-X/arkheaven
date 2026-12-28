"""Owners' encrypted model provider keys"""

from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade() -> None:
    op.execute("""
        create table app.provider_credentials (
            id uuid primary key default gen_random_uuid(),
            tenant_id uuid not null references app.tenants (id) on delete cascade,
            provider text not null check (provider in ('openai', 'gemini', 'openrouter')),
            ciphertext bytea not null,
            wrapped_key bytea not null,
            last4 text not null check (length(last4) = 4),
            status text not null default 'active' check (status in ('active', 'invalid')),
            updated_at timestamptz not null default now(),
            unique (tenant_id, provider)
        );

        alter table app.provider_credentials enable row level security;
        alter table app.provider_credentials force row level security;
        create policy tenant_isolation on app.provider_credentials
            using (tenant_id = app.current_tenant()) with check (tenant_id = app.current_tenant());

        grant select, insert, update, delete on app.provider_credentials to arkheaven_app;
    """)


def downgrade() -> None:
    op.execute("drop table app.provider_credentials")
