"""Import every model here so Base.metadata knows about all tables."""

from app.models.audit import AuditLog
from app.models.base import Base
from app.models.ledger import LedgerEntry, Transaction
from app.models.savings import SavingsGoal
from app.models.user import User
from app.models.wallet import Wallet

__all__ = [
    "AuditLog",
    "Base",
    "LedgerEntry",
    "SavingsGoal",
    "Transaction",
    "User",
    "Wallet",
]
