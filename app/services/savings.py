from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models import SavingsGoal, Transaction, User, Wallet
from app.services import audit, ledger


def create_goal(db: Session, *, user: User, name: str, target_kobo: int) -> SavingsGoal:
    wallet = Wallet(user_id=user.id, kind="savings")
    db.add(wallet)
    db.flush()
    goal = SavingsGoal(
        user_id=user.id, wallet_id=wallet.id, name=name.strip(), target_kobo=target_kobo
    )
    db.add(goal)
    db.flush()
    audit.record(
        db,
        actor_user_id=user.id,
        action="savings.goal_created",
        entity_type="savings_goal",
        entity_id=goal.id,
        details={"name": goal.name, "target_kobo": target_kobo},
    )
    db.commit()
    return goal


def list_goals(db: Session, *, user: User) -> list[tuple[SavingsGoal, Wallet]]:
    return list(
        db.execute(
            select(SavingsGoal, Wallet)
            .join(Wallet, SavingsGoal.wallet_id == Wallet.id)
            .where(SavingsGoal.user_id == user.id)
            .order_by(SavingsGoal.id)
        )
    )


def get_goal(db: Session, *, user: User, goal_id: int) -> tuple[SavingsGoal, Wallet]:
    row = (
        db.execute(
            select(SavingsGoal, Wallet)
            .join(Wallet, SavingsGoal.wallet_id == Wallet.id)
            # Filtering by user_id is the authorisation check.
            .where(SavingsGoal.id == goal_id, SavingsGoal.user_id == user.id)
        )
        .first()
    )
    if row is None:
        raise NotFoundError("Savings goal not found.")
    return row


def contribute(
    db: Session, *, user: User, goal_id: int, amount_kobo: int, idempotency_key: str
) -> Transaction:
    goal, goal_wallet = get_goal(db, user=user, goal_id=goal_id)
    main = ledger.get_main_wallet(db, user.id)
    return ledger.move_between_own_wallets(
        db,
        user=user,
        kind="savings_deposit",
        from_wallet_id=main.id,
        to_wallet_id=goal_wallet.id,
        amount_kobo=amount_kobo,
        idempotency_key=idempotency_key,
        fingerprint=ledger.request_fingerprint(
            "savings_deposit", {"goal_id": goal.id, "amount_kobo": amount_kobo}
        ),
    )


def withdraw(
    db: Session, *, user: User, goal_id: int, amount_kobo: int, idempotency_key: str
) -> Transaction:
    goal, goal_wallet = get_goal(db, user=user, goal_id=goal_id)
    main = ledger.get_main_wallet(db, user.id)
    return ledger.move_between_own_wallets(
        db,
        user=user,
        kind="savings_withdrawal",
        from_wallet_id=goal_wallet.id,
        to_wallet_id=main.id,
        amount_kobo=amount_kobo,
        idempotency_key=idempotency_key,
        fingerprint=ledger.request_fingerprint(
            "savings_withdrawal", {"goal_id": goal.id, "amount_kobo": amount_kobo}
        ),
    )
