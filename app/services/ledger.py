"""The double-entry ledger: the only code allowed to move money.

Every money movement goes through `_post`, which guarantees:

1. Double entry: each transaction's ledger entries sum to zero.
2. Atomicity: entries, balance updates and the audit log commit together or not at all.
3. Concurrency safety: the affected wallet rows are locked (SELECT ... FOR UPDATE)
   in a fixed order (by id), so concurrent transfers queue up instead of
   double-spending, and cannot deadlock each other.
4. Idempotency: a retried request with the same Idempotency-Key returns the
   original result instead of moving money twice.
5. No overdrafts: checked in Python for a clear error, and enforced again by a
   CHECK constraint in PostgreSQL as the last line of defence.
"""

import hashlib
import json
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import (
    ConflictError,
    DomainError,
    InsufficientFundsError,
    NotFoundError,
)
from app.models import LedgerEntry, Transaction, User, Wallet
from app.services import audit
from app.services.users import get_by_email


@dataclass(frozen=True)
class Leg:
    wallet_id: int
    amount_kobo: int  # negative = debit (money out), positive = credit (money in)


def request_fingerprint(kind: str, payload: dict) -> str:
    """Stable hash of a request body, to detect a key reused for a different request."""
    canonical = json.dumps({"kind": kind, **payload}, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def get_main_wallet(db: Session, user_id: int) -> Wallet:
    wallet = db.scalar(
        select(Wallet).where(Wallet.user_id == user_id, Wallet.kind == "main")
    )
    if wallet is None:
        raise NotFoundError("Wallet not found.")
    return wallet


def get_system_wallet(db: Session) -> Wallet:
    wallet = db.scalar(select(Wallet).where(Wallet.kind == "system"))
    if wallet is not None:
        return wallet
    try:
        # Savepoint: if another request creates it first, only this block is undone.
        with db.begin_nested():
            wallet = Wallet(user_id=None, kind="system")
            db.add(wallet)
    except IntegrityError:
        wallet = db.scalar(select(Wallet).where(Wallet.kind == "system"))
    return wallet


def _find_existing(db: Session, user_id: int, key: str) -> Transaction | None:
    return db.scalar(
        select(Transaction).where(
            Transaction.initiated_by_user_id == user_id,
            Transaction.idempotency_key == key,
        )
    )


def _replay_or_conflict(existing: Transaction, fingerprint: str) -> Transaction:
    if existing.request_hash != fingerprint:
        raise ConflictError(
            "This Idempotency-Key was already used for a different request."
        )
    return existing


def _post(
    db: Session,
    *,
    user: User,
    kind: str,
    amount_kobo: int,
    description: str | None,
    idempotency_key: str,
    fingerprint: str,
    legs: list[Leg],
) -> Transaction:
    if sum(leg.amount_kobo for leg in legs) != 0:
        raise ValueError("Ledger legs must sum to zero")  # programming error

    # Fast path: already processed (a client retry).
    existing = _find_existing(db, user.id, idempotency_key)
    if existing is not None:
        return _replay_or_conflict(existing, fingerprint)

    # Lock every affected wallet row, always in id order to avoid deadlocks.
    # populate_existing() is essential: without it SQLAlchemy would hand back
    # wallet objects already loaded in this session, with STALE balances read
    # before we held the lock, and concurrent transfers would overwrite each
    # other's updates (a lost-update bug caught by tests/test_concurrency.py).
    wallet_ids = sorted({leg.wallet_id for leg in legs})
    wallets = {
        w.id: w
        for w in db.scalars(
            select(Wallet)
            .where(Wallet.id.in_(wallet_ids))
            .order_by(Wallet.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    }

    # Re-check after acquiring the locks: a concurrent duplicate may have just committed.
    existing = _find_existing(db, user.id, idempotency_key)
    if existing is not None:
        db.rollback()
        return _replay_or_conflict(existing, fingerprint)

    for leg in legs:
        wallet = wallets[leg.wallet_id]
        if wallet.kind != "system" and wallet.balance_kobo + leg.amount_kobo < 0:
            db.rollback()
            raise InsufficientFundsError("Insufficient funds.")

    txn = Transaction(
        kind=kind,
        amount_kobo=amount_kobo,
        description=description,
        initiated_by_user_id=user.id,
        idempotency_key=idempotency_key,
        request_hash=fingerprint,
    )
    db.add(txn)
    try:
        db.flush()
    except IntegrityError:
        # The same key raced in through different wallets: treat it as a replay.
        db.rollback()
        existing = _find_existing(db, user.id, idempotency_key)
        if existing is None:
            raise
        return _replay_or_conflict(existing, fingerprint)

    for leg in legs:
        wallet = wallets[leg.wallet_id]
        wallet.balance_kobo += leg.amount_kobo
        db.add(
            LedgerEntry(
                transaction_id=txn.id,
                wallet_id=wallet.id,
                amount_kobo=leg.amount_kobo,
                balance_after_kobo=wallet.balance_kobo,
            )
        )

    audit.record(
        db,
        actor_user_id=user.id,
        action=f"money.{kind}",
        entity_type="transaction",
        entity_id=str(txn.reference),
        details={"amount_kobo": amount_kobo, "wallets": wallet_ids},
    )
    db.commit()
    return txn


def deposit(
    db: Session,
    *,
    user: User,
    amount_kobo: int,
    description: str | None,
    idempotency_key: str,
) -> Transaction:
    """Simulated funding: the money comes from the system wallet."""
    fingerprint = request_fingerprint(
        "deposit", {"amount_kobo": amount_kobo, "description": description}
    )
    main = get_main_wallet(db, user.id)
    system = get_system_wallet(db)
    return _post(
        db,
        user=user,
        kind="deposit",
        amount_kobo=amount_kobo,
        description=description,
        idempotency_key=idempotency_key,
        fingerprint=fingerprint,
        legs=[Leg(system.id, -amount_kobo), Leg(main.id, amount_kobo)],
    )


def transfer(
    db: Session,
    *,
    sender: User,
    recipient_email: str,
    amount_kobo: int,
    description: str | None,
    idempotency_key: str,
) -> Transaction:
    fingerprint = request_fingerprint(
        "transfer",
        {
            "recipient_email": recipient_email.strip().lower(),
            "amount_kobo": amount_kobo,
            "description": description,
        },
    )
    existing = _find_existing(db, sender.id, idempotency_key)
    if existing is not None:
        return _replay_or_conflict(existing, fingerprint)

    recipient = get_by_email(db, recipient_email)
    if recipient is None:
        raise NotFoundError("Recipient not found.")
    if recipient.id == sender.id:
        raise DomainError("You cannot transfer money to yourself.")

    source = get_main_wallet(db, sender.id)
    destination = get_main_wallet(db, recipient.id)
    return _post(
        db,
        user=sender,
        kind="transfer",
        amount_kobo=amount_kobo,
        description=description,
        idempotency_key=idempotency_key,
        fingerprint=fingerprint,
        legs=[Leg(source.id, -amount_kobo), Leg(destination.id, amount_kobo)],
    )


def move_between_own_wallets(
    db: Session,
    *,
    user: User,
    kind: str,
    from_wallet_id: int,
    to_wallet_id: int,
    amount_kobo: int,
    idempotency_key: str,
    fingerprint: str,
) -> Transaction:
    return _post(
        db,
        user=user,
        kind=kind,
        amount_kobo=amount_kobo,
        description=None,
        idempotency_key=idempotency_key,
        fingerprint=fingerprint,
        legs=[Leg(from_wallet_id, -amount_kobo), Leg(to_wallet_id, amount_kobo)],
    )


def statement(
    db: Session, *, wallet_id: int, cursor: int | None, limit: int
) -> tuple[list[tuple[LedgerEntry, Transaction]], int | None]:
    """Newest-first ledger lines for one wallet, using keyset (cursor) pagination."""
    query = (
        select(LedgerEntry, Transaction)
        .join(Transaction, LedgerEntry.transaction_id == Transaction.id)
        .where(LedgerEntry.wallet_id == wallet_id)
        .order_by(LedgerEntry.id.desc())
        .limit(limit + 1)
    )
    if cursor is not None:
        query = query.where(LedgerEntry.id < cursor)
    rows = list(db.execute(query))
    next_cursor = rows[limit - 1][0].id if len(rows) > limit else None
    return rows[:limit], next_cursor
