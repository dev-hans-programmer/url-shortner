"""Create owner-scoped links, groups and click counters."""

import sqlalchemy as sa

from alembic import op

revision = "0001_links"
down_revision = None
branch_labels = None
depends_on = None


def common_columns() -> tuple[sa.Column, ...]:
    return (
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )


def upgrade() -> None:
    op.create_table(
        "url_shortening_thats",
        *common_columns(),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.UniqueConstraint("owner_id", "id", name="uq_group_owner_id"),
    )
    op.create_table(
        "short_urls",
        *common_columns(),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("group_id", sa.Uuid()),
        sa.Column("code", sa.String(64), nullable=False, unique=True),
        sa.Column("original_url", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(
            ["owner_id", "group_id"],
            ["url_shortening_thats.owner_id", "url_shortening_thats.id"],
            name="fk_short_url_owner_group",
        ),
    )
    op.create_index("ix_short_urls_owner_id", "short_urls", ["owner_id", "id"])
    op.create_index("ix_short_urls_owner_group", "short_urls", ["owner_id", "group_id"])
    op.create_table(
        "click_counts",
        *common_columns(),
        sa.Column(
            "short_url_id",
            sa.Uuid(),
            sa.ForeignKey("short_urls.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("count", sa.BigInteger(), server_default="0", nullable=False),
        sa.CheckConstraint("count >= 0", name="ck_click_count_nonnegative"),
    )


def downgrade() -> None:
    op.drop_table("click_counts")
    op.drop_table("short_urls")
    op.drop_table("url_shortening_thats")
