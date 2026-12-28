"""Keyword search on chunks"""

from alembic import op

revision = "0006"
down_revision = "0005"


def upgrade() -> None:
    # Punctuation becomes spaces, so AB-1234, AB 1234 and ab.1234 all match each other.
    op.execute(r"""
        alter table app.chunks add column search tsvector not null generated always as (
            to_tsvector('simple', regexp_replace(heading || ' ' || text, '\W+', ' ', 'g'))
        ) stored
    """)


def downgrade() -> None:
    op.execute("alter table app.chunks drop column search")
