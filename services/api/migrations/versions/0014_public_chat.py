"""Find a bot by its public ID, and recognise retried messages"""

from alembic import op

revision = "0014"
down_revision = "0013"


def upgrade() -> None:
    # Runs as its owner because the tenant is not known yet. It only ever returns ids.
    op.execute("""
        create function app.bot_for_public_id(p_public_id text)
        returns table (tenant_id uuid, bot_id uuid)
        language sql stable security definer set search_path = ''
        as $$
            select b.tenant_id, b.id from app.bots b where b.public_id = p_public_id
        $$;

        revoke execute on function app.bot_for_public_id(text) from public;
        grant execute on function app.bot_for_public_id(text) to arkheaven_app;

        -- The id a visitor's browser gave the message. Null for other messages.
        alter table app.messages add column client_id uuid;
        create unique index messages_client_id
            on app.messages (tenant_id, conversation_id, client_id);
    """)


def downgrade() -> None:
    op.execute("""
        alter table app.messages drop column client_id;
        drop function app.bot_for_public_id(text);
    """)
