from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class NamedRecord:
    id: Mapped[UUID] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class UrlShorteningThat(NamedRecord, Base):
    __tablename__ = "url_shortening_thats"
    __table_args__ = (UniqueConstraint("owner_id", "id", name="uq_group_owner_id"),)

    owner_id: Mapped[UUID]


class ShortUrl(NamedRecord, Base):
    __tablename__ = "short_urls"
    __table_args__ = (
        ForeignKeyConstraint(
            ["owner_id", "group_id"],
            ["url_shortening_thats.owner_id", "url_shortening_thats.id"],
            name="fk_short_url_owner_group",
        ),
        Index("ix_short_urls_owner_id", "owner_id", "id"),
        Index("ix_short_urls_owner_group", "owner_id", "group_id"),
    )

    owner_id: Mapped[UUID]
    group_id: Mapped[UUID | None]
    code: Mapped[str] = mapped_column(String(64), unique=True)
    original_url: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ClickCount(NamedRecord, Base):
    __tablename__ = "click_counts"
    __table_args__ = (CheckConstraint("count >= 0", name="ck_click_count_nonnegative"),)

    short_url_id: Mapped[UUID] = mapped_column(
        ForeignKey("short_urls.id", ondelete="CASCADE"), unique=True
    )
    count: Mapped[int] = mapped_column(BigInteger, server_default="0")
