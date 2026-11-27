from sqlalchemy import func, select

from app.models import LedgerEntry, Wallet
from tests.conftest import balance, deposit, new_key, signup_and_login


def _transfer(client, headers, to_email, amount_kobo, key=None):
    return client.post(
        "/transfers",
        json={"recipient_email": to_email, "amount_kobo": amount_kobo},
        headers={**headers, "Idempotency-Key": key or new_key()},
    )


# ---------- Deposits ----------


def test_deposit_increases_balance(client):
    ada = signup_and_login(client, "ada@example.com")
    deposit(client, ada, 500_000)
    assert balance(client, ada) == 500_000


def test_amount_must_be_positive_integer_kobo(client):
    ada = signup_and_login(client, "ada@example.com")
    for bad in (0, -5000, 10.5, "100"):
        response = client.post(
            "/wallets/me/deposits",
            json={"amount_kobo": bad},
            headers={**ada, "Idempotency-Key": new_key()},
        )
        assert response.status_code == 422, bad


def test_money_endpoints_require_idempotency_key(client):
    ada = signup_and_login(client, "ada@example.com")
    response = client.post("/wallets/me/deposits", json={"amount_kobo": 100}, headers=ada)
    assert response.status_code == 422


# ---------- Transfers ----------


def test_transfer_moves_money(client):
    ada = signup_and_login(client, "ada@example.com")
    bola = signup_and_login(client, "bola@example.com")
    deposit(client, ada, 100_000)

    response = _transfer(client, ada, "bola@example.com", 30_000)

    assert response.status_code == 201
    assert balance(client, ada) == 70_000
    assert balance(client, bola) == 30_000


def test_insufficient_funds_rejected_and_nothing_moves(client):
    ada = signup_and_login(client, "ada@example.com")
    bola = signup_and_login(client, "bola@example.com")
    deposit(client, ada, 10_000)

    response = _transfer(client, ada, "bola@example.com", 10_001)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "insufficient_funds"
    assert balance(client, ada) == 10_000
    assert balance(client, bola) == 0


def test_cannot_transfer_to_self(client):
    ada = signup_and_login(client, "ada@example.com")
    deposit(client, ada, 10_000)
    assert _transfer(client, ada, "ada@example.com", 100).status_code == 400


def test_unknown_recipient_is_404(client):
    ada = signup_and_login(client, "ada@example.com")
    deposit(client, ada, 10_000)
    assert _transfer(client, ada, "ghost@example.com", 100).status_code == 404


# ---------- Idempotency ----------


def test_retry_with_same_key_moves_money_once(client):
    ada = signup_and_login(client, "ada@example.com")
    bola = signup_and_login(client, "bola@example.com")
    deposit(client, ada, 100_000)
    key = new_key()

    first = _transfer(client, ada, "bola@example.com", 25_000, key=key)
    retry = _transfer(client, ada, "bola@example.com", 25_000, key=key)

    assert first.status_code == retry.status_code == 201
    assert first.json()["reference"] == retry.json()["reference"]
    assert balance(client, ada) == 75_000
    assert balance(client, bola) == 25_000


def test_same_key_different_request_is_409(client):
    ada = signup_and_login(client, "ada@example.com")
    signup_and_login(client, "bola@example.com")
    deposit(client, ada, 100_000)
    key = new_key()

    assert _transfer(client, ada, "bola@example.com", 1_000, key=key).status_code == 201
    assert _transfer(client, ada, "bola@example.com", 9_999, key=key).status_code == 409


# ---------- Ledger integrity ----------


def test_ledger_always_balances(client, db_session):
    ada = signup_and_login(client, "ada@example.com")
    signup_and_login(client, "bola@example.com")
    deposit(client, ada, 50_000)
    _transfer(client, ada, "bola@example.com", 20_000)

    # Double entry: across all wallets, money in == money out.
    assert db_session.scalar(select(func.sum(LedgerEntry.amount_kobo))) == 0

    # Every cached balance equals the sum of that wallet's ledger entries.
    for wallet in db_session.scalars(select(Wallet)):
        ledger_total = db_session.scalar(
            select(func.coalesce(func.sum(LedgerEntry.amount_kobo), 0)).where(
                LedgerEntry.wallet_id == wallet.id
            )
        )
        assert wallet.balance_kobo == ledger_total


# ---------- History ----------


def test_transaction_history_is_paginated_newest_first(client):
    ada = signup_and_login(client, "ada@example.com")
    signup_and_login(client, "bola@example.com")
    deposit(client, ada, 100_000)
    for amount in (1_000, 2_000, 3_000):
        _transfer(client, ada, "bola@example.com", amount)

    page1 = client.get("/wallets/me/transactions?limit=2", headers=ada).json()
    assert [i["amount_kobo"] for i in page1["items"]] == [-3_000, -2_000]
    assert page1["items"][0]["balance_after_kobo"] == 94_000

    page2 = client.get(
        f"/wallets/me/transactions?limit=2&cursor={page1['next_cursor']}", headers=ada
    ).json()
    assert [i["amount_kobo"] for i in page2["items"]] == [-1_000, 100_000]
    assert page2["next_cursor"] is None


# ---------- Savings goals ----------


def test_savings_goal_flow(client):
    ada = signup_and_login(client, "ada@example.com")
    deposit(client, ada, 100_000)
    goal = client.post(
        "/savings-goals", json={"name": "New laptop", "target_kobo": 80_000}, headers=ada
    ).json()

    saved = client.post(
        f"/savings-goals/{goal['id']}/deposits",
        json={"amount_kobo": 60_000},
        headers={**ada, "Idempotency-Key": new_key()},
    )
    assert saved.status_code == 201
    assert balance(client, ada) == 40_000

    goals = client.get("/savings-goals", headers=ada).json()
    assert goals[0]["saved_kobo"] == 60_000
    assert goals[0]["progress_percent"] == 75.0

    too_much = client.post(
        f"/savings-goals/{goal['id']}/withdrawals",
        json={"amount_kobo": 60_001},
        headers={**ada, "Idempotency-Key": new_key()},
    )
    assert too_much.status_code == 422


def test_cannot_use_someone_elses_goal(client):
    ada = signup_and_login(client, "ada@example.com")
    bola = signup_and_login(client, "bola@example.com")
    deposit(client, bola, 10_000)
    goal = client.post(
        "/savings-goals", json={"name": "Trip", "target_kobo": 5_000}, headers=ada
    ).json()

    response = client.post(
        f"/savings-goals/{goal['id']}/deposits",
        json={"amount_kobo": 1_000},
        headers={**bola, "Idempotency-Key": new_key()},
    )
    assert response.status_code == 404


# ---------- Audit ----------


def test_audit_log_records_money_and_auth_events(client):
    ada = signup_and_login(client, "ada@example.com")
    deposit(client, ada, 1_000)
    actions = [e["action"] for e in client.get("/audit-logs/me", headers=ada).json()]
    assert actions[:3] == ["money.deposit", "user.login", "user.signup"]
