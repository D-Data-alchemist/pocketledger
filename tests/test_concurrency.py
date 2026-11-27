"""Concurrency: many simultaneous transfers must never overspend a wallet.

These use real commits on separate database connections (one per thread),
because row locks only matter between different transactions.
"""

from concurrent.futures import ThreadPoolExecutor

from app.core.exceptions import InsufficientFundsError
from app.schemas.user import UserCreate
from app.services import ledger, users
from tests.conftest import new_key


def test_concurrent_transfers_never_overdraw(committed_sessionmaker):
    with committed_sessionmaker() as db:
        sender = users.create_user(
            db, UserCreate(email="sender@example.com", full_name="S", password="s3cure-pass")
        )
        users.create_user(
            db, UserCreate(email="receiver@example.com", full_name="R", password="s3cure-pass")
        )
        ledger.deposit(
            db, user=sender, amount_kobo=10_000, description=None, idempotency_key=new_key()
        )

    def attempt_transfer(_):
        with committed_sessionmaker() as db:
            try:
                ledger.transfer(
                    db,
                    sender=sender,
                    recipient_email="receiver@example.com",
                    amount_kobo=1_000,
                    description=None,
                    idempotency_key=new_key(),
                )
                return "ok"
            except InsufficientFundsError:
                return "insufficient"

    # 20 parallel ₦10 transfers from a ₦100 balance: exactly 10 may succeed.
    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(attempt_transfer, range(20)))

    assert results.count("ok") == 10
    assert results.count("insufficient") == 10
    with committed_sessionmaker() as db:
        assert ledger.get_main_wallet(db, sender.id).balance_kobo == 0


def test_concurrent_retries_with_same_key_apply_once(committed_sessionmaker):
    with committed_sessionmaker() as db:
        sender = users.create_user(
            db, UserCreate(email="sender@example.com", full_name="S", password="s3cure-pass")
        )
        users.create_user(
            db, UserCreate(email="receiver@example.com", full_name="R", password="s3cure-pass")
        )
        ledger.deposit(
            db, user=sender, amount_kobo=10_000, description=None, idempotency_key=new_key()
        )
    key = new_key()

    def retry(_):
        with committed_sessionmaker() as db:
            return ledger.transfer(
                db,
                sender=sender,
                recipient_email="receiver@example.com",
                amount_kobo=1_000,
                description=None,
                idempotency_key=key,
            ).reference

    with ThreadPoolExecutor(max_workers=8) as pool:
        references = set(pool.map(retry, range(8)))

    assert len(references) == 1  # every retry got the same transaction back
    with committed_sessionmaker() as db:
        assert ledger.get_main_wallet(db, sender.id).balance_kobo == 9_000
