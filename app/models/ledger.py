from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Transaction(Base):
    """One business event (deposit, transfer, savings move).

    A transaction owns two or more ledger entries whose amounts sum to zero:
    that is the double-entry rule. Money is never created or destroyed, only moved.
    """

    __tablename__ = "transactions"
    __table_args__ = (
        CheckConstraint("amount_kobo > 0", name="ck_transactions_positive_amount"),
        CheckConstraint(
            "kind IN ('deposit', 'transfer', 'savings_deposit', 'savings_withdrawal')",
            name="ck_transactions_kind",
        ),
        # Idempotency: the same user cannot reuse a key for a second operation.
        UniqueConstraint(
            "initiated_by_user_id",
            "idempotency_key",
            name="uq_transactions_user_idempotency_key",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    reference: Mapped[UUID] = mapped_column(default=uuid4, unique=True)
    kind: Mapped[str] = mapped_column(String(20))
    amount_kobo: Mapped[int] = mapped_column(BigInteger)
    description: Mapped[str | None] = mapped_column(String(140))
    initiated_by_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    idempotency_key: Mapped[str] = mapped_column(String(100))
    request_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class LedgerEntry(Base):
    """An immutable line in the ledger: +amount credits a wallet, -amount debits it."""

    __tablename__ = "ledger_entries"
    __table_args__ = (
        CheckConstraint("amount_kobo <> 0", name="ck_ledger_entries_non_zero"),
        Index("ix_ledger_entries_wallet_id_id", "wallet_id", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    transaction_id: Mapped[int] = mapped_column(
        ForeignKey("transactions.id", ondelete="RESTRICT"), index=True
    )
    wallet_id: Mapped[int] = mapped_column(
        ForeignKey("wallets.id", ondelete="RESTRICT")
    )
    amount_kobo: Mapped[int] = mapped_column(BigInteger)
    balance_after_kobo: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
