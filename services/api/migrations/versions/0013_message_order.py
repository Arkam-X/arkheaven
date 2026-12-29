"""Number messages, because the clock can go back"""

from alembic import op

revision = "0013"
down_revision = "0012"


def upgrade() -> None:
    op.execute("""
        alter table app.messages add column position bigint;
        update app.messages m set position = o.position
            from (select id, row_number() over (order by created_at) as position
                  from app.messages) o
            where o.id = m.id;
        alter table app.messages alter column position set not null;
        alter table app.messages alter column position add generated always as identity;
        select setval(pg_get_serial_sequence('app.messages', 'position'),
                      (select coalesce(max(position), 0) + 1 from app.messages), false);

        drop index app.messages_conversation;
        create index messages_conversation
            on app.messages (tenant_id, conversation_id, position);
    """)


def downgrade() -> None:
    op.execute("""
        drop index app.messages_conversation;
        alter table app.messages drop column position;
        create index messages_conversation
            on app.messages (tenant_id, conversation_id, created_at);
    """)
