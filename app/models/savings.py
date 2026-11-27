from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class SavingsGoal(Base):
    """A named target backed by its own savings wallet.

    Saving towards a goal is just a ledger transfer from the user's main wallet
    to the goal's wallet, so it gets the same guarantees as any other transfer.
    """

    __tablename__ = "savings_goals"
    __table_args__ = (
        CheckConstraint("target_kobo > 0", name="ck_savings_goals_positive_target"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    wallet_id: Mapped[int] = mapped_column(
        ForeignKey("wallets.id", ondelete="RESTRICT"), unique=True
    )
    name: Mapped[str] = mapped_column(String(100))
    target_kobo: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
