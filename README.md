# PocketLedger

**Live API docs:** https://pocketledger-api-5par.onrender.com/docs  
_(Free hosting: the first request after a quiet period can take ~30–60 s while the server wakes up.)_

A simulated wallet and transaction API built with **FastAPI, PostgreSQL, SQLAlchemy 2, Alembic and pytest**.
Users can sign up, fund a wallet, send money to each other, save towards goals and review their history,
on top of a **double-entry ledger** designed for correctness under retries and concurrent requests.

> Simulated only: no real banks, cards or customer money.

## Features

| Area | What it does |
|---|---|
| Auth | Sign-up and login with salted **scrypt** password hashing and **JWT** bearer tokens |
| Wallets | Every user gets an NGN wallet; balances are **integer kobo**, never floats |
| Ledger | Every movement is a transaction whose ledger entries **sum to zero** |
| Transfers | Atomic, row-locked, overdraft-proof transfers between users |
| Idempotency | `Idempotency-Key` header on every money endpoint, so a retry never moves money twice |
| History | Per-wallet statement with running balance and cursor pagination |
| Savings goals | Goals backed by their own wallet; saving or withdrawing is a ledger transfer |
| Audit log | Append-only record of logins, failed logins, sign-ups and money movements |
| Health | `/health` checks the database too (returns `503` if it's unreachable) |

## Architecture

A **modular monolith**, kept as one deployable service on purpose. There's no need for microservices at this scale.

```
app/
├── api/        HTTP layer: routes, auth dependency, request/response wiring
├── services/   Business rules (ledger, users, savings, audit), with no HTTP knowledge
├── models/     SQLAlchemy tables and database-level constraints
├── schemas/    Pydantic request/response shapes and validation
└── core/       Config, database engine/session, security, domain errors
migrations/     Alembic schema migrations
tests/          pytest suite (API, ledger integrity, concurrency)
```

Services raise domain errors (`InsufficientFundsError`, `ConflictError`…). One handler in `main.py` maps
them to HTTP status codes, so the business rules can be tested without a web server.

## How the money stays correct

**1. Integer kobo only.** Amounts are `BIGINT` kobo (₦1 = 100 kobo). The API rejects floats and strings
(`10.5`, `"100"`) with `422`, using Pydantic strict integers.

**2. Double-entry ledger.** A `transactions` row describes the business event; its `ledger_entries`
debit (`-`) and credit (`+`) wallets and must sum to zero. Deposits are funded from a single *system*
wallet, so money is never created from nothing. Each entry stores `balance_after_kobo`, which gives
statements a running balance.

**3. Cached balance, ledger as source of truth.** `wallets.balance_kobo` is updated in the **same database
transaction** as the entries that change it. This keeps reads fast, and lets PostgreSQL enforce
`CHECK (balance_kobo >= 0)`. A test asserts that every cached balance equals the sum of its ledger entries.

**4. Concurrency.** A transfer locks the affected wallet rows with `SELECT … FOR UPDATE`, **always in
wallet-id order** so two opposite transfers can't deadlock. The test suite fires 20 parallel ₦10 transfers
at a ₦100 balance and asserts that exactly 10 succeed.

> The concurrency test caught a real bug during development: SQLAlchemy's identity map returned a wallet
> object loaded *before* the lock, with a stale balance, so parallel transfers overwrote each other
> (a "lost update"). The fix is `populate_existing()` on the locking query. It's documented in
> `app/services/ledger.py`.

**5. Idempotency.** Money endpoints require an `Idempotency-Key` header. `(user, key)` is `UNIQUE` in the
database, and a hash of the request body is stored with it:
- same key + same body → the original transaction is returned (safe retry)
- same key + different body → `409 Conflict`
- simultaneous retries → only one wins the unique constraint, and the rest return its result

**6. Defence in depth.** Rules are checked in Python for clear error messages, then enforced again by
PostgreSQL: `UNIQUE` emails, `CHECK` constraints on amounts, balances and wallet kinds, foreign keys,
and partial unique indexes (one main wallet per user, one system wallet).

## Security notes

- Passwords: salted scrypt (stdlib), constant-time comparison, and a 128-character max length (hashing is slow
  on purpose, so unbounded input would be a denial-of-service risk).
- Login returns the **same error and similar timing** for an unknown email and a wrong password, so attackers
  can't discover which emails are registered.
- Responses never include password hashes: separate input and output schemas make that impossible.
- Authorisation is enforced in queries (e.g. a savings goal is looked up by `id` **and** `user_id`), and other
  users' resources return `404`.
- Unexpected errors return a generic `500`. Tracebacks are logged server-side only.
- Secrets come from environment variables. `.env` is git-ignored, and `.env.example` documents them.

## Running locally

Requirements: Python 3.12+ and Docker.

```bash
cp .env.example .env                  # then set real values (generate SECRET_KEY as shown in the file)
docker compose up -d                  # PostgreSQL 18
docker compose exec db psql -U pocketledger -c "CREATE DATABASE pocketledger_test;"

python -m venv .venv
.venv\Scripts\activate                # Windows  (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt

alembic upgrade head
uvicorn app.main:app --reload
```

Interactive docs: **http://127.0.0.1:8000/docs**

## Tests

```bash
pytest -v
```

The suite covers 28 cases: auth, validation, deposits, transfers, insufficient funds, idempotent retries
and conflicts, ledger balancing, pagination, savings goals, authorisation, audit logging and concurrency.
API tests run inside a transaction that's rolled back after each test. Concurrency tests use real
commits on separate connections. GitHub Actions runs migrations (up and down) and the full suite against
PostgreSQL 18 on every push.

## API overview

| Method | Path | Auth | Notes |
|---|---|---|---|
| POST | `/auth/signup` | – | Creates user and wallet |
| POST | `/auth/login` | – | Returns a bearer token |
| GET | `/users/me` | ✓ | |
| GET | `/wallets/me` | ✓ | Balance |
| POST | `/wallets/me/deposits` | ✓ | Simulated funding · `Idempotency-Key` |
| GET | `/wallets/me/transactions` | ✓ | `?limit=&cursor=` |
| POST | `/transfers` | ✓ | `Idempotency-Key` |
| POST/GET | `/savings-goals` | ✓ | |
| POST | `/savings-goals/{id}/deposits` | ✓ | `Idempotency-Key` |
| POST | `/savings-goals/{id}/withdrawals` | ✓ | `Idempotency-Key` |
| GET | `/audit-logs/me` | ✓ | |
| GET | `/health` | – | Includes a database check |

Example:

```bash
curl -X POST http://127.0.0.1:8000/transfers \
  -H "Authorization: Bearer <token>" \
  -H "Idempotency-Key: 6f1c0b9e-3c1a-4f5e-9d2a-1b7e8c4d2f10" \
  -H "Content-Type: application/json" \
  -d '{"recipient_email": "bola@example.com", "amount_kobo": 250000, "description": "Lunch"}'
```

## Deployment

Deployed on **Render** (Docker web service, defined in `render.yaml`) with **Neon** serverless PostgreSQL.
The `Dockerfile` runs `alembic upgrade head` and then starts Uvicorn on `$PORT`, as a non-root user.
`DATABASE_URL` is set in the Render dashboard (plain `postgresql://` URLs are converted to the psycopg driver
automatically), `SECRET_KEY` is generated by Render, and `/health` is the health check path.

## Possible next steps

Refresh tokens and logout, rate limiting on login, multi-currency wallets, a reconciliation job that
re-checks ledger totals, and structured JSON logging.
