from typing import Annotated

from fastapi import APIRouter, Query, status
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession, IdempotencyKey
from app.models import AuditLog, SavingsGoal, Wallet
from app.schemas.money import (
    AuditLogRead,
    DepositCreate,
    SavingsGoalCreate,
    SavingsGoalRead,
    SavingsMove,
    StatementLine,
    StatementPage,
    TransactionRead,
    TransferCreate,
    WalletRead,
)
from app.services import ledger, savings

router = APIRouter()


# ---------- Wallet ----------


@router.get("/wallets/me", response_model=WalletRead, tags=["wallet"])
def my_wallet(user: CurrentUser, db: DbSession):
    return ledger.get_main_wallet(db, user.id)


@router.post(
    "/wallets/me/deposits",
    response_model=TransactionRead,
    status_code=status.HTTP_201_CREATED,
    tags=["wallet"],
)
def deposit(
    data: DepositCreate, user: CurrentUser, db: DbSession, idempotency_key: IdempotencyKey
):
    """Simulated funding (no real money). Amounts are integer kobo: ₦1 = 100 kobo."""
    return ledger.deposit(
        db,
        user=user,
        amount_kobo=data.amount_kobo,
        description=data.description,
        idempotency_key=idempotency_key,
    )


@router.get("/wallets/me/transactions", response_model=StatementPage, tags=["wallet"])
def transaction_history(
    user: CurrentUser,
    db: DbSession,
    cursor: Annotated[int | None, Query(gt=0)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
):
    """Newest first. Pass `next_cursor` from one page as `cursor` to get the next."""
    wallet = ledger.get_main_wallet(db, user.id)
    rows, next_cursor = ledger.statement(
        db, wallet_id=wallet.id, cursor=cursor, limit=limit
    )
    return StatementPage(
        items=[
            StatementLine(
                reference=txn.reference,
                kind=txn.kind,
                amount_kobo=entry.amount_kobo,
                balance_after_kobo=entry.balance_after_kobo,
                description=txn.description,
                created_at=entry.created_at,
            )
            for entry, txn in rows
        ],
        next_cursor=next_cursor,
    )


# ---------- Transfers ----------


@router.post(
    "/transfers",
    response_model=TransactionRead,
    status_code=status.HTTP_201_CREATED,
    tags=["transfers"],
)
def create_transfer(
    data: TransferCreate, user: CurrentUser, db: DbSession, idempotency_key: IdempotencyKey
):
    return ledger.transfer(
        db,
        sender=user,
        recipient_email=data.recipient_email,
        amount_kobo=data.amount_kobo,
        description=data.description,
        idempotency_key=idempotency_key,
    )


# ---------- Savings goals ----------


def _goal_read(goal: SavingsGoal, wallet: Wallet) -> SavingsGoalRead:
    return SavingsGoalRead(
        id=goal.id,
        name=goal.name,
        target_kobo=goal.target_kobo,
        saved_kobo=wallet.balance_kobo,
        progress_percent=round(min(wallet.balance_kobo / goal.target_kobo, 1) * 100, 2),
        created_at=goal.created_at,
    )


@router.post(
    "/savings-goals",
    response_model=SavingsGoalRead,
    status_code=status.HTTP_201_CREATED,
    tags=["savings"],
)
def create_goal(data: SavingsGoalCreate, user: CurrentUser, db: DbSession):
    goal = savings.create_goal(db, user=user, name=data.name, target_kobo=data.target_kobo)
    return _goal_read(*savings.get_goal(db, user=user, goal_id=goal.id))


@router.get("/savings-goals", response_model=list[SavingsGoalRead], tags=["savings"])
def list_goals(user: CurrentUser, db: DbSession):
    return [_goal_read(g, w) for g, w in savings.list_goals(db, user=user)]


@router.post(
    "/savings-goals/{goal_id}/deposits",
    response_model=TransactionRead,
    status_code=status.HTTP_201_CREATED,
    tags=["savings"],
)
def save_to_goal(
    goal_id: int,
    data: SavingsMove,
    user: CurrentUser,
    db: DbSession,
    idempotency_key: IdempotencyKey,
):
    return savings.contribute(
        db,
        user=user,
        goal_id=goal_id,
        amount_kobo=data.amount_kobo,
        idempotency_key=idempotency_key,
    )


@router.post(
    "/savings-goals/{goal_id}/withdrawals",
    response_model=TransactionRead,
    status_code=status.HTTP_201_CREATED,
    tags=["savings"],
)
def withdraw_from_goal(
    goal_id: int,
    data: SavingsMove,
    user: CurrentUser,
    db: DbSession,
    idempotency_key: IdempotencyKey,
):
    return savings.withdraw(
        db,
        user=user,
        goal_id=goal_id,
        amount_kobo=data.amount_kobo,
        idempotency_key=idempotency_key,
    )


# ---------- Audit ----------


@router.get("/audit-logs/me", response_model=list[AuditLogRead], tags=["audit"])
def my_audit_log(
    user: CurrentUser,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
):
    return db.scalars(
        select(AuditLog)
        .where(AuditLog.actor_user_id == user.id)
        .order_by(AuditLog.id.desc())
        .limit(limit)
    ).all()
