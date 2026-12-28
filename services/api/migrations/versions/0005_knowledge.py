"""Knowledge documents, their searchable chunks and the job queue"""

from pathlib import Path

from alembic import op

revision = "0005"
down_revision = "0004"

# Procrastinate's own schema, copied so that upgrading the package never changes this migration.
# To upgrade, add a migration with the SQL files the new version ships.
QUEUE_SQL = Path(__file__).parent.parent / "sql" / "procrastinate_3.12.0.sql"


def create_queue() -> None:
    op.execute("create schema jobs")
    op.execute("set local search_path = jobs")
    # Straight to the driver: SQLAlchemy would treat the % signs in it as parameters.
    connection = op.get_bind().connection.dbapi_connection
    assert connection is not None
    connection.cursor().execute(QUEUE_SQL.read_text(encoding="utf-8"))
    op.execute("""
        set local search_path to default;
        grant usage on schema jobs to arkheaven_app;
        grant select, insert, update, delete on all tables in schema jobs to arkheaven_app;
        grant usage on all sequences in schema jobs to arkheaven_app;
    """)


def upgrade() -> None:
    create_queue()
    op.execute("""
        create schema if not exists extensions;
        create extension if not exists vector with schema extensions;
        grant usage on schema extensions to arkheaven_app;

        -- The queue and the vector operators are found by name, without a schema.
        alter role arkheaven_app set search_path = jobs, extensions;

        create table app.documents (
            id uuid primary key default gen_random_uuid(),
            tenant_id uuid not null,
            bot_id uuid not null,
            source_type text not null check (source_type in ('text', 'qa')),
            title text not null,
            content text not null,
            status text not null default 'pending' check (status in ('pending', 'ready', 'failed')),
            error text,
            embedding_model text,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now(),
            unique (tenant_id, bot_id, id),
            foreign key (tenant_id, bot_id) references app.bots (tenant_id, id) on delete cascade
        );

        create table app.chunks (
            id uuid primary key default gen_random_uuid(),
            tenant_id uuid not null,
            bot_id uuid not null,
            document_id uuid not null,
            heading text not null,
            text text not null,
            embedding extensions.vector(768) not null,
            foreign key (tenant_id, bot_id, document_id)
                references app.documents (tenant_id, bot_id, id) on delete cascade
        );
        create index chunks_document on app.chunks (tenant_id, bot_id, document_id);

        alter table app.documents enable row level security;
        alter table app.documents force row level security;
        create policy tenant_isolation on app.documents
            using (tenant_id = app.current_tenant()) with check (tenant_id = app.current_tenant());

        alter table app.chunks enable row level security;
        alter table app.chunks force row level security;
        create policy tenant_isolation on app.chunks
            using (tenant_id = app.current_tenant()) with check (tenant_id = app.current_tenant());

        grant select, insert, update, delete on app.documents, app.chunks to arkheaven_app;
    """)


def downgrade() -> None:
    op.execute("""
        drop table app.chunks;
        drop table app.documents;
        alter role arkheaven_app reset search_path;
        drop schema jobs cascade;
    """)
