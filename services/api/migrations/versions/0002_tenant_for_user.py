"""Look up a user's workspace at login"""

from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    # Runs as its owner because the tenant is not known yet. It only ever returns an id.
    op.execute("""
        create function app.tenant_for_user(p_user_id uuid) returns uuid
        language sql stable security definer set search_path = ''
        as $$
            select tenant_id from app.memberships
            where user_id = p_user_id order by created_at limit 1
        $$;

        revoke execute on function app.tenant_for_user(uuid) from public;
        grant execute on function app.tenant_for_user(uuid) to arkheaven_app;

        create index memberships_user_id on app.memberships (user_id);
    """)


def downgrade() -> None:
    op.execute("""
        drop index app.memberships_user_id;
        drop function app.tenant_for_user(uuid);
    """)
