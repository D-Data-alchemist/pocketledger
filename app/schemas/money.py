from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.core.config import settings

# strict=True rejects floats ("10.5") and strings ("100"): money is integer kobo only.
AmountKobo = Annotated[
    int, Field(strict=True, gt=0, le=settings.max_transaction_kobo)
]


class WalletRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: str
    currency: str
    balance_kobo: int


class DepositCreate(BaseModel):
    amount_kobo: AmountKobo
    description: str | None = Field(default=None, max_length=140)


class TransferCreate(BaseModel):
    recipient_email: EmailStr
    amount_kobo: AmountKobo
    description: str | None = Field(default=None, max_length=140)


class TransactionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    reference: UUID
    kind: str
    amount_kobo: int
    description: str | None
    created_at: datetime


class StatementLine(BaseModel):
    """One ledger entry on a wallet, as the wallet owner sees it."""

    reference: UUID
    kind: str
    amount_kobo: int  # positive = money in, negative = money out
    balance_after_kobo: int
    description: str | None
    created_at: datetime


class StatementPage(BaseModel):
    items: list[StatementLine]
    next_cursor: int | None


class SavingsGoalCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    target_kobo: AmountKobo


class SavingsMove(BaseModel):
    amount_kobo: AmountKobo


class SavingsGoalRead(BaseModel):
    id: int
    name: str
    target_kobo: int
    saved_kobo: int
    progress_percent: float
    created_at: datetime


class AuditLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    action: str
    entity_type: str
    entity_id: str | None
    details: dict
    created_at: datetime
