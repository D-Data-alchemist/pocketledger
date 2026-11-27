# PocketLedger — Class Notes

---

## Lesson 1: Setting up a clean repository

### Virtual environment (`.venv`) vs secrets file (`.env`)

| | `.venv` (folder) | `.env` (file) |
|---|---|---|
| What it is | A folder holding a link to a Python interpreter plus its own installed libraries | A plain text file of settings, e.g. `SECRET_KEY=...` |
| Contains secrets? | No — just library code | **Yes** — passwords, API keys |
| Commit it? | No — big, and only works on the machine that built it | **Never** — it would leak secrets |

- A virtual environment is **not** a virtual machine. It's an ordinary folder.
- **Activating** it puts that folder first on your `PATH`, so `python` and `pip` use it.

### `requirements.txt` = the recipe, `.venv` = the cooked meal
Commit the small, portable recipe. Every machine rebuilds its own environment.

A teammate who clones the project runs:
```powershell
python -m venv .venv              # 1. create the environment
.venv\Scripts\Activate.ps1        # 2. activate it (easy to forget!)
pip install -r requirements.txt   # 3. install the packages
```

To update `requirements.txt` after installing something:
```powershell
pip freeze | Out-File -Encoding utf8 requirements.txt
```
- In PowerShell 5.1, `>` writes **UTF-16**, which breaks pip on other systems. Use `Out-File -Encoding utf8`.

### `.gitignore`
Each line is a pattern for files Git should not track.

| Syntax | Meaning |
|---|---|
| `name/` | A folder called `name`, at **any depth** |
| `*.ext` | Any file ending in `.ext` |
| `name` | A file or folder with exactly this name |
| `/name` | Only at the project root (leading slash) |
| `# text` | A comment |

Our file:
```gitignore
.venv/
__pycache__/
*.pyc
.env
.pytest_cache/
```

### ⚠️ `.gitignore` does NOT undo mistakes
- It only stops **untracked** files from being added.
- It does not remove files already committed, and it never erases **history**.
- If a secret is ever committed or pushed:
  1. **Rotate it** (change the password or key). This is the only step that really protects you.
  2. `git rm --cached .env`, then commit.
  3. If needed, rewrite history (e.g. `git filter-repo`).
- That's why `.gitignore` must exist **before** the first commit.

### Git basics
```
working folder --git add--> staging area --git commit--> history
```
```powershell
git status                    # what's changed / staged
git add .                     # stage everything (minus .gitignore'd files)
git status                    # REVIEW before committing!
git commit -m "Message"       # save a snapshot
git log --oneline             # view history
git branch -M main            # rename the current branch to main
```
- Always run `git status` between `add` and `commit` to catch anything wrong (like `.env`).

### PowerShell tips
- `cat file` (or `Get-Content file`) **prints** a file. Typing just `file` tries to open or run it.
- Git only sees what's saved on disk. A ● on the editor tab means unsaved. Press **Ctrl+S**.

---

## Lesson 2: Your first endpoint

### What an endpoint is
An **HTTP method + path**, e.g. `GET /health`. When a matching request arrives,
FastAPI calls your function and turns its return value into JSON.

### Decorators
```python
@app.get("/hello")        # decorator: "on GET /hello, call the function below"
def say_hello():          # an ordinary function; its name doesn't affect the URL
    return {"message": "hi"}   # dict → FastAPI sends it as JSON
```

### Running the server
```powershell
uvicorn app.main:app --reload
```
- `app.main` → the module `app/main.py`.
- `:app` → the variable named `app` inside that file (your `FastAPI(...)` object).
- `--reload` → restarts the server when you save a file. Development only.

Useful URLs:
- `http://127.0.0.1:8000/health` — the endpoint
- `http://127.0.0.1:8000/docs` — automatic interactive API docs
- `--reload` should **not** be used in production: it wastes resources watching files,
  restarts unexpectedly (cutting off requests in progress — e.g. halfway through a transfer),
  and doesn't support multiple workers. Production should change only when you deploy.

### Our health check
```python
@app.get("/health")
def health_check():
    return {"status": "ok"}
```
Hosting platforms call `/health` to check the app is alive, and restart it if not.

### Style (PEP 8)
- Two blank lines before top-level `def`s.
- Assignment gets spaces: `app = FastAPI(`
- Keyword arguments don't: `title="PocketLedger"`
- Indent continuation lines by 4 spaces.

### OpenAPI and Swagger
1. **OpenAPI** = a standard JSON description of an API. FastAPI generates it from your code → `/openapi.json`
2. **Swagger UI** = a web page that reads it and draws interactive docs → `/docs` (Try it out → Execute)
3. **ReDoc** = another view of the same description → `/redoc`

Your code *is* the documentation, so the docs can't drift out of date.

### HTTP status codes
| Range | Meaning | Examples |
|---|---|---|
| 2xx | Success | 200 OK, 201 Created |
| 4xx | The **client** made a mistake | 400 bad input, 401 not logged in, 403 forbidden, 404 not found, 409 conflict |
| 5xx | The **server** broke | 500 bug in our code |

- FastAPI returns 200 by default.
- Business-rule failures (e.g. insufficient funds) are **4xx**, never 500.

---

## Lesson 3: Your first automated test (pytest)

### Why tests
- Checking Swagger by hand is slow, gets forgotten, and doesn't scale.
- Money rules ("balance never negative", "a transfer never applies twice") must be *proven*, every time.

### Our test — `tests/test_health.py`
```python
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_health_check_ok():
    response = client.get("/health")             # Act
    assert response.status_code == 200           # Assert
    assert response.json() == {"status": "ok"}   # Assert
```
- `TestClient(app)` — a fake HTTP client that calls the app in memory (no Uvicorn needed).
- `response.status_code` → the number; `response.json()` → the body as a dict.
- `assert` → "this must be true", otherwise the test fails.
- `==` compares; `=` assigns.
- Shape: **Arrange → Act → Assert**.

### pytest rules
- Files: `test_*.py`. Functions: `test_*`. Anything else is **silently skipped**.
- `tests/__init__.py` — two underscores each side ("dunder"). `_init_.py` does nothing.
- Paths start with `/`: `client.get("/health")`.
- Run: `pytest -v` (verbose: lists each test).

### Reading a failure
```
>       assert response.json() == {"status": "okay"}
E       AssertionError: assert {'status': 'ok'} == {'status': 'okay'}
tests\test_health.py:10: AssertionError
```
- `>` = the line that failed. `E` = the error with real values (left = actual, right = expected).
- `file:line` tells you where.

### When a test fails: which side is wrong?
Decide whether the **code** or the **test** has the correct behaviour *before* changing either.
Never edit a test just to make it pass.

### Always see a test fail once
A test that has never failed hasn't proven it can catch anything (a typo in the name, an always-true assert).
Seeing it fail proves it runs, checks the right thing, and reports clearly.
**TDD** = write the test first → watch it fail (red) → write the code → watch it pass (green).

---

## Lesson 4: Configuration with pydantic-settings

### Why config lives outside the code
1. **Security** — secrets in code are visible to anyone with the repo, *including Git history*.
2. **Portability** — laptop, tests and production use different databases.
   Rule: **the same code everywhere, configuration from outside.**

### Environment variables & `.env`
- An **environment variable** is a named value the OS gives a program (`DATABASE_URL=...`).
- Servers set them in a dashboard; locally we list them in `.env`.
- `.env` format: `KEY=value` — no spaces, one per line.

### `app/core/config.py`
```python
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "PocketLedger"   # optional: has a default
    database_url: str                # REQUIRED: no default

    model_config = SettingsConfigDict(env_file=".env")


settings = Settings()                # created once; the rest of the app imports it
```
- `class Settings(BaseSettings)` → **inherits** loading + validation.
- `name: type` → a type annotation. `= value` → a default, which makes the field optional.
- Field names match env vars case-insensitively (`database_url` ← `DATABASE_URL`).
- Missing or invalid required setting → `ValidationError` **at startup**. That's what we want.

### Lessons from mistakes
- `database_url: str = None` made a required field optional, and the type was wrong too.
- `.env` containing `DATABASE_URL = None` gave the *string* `'None'`, and the app started anyway.
  **A wrong value that looks valid is worse than a crash.**
- `python -c "a; b"` → separate statements with `;` on one line.

### `.env` vs `.env.example`
| File | Contents | In Git? |
|---|---|---|
| `.env` | Real values | ❌ ignored |
| `.env.example` | Same names, fake values | ✅ committed — a template for teammates |

When you add a setting, add it to **both**.

### `.gitignore`: wildcards and exceptions
```gitignore
.env*            # .env, .env.local, .env.bak, ...
!.env.example    # ...except this one
```
- `!` = "don't ignore this".
- Rules are read top to bottom; **the last matching rule wins** → general rule first, exception after.
- `env.bak` (no leading dot) does NOT match `.env*`. No pattern catches everything, so always review `git status`.
- Debug: `git check-ignore -v <file>` shows which rule matched.

---

## Lesson 5: PostgreSQL in Docker

### What PostgreSQL is
A **database server**: a program that runs all the time and stores data safely in tables.
Why not Python variables or text files? Variables vanish on restart; files corrupt under concurrent writes.
PostgreSQL gives us:
- **Transactions** — "debit A *and* credit B" both happen or neither does. Money is never half-moved.
- **Concurrency control** — two simultaneous withdrawals can't spend the same money.
- **Constraints** — rules the database enforces itself (balance ≥ 0, unique email), even if code is buggy.

### Reading `DATABASE_URL`
`postgresql+psycopg://USER:PASSWORD@HOST:PORT/DATABASE`
- `localhost` = this same computer.
- `5432` = the **port** ("door") PostgreSQL listens on. FastAPI uses 8000.

### What Docker is
A **packaging** tool: runs programs in **containers** — isolated boxes with everything the program needs.
Same setup on every machine; easy to throw away and recreate; used in deployment.
Not a VM: containers share the host's OS kernel, so they're lightweight.

| Term | Meaning | Analogy |
|---|---|---|
| Client | The `docker` command | Remote control |
| Daemon / engine | Background service doing the work | The TV |
| Image | Read-only template | A **class** / recipe |
| Container | Running instance of an image | An **object** / cooked dish |
| Docker Hub | Online library of images | App store |

### Docker vs Render vs Kubernetes
- **Docker** *packages* the app. **Render** *hosts* (runs) it. They work together.
- **Vercel / Netlify** → mainly front ends. **Render / Railway / Fly.io** → back ends + managed PostgreSQL.
- **Kubernetes** orchestrates many containers across many machines. Overkill for PocketLedger.

### Troubleshooting Docker on Windows
Docker Desktop runs its engine inside **WSL 2**. If `docker` returns `500 Internal Server Error`:
1. Quit Docker Desktop (tray icon) → `wsl --shutdown` → reopen Docker Desktop.
2. Still failing → Docker Desktop → Troubleshoot → Restart.
Test with `docker run hello-world`.

### `compose.yaml`
```yaml
services:
  db:
    image: postgres:18
    environment:
      POSTGRES_USER: pocketledger
      POSTGRES_PASSWORD: devpassword
      POSTGRES_DB: pocketledger
    ports:
      - "5432:5432"
    volumes:
      - pgdata:/var/lib/postgresql

volumes:
  pgdata:
```
- YAML: indentation = structure, `key: value`, **spaces never tabs**.
- `image: name:tag` — the tag pins the version (like `requirements.txt`).
- `ports: "laptop:container"` — opens a door from `localhost` into the isolated container.
  `0.0.0.0:5432->5432/tcp` = all laptop interfaces, port 5432 → forwarded → container port 5432, over TCP.
  Use `"127.0.0.1:5432:5432"` to allow only your own machine.
- `volumes` — containers are disposable; a volume keeps the data.
- ⚠️ PostgreSQL 18 stores data in `/var/lib/postgresql`; versions before 18 use `/var/lib/postgresql/data`.
  Changing versions can silently change behaviour — read release notes.

### Dev password in `compose.yaml`?
OK locally: fake data, throwaway password everyone who clones needs.
NOT OK in production: real data, and Git history is forever → production secrets go in the host's environment variables.

### Compose commands
```powershell
docker compose up -d     # start (-d = detached / background)
docker compose ps        # status
docker compose down      # stop (data stays in the volume)
docker compose exec db pg_isready -U pocketledger   # is the DB accepting connections?
```
- Run them **from the project folder** — "no configuration file provided" = wrong folder.
- A slow/broken download (`unexpected EOF`) → just rerun; finished **layers** are kept.
- `-alpine` images are about half the size (minimal Linux) — good for slow connections.

### Terminal basics
- `cd <path>` = change directory; `cd ..` = up one level; `pwd` = where am I?
- Use the **VS Code terminal** (Ctrl + `): right folder, `(.venv)` active, no admin rights.
- **Principle of least privilege**: give a program only the access it needs. Don't use Admin PowerShell.

### psql — talking SQL directly
```powershell
docker compose exec db psql -U pocketledger
```
| Command | Does |
|---|---|
| `SELECT version();` | A SQL **query**. SQL statements end with `;` |
| `\l` | List databases (`postgres`, `template0/1` are built-in) |
| `\dt` | List tables |
| `\q` | Quit |
- `(END)` = you're in a **pager** → press `q`.
- Results come back as rows and columns.

### First tables (preview)
- `users`: id, email (unique), hashed_password, full_name, created_at
- `wallets`: id, **user_id → users.id** (a **foreign key**, enforced by the DB), currency, created_at
- No `balance` column on purpose — think about why before the ledger lessons.

---

## Lesson 6: Connecting from Python with SQLAlchemy

### The layers
```
Your code ──▶ SQLAlchemy ──▶ psycopg (driver) ──▶ PostgreSQL
```
- **psycopg** = the driver that speaks PostgreSQL's network protocol (`+psycopg` in the URL).
- **SQLAlchemy** = manages connections; later lets us describe tables as Python classes.

### `app/core/database.py`
```python
from sqlalchemy import create_engine
from app.core.config import settings

engine = create_engine(
    settings.database_url,                 # from config, never hard-coded
    connect_args={"connect_timeout": 5},   # fail fast!
)
```
- The **engine** = the app's single gateway to the database. Create it **once**.
- It manages a **connection pool**: keeps connections open and lends them out (opening one is slow).
- Creating the engine is **lazy** — it doesn't connect until first use.
- `settings.database_url` → object**.**attribute (like `response.status_code`).
- Why from config? **Security** (no password in code/Git) + **portability** (dev / test / prod URLs differ).
- A function call whose result isn't stored or used is usually a bug or leftover.

### Context manager: `with`
```python
with engine.connect() as connection:              # borrow a connection
    result = connection.execute(text("SELECT 1")) # raw SQL must be wrapped in text()
    print(result.scalar())                        # the single value → 1
# connection returned AUTOMATICALLY here, even if an error happened
```
- Library analogy: the pool has a few copies of a book. Borrow → use → **return**.
- Without `with`, an error before `close()` means the connection is never returned
  → the pool runs out → the app freezes (**connection leak**).
- `text()` = a deliberate "this is raw SQL" label (raw SQL strings are where SQL injection comes from).
- `.scalar()` = get the single value out of a one-row, one-column result.
- `SELECT 1` = the "are you there?" query.

### Imports use module paths
`app/core/database.py` → `from app.core.database import engine`
Dots between folders, **never `.py`**.

### `tests/test_database.py`
```python
from sqlalchemy import text
from app.core.database import engine


def test_database_connection():
    with engine.connect() as connection:
        result = connection.execute(text("SELECT 1"))
        assert result.scalar() == 1
```

### Timeouts: fail fast
- Without a timeout, a stopped database made pytest **hang for minutes**.
- **Every network call needs a timeout.**
- `localhost` has two addresses (`::1` IPv6, `127.0.0.1` IPv4) → each is tried → the timeout is effectively doubled.
- Why fail fast?
  - **User:** gets a clear error and can retry, instead of an endless spinner.
  - **Server:** waiting requests tie up workers and pool connections → pile-up → the whole app freezes
    (**cascading failure**).

### Reading a long traceback
1. Start at the **bottom**: the short summary (which test, error type, cause).
2. Then the `E` lines (the details).
3. Skim `.venv\Lib\site-packages\...` lines — library internals. Focus on lines in **your** files.
- `OperationalError` = SQLAlchemy's "database unreachable/broken".

### ⚠️ Tracebacks can leak secrets
Our traceback printed `password=devpassword`. In production, tracebacks go to logs that many people read.
Never let raw tracebacks with secrets reach production logs.

### Our `/health` is lying
It never touches the database, so it says "ok" even when the DB is down.
Render would think the app is healthy while every real request fails. To fix soon.

---

## Lesson 7: Your first model — `User`

### The ORM (Object-Relational Mapper)
| Database | Python |
|---|---|
| table (`users`) | class (`User`) |
| column (`email`) | attribute (`User.email`) |
| row (one user) | object (`User(email=...)`) |

### Constraints — rules the database enforces on every write
| Constraint | Meaning |
|---|---|
| Primary key | Unique ID per row, never empty, auto-numbered by PostgreSQL |
| `unique=True` | No two rows share the value |
| NOT NULL | Value required |
- The DB is the **last line of defence**: code has bugs, and many pieces of code write to it.
- **Race condition (Q24):** two simultaneous sign-ups can both pass a Python "does it exist?" check
  before either inserts. Only the DB's UNIQUE constraint stops the duplicate.

### `app/models/base.py`
```python
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
```
One shared parent; it keeps the **metadata** (list of all tables).

### `app/models/user.py`
```python
from datetime import datetime

from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    full_name: Mapped[str] = mapped_column(String(100))
    hashed_password: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
```
Shape of a column: `name: Mapped[python type] = mapped_column(db type, rules)`
- `Mapped[str]` → text, and **NOT NULL** (no `| None`). `Mapped[str | None]` would allow NULL.
- `String(255)` → `VARCHAR(255)`: text with a **max length**. Protects against junk/huge input. Emails max out at 254.
- `Mapped[str]` tells Python "text"; `String(255)` tells PostgreSQL "text, max 255".
- `hashed_password` → **never store real passwords**. A hash is a one-way scramble; at login, hash the input and compare.
- `DateTime(timezone=True)` → `timestamp with time zone`. Avoids timezone confusion (classic financial bug).
- `server_default=func.now()` → PostgreSQL fills in the time itself.
- Class name singular (`User`), table name plural lowercase (`users`).

### Python gotchas from this lesson
- **Indentation decides what belongs to the class.** An unindented line silently isn't part of it.
- Import order: **standard library** → **third-party** → **your project**, blank line between groups.
- Preview SQL: `python -c "from sqlalchemy.schema import CreateTable; from app.models.user import User; print(CreateTable(User.__table__))"`

---

## Lesson 8: Alembic migrations

### Concept
A **migration** = a small numbered script describing **one schema change**, with `upgrade()` and `downgrade()`.
Committed to Git → every database can be brought to the same structure. "Git for your database structure."

### Setup
```powershell
alembic init migrations
```
In `migrations/env.py`:
```python
from app.core.config import settings
from app.models.base import Base
from app.models.user import User  # noqa: F401   ← importing registers the model

config = context.config
config.set_main_option("sqlalchemy.url", settings.database_url)   # URL from .env, never alembic.ini

target_metadata = Base.metadata   # "here are my tables"
```
- Every new model must be imported in `env.py`, or autogenerate won't see it.

### Workflow
```powershell
alembic revision --autogenerate -m "describe the change"   # write a migration by comparing models ↔ DB
# READ the generated file! ("please adjust!")
alembic upgrade head                                       # apply all new migrations
alembic downgrade -1                                       # undo the last one
```
- ⚠️ Autogenerate can be wrong — e.g. a renamed column looks like drop + add = **data loss**. Always review.

### `alembic_version`
A one-row table storing the ID of the newest migration this DB has run.
Alembic compares it with the files and runs only newer ones. Running `upgrade head` twice is safe.

### What PostgreSQL made of our model (`\d users`)
- `id` → `nextval('users_id_seq')` — a **sequence** (counter) for auto-numbering.
- `created_at` → `timestamp with time zone`, default `now()`.
- `users_email_key` → the UNIQUE constraint.

---

## Lesson 9: Test database, sessions and fixtures

### Session & transactions
```python
session.add(user)    # stage it — nothing written yet
session.commit()     # write permanently
session.rollback()   # throw away everything since the last commit
```
- A **transaction** = a group of changes that is **all-or-nothing**.
- Transfers later: "debit A + credit B" in ONE transaction → money is never half-moved.

### Why a separate test database (`pocketledger_test`)
Tests would fill dev with junk, leftover data causes random results, and a wrong URL could wipe real data.
```powershell
docker compose exec db psql -U pocketledger -c "CREATE DATABASE pocketledger_test;"
```
Setting: `test_database_url: str` in config + `TEST_DATABASE_URL=` in `.env` and `.env.example`.

### pytest fixtures (`tests/conftest.py`, loaded automatically)
```python
@pytest.fixture
def db_session():
    ...setup...
    yield session      # hand to the test, pause
    ...cleanup...      # runs after the test, even if it failed

def test_x(db_session):   # ask for a fixture by naming it as a parameter
```
- `scope="session"` → once per test **run** (e.g. `create_all` / `drop_all` tables).
- `autouse=True` → runs automatically. Downside: if it breaks, **every** test errors.
- `Base.metadata.create_all(engine)` builds tables from models (tests only; prod uses Alembic).

### The rollback trick (Q27)
Each test runs inside a transaction that is **rolled back** afterwards
(`join_transaction_mode="create_savepoint"` lets the test call `commit()` safely).
→ Every test starts with an empty DB, so inserting `ada@example.com` in every test never clashes.
**Every test starts from a clean, known state.**

### `tests/test_user_model.py`
```python
def test_create_user(db_session):
    user = User(email="ada@example.com", full_name="Ada Lovelace", hashed_password="fakehash")
    db_session.add(user)
    db_session.commit()
    assert user.id is not None          # the DB assigned an id → it was saved


def test_create_user_duplicate_email(db_session):
    ...add + commit first Ada...
    db_session.add(second_ada)
    with pytest.raises(IntegrityError):  # this block MUST raise, or the test fails
        db_session.commit()
```
- `IntegrityError` = the DB **refused** a write that breaks a constraint.
- Compare with None using `is` / `is not`, not `==`.
- File names must be `test_*.py` — `tests_user_model.py` is silently skipped!
