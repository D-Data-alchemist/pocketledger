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
