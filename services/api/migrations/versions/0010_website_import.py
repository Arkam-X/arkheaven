"""Website import"""

from alembic import op

revision = "0010"
down_revision = "0009"


def upgrade() -> None:
    op.execute("""
        alter table app.documents add column url text;
        alter table app.documents drop constraint documents_source_type_check;
        alter table app.documents add constraint documents_source_type_check
            check (source_type in ('text', 'qa', 'file', 'page'));
        create unique index documents_url on app.documents (tenant_id, bot_id, url);

        -- The pages found on a website, until the owner has chosen which ones to use.
        create table app.imports (
            id uuid primary key default gen_random_uuid(),
            tenant_id uuid not null,
            bot_id uuid not null,
            url text not null,
            status text not null default 'finding'
                check (status in ('finding', 'ready', 'failed')),
            error text,
            pages jsonb not null default '[]',
            created_at timestamptz not null default now(),
            unique (tenant_id, bot_id),
            foreign key (tenant_id, bot_id) references app.bots (tenant_id, id) on delete cascade
        );

        alter table app.imports enable row level security;
        alter table app.imports force row level security;
        create policy tenant_isolation on app.imports
            using (tenant_id = app.current_tenant()) with check (tenant_id = app.current_tenant());

        grant select, insert, update, delete on app.imports to arkheaven_app;
    """)


def downgrade() -> None:
    op.execute("""
        drop table app.imports;
        delete from app.documents where source_type = 'page';
        alter table app.documents drop column url;
        alter table app.documents drop constraint documents_source_type_check;
        alter table app.documents add constraint documents_source_type_check
            check (source_type in ('text', 'qa', 'file'));
    """)
