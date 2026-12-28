"""Tenants, memberships and the restricted app role"""

from alembic import op
from psycopg import sql
from sqlalchemy import make_url

from arkheaven.core.settings import settings

revision = "0001"
down_revision = None


def create_app_role() -> None:
    password = sql.Literal(make_url(settings.database_url).password).as_string()
    # Roles are shared by every database on the server, so it may already exist.
    exists = op.get_bind().exec_driver_sql("select 1 from pg_roles where rolname = 'arkheaven_app'")
    if exists.scalar() is None:
        op.get_bind().exec_driver_sql(f"create role arkheaven_app login password {password}")


def upgrade() -> None:
    create_app_role()
    op.execute("""
        grant usage on schema app to arkheaven_app;

        -- Null when no tenant is set, so every policy below then matches nothing.
        create function app.current_tenant() returns uuid
        language sql stable
        as $$ select nullif(current_setting('app.tenant_id', true), '')::uuid $$;

        create table app.tenants (
            id uuid primary key,
            name text not null,
            status text not null default 'active' check (status in ('active', 'suspended')),
            entitlements jsonb not null default '{}',
            created_at timestamptz not null default now()
        );

        create table app.memberships (
            tenant_id uuid not null references app.tenants (id) on delete cascade,
            user_id uuid not null,
            role text not null check (role in ('owner')),
            created_at timestamptz not null default now(),
            primary key (tenant_id, user_id)
        );

        alter table app.tenants enable row level security;
        alter table app.tenants force row level security;
        create policy tenant_isolation on app.tenants
            using (id = app.current_tenant()) with check (id = app.current_tenant());

        alter table app.memberships enable row level security;
        alter table app.memberships force row level security;
        create policy tenant_isolation on app.memberships
            using (tenant_id = app.current_tenant()) with check (tenant_id = app.current_tenant());

        grant select, insert, update on app.tenants to arkheaven_app;
        grant select, insert, update, delete on app.memberships to arkheaven_app;
    """)


def downgrade() -> None:
    op.execute("""
        drop table app.memberships;
        drop table app.tenants;
        drop function app.current_tenant();
        revoke usage on schema app from arkheaven_app;
    """)
