"""Uploaded files"""

from alembic import op

revision = "0009"
down_revision = "0008"


def upgrade() -> None:
    op.execute("""
        alter table app.documents drop constraint documents_source_type_check;
        alter table app.documents add constraint documents_source_type_check
            check (source_type in ('text', 'qa', 'file'));

        -- Files wait here until their text has been read.
        create table app.document_files (
            document_id uuid primary key,
            tenant_id uuid not null,
            bot_id uuid not null,
            data bytea not null,
            foreign key (tenant_id, bot_id, document_id)
                references app.documents (tenant_id, bot_id, id) on delete cascade
        );

        alter table app.document_files enable row level security;
        alter table app.document_files force row level security;
        create policy tenant_isolation on app.document_files
            using (tenant_id = app.current_tenant()) with check (tenant_id = app.current_tenant());

        grant select, insert, delete on app.document_files to arkheaven_app;
    """)


def downgrade() -> None:
    op.execute("""
        drop table app.document_files;
        delete from app.documents where source_type = 'file';
        alter table app.documents drop constraint documents_source_type_check;
        alter table app.documents add constraint documents_source_type_check
            check (source_type in ('text', 'qa'));
    """)
