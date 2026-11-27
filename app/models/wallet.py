from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Wallet(Base):
    """A balance holder. Every kobo that moves is recorded in ledger_entries.

    balance_kobo is a cached running total, updated in the same database
    transaction as the ledger entries that change it, while the wallet row is
    locked. The ledger is the source of truth; the cache makes reads fast and
    lets PostgreSQL enforce "never negative" with a CHECK constraint.
    """

    __tablename__ = "wallets"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('main', 'savings', 'system')", name="ck_wallets_kind"
        ),
        # Only the system (funding) wallet may go negative.
        CheckConstraint(
            "balance_kobo >= 0 OR kind = 'system'",
            name="ck_wallets_non_negative_balance",
        ),
        CheckConstraint(
            "(kind = 'system') = (user_id IS NULL)", name="ck_wallets_owner"
        ),
        # One main wallet per user.
        Index(
            "uq_wallets_one_main_per_user",
            "user_id",
            unique=True,
            postgresql_where=text("kind = 'main'"),
        ),
        # Exactly one system wallet: the counterparty for simulated deposits.
        Index(
            "uq_wallets_single_system",
            "kind",
            unique=True,
            postgresql_where=text("kind = 'system'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    kind: Mapped[str] = mapped_column(String(10))
    currency: Mapped[str] = mapped_column(String(3), server_default="NGN")
    balance_kobo: Mapped[int] = mapped_column(BigInteger, server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
