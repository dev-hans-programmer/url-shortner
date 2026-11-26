"""Initialize counters for links written before counter initialization was wired."""

from alembic import op

revision = "0002_backfill_click_counts"
down_revision = "0001_links"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        INSERT INTO click_counts (id, short_url_id, name, count)
        SELECT links.id, links.id, links.name, 0
        FROM short_urls AS links
        WHERE NOT EXISTS (
            SELECT 1 FROM click_counts AS counters
            WHERE counters.short_url_id = links.id
        )
        ON CONFLICT (short_url_id) DO NOTHING
        """
    )


def downgrade() -> None:
    # Retain repaired rows: a backfilled counter may have recorded clicks since upgrade.
    # The table and all its constraints already exist at the previous revision.
    pass
