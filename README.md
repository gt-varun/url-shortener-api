# URL Shortener API

A small, production-shaped URL shortener built with **FastAPI**, **SQLAlchemy 2.0** and **PostgreSQL**.

Submit a long URL, get back a short link; visiting that short link redirects to the original URL.

---

## 1. Features

| Endpoint | Method | Description |
| --- | --- | --- |
| `/shorten` | POST | Accepts a long URL, returns a short URL (`201 Created`) |
| `/{short_code}` | GET | Redirects to the original URL (`307`), or `404` if unknown |
| `/api/stats/{short_code}` | GET | Returns the target URL and visit count without redirecting |
| `/health` | GET | Liveness probe |
| `/docs` | GET | Interactive Swagger UI (auto-generated) |

Additional behaviour:

- **URL validation** – invalid input is rejected with `422` by Pydantic (`AnyHttpUrl`).
- **Deduplication** – shortening the same URL twice returns the same short code instead of creating a duplicate row.
- **Optional custom codes** – `{"url": "...", "custom_code": "visma"}`; a code that is already taken returns `409 Conflict`.
- **Visit counting** – each redirect atomically increments a counter (`UPDATE ... SET visit_count = visit_count + 1`).
- **Automated tests** – 9 pytest tests covering the full API surface.

---

## 2. Project structure

```
URL Shortener/
├── app/
│   ├── config.py       # Settings loaded from environment / .env (pydantic-settings)
│   ├── database.py     # Engine, session factory, get_db() dependency
│   ├── models.py       # SQLAlchemy ORM model for the `urls` table
│   ├── schemas.py      # Pydantic request/response models (the API contract)
│   ├── crud.py         # Data-access layer + short-code generation
│   └── main.py         # FastAPI app and route handlers
├── tests/
│   ├── conftest.py     # Test fixtures (in-memory SQLite, no server needed)
│   └── test_api.py     # End-to-end API tests
├── Dockerfile
├── docker-compose.yml  # API + PostgreSQL, one command to run everything
├── requirements.txt
├── .env.example
└── README.md
```

The layering is deliberate: routes (`main.py`) handle HTTP concerns only, `crud.py` owns
all database access, and `schemas.py` defines the contract independently of the ORM model.
That keeps each file small and makes the data layer testable on its own.

---

## 3. Running the project

### Option A — Docker Compose (recommended, no local PostgreSQL needed)

```bash
docker compose up --build
```

This starts PostgreSQL 16 and the API together. The API waits for the database
health check before starting. Then open <http://localhost:8000/docs>.

To stop and remove the data volume:

```bash
docker compose down -v
```

### Option B — Run locally against your own PostgreSQL

1. **Create the database**

   ```bash
   createdb url_shortener
   ```

2. **Create a virtual environment and install dependencies**

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate        # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```

3. **Configure the connection**

   ```bash
   cp .env.example .env
   ```

   Edit `.env` if your credentials differ:

   ```
   DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/url_shortener
   BASE_URL=http://localhost:8000
   SHORT_CODE_LENGTH=7
   ```

4. **Start the server**

   ```bash
   uvicorn app.main:app --reload
   ```

The `urls` table is created automatically on startup. (For a real deployment this
would be replaced by Alembic migrations — noted in *Design notes* below.)

---

## 4. Usage examples

**Shorten a URL**

```bash
curl -X POST http://localhost:8000/shorten \
     -H "Content-Type: application/json" \
     -d '{"url": "https://www.visma.com/careers/some/very/long/path"}'
```

```json
{
  "short_code": "1rMyzi6",
  "short_url": "http://localhost:8000/1rMyzi6",
  "original_url": "https://www.visma.com/careers/some/very/long/path",
  "created_at": "2026-08-19T16:42:31.357331Z"
}
```

**Follow the short link**

```bash
curl -i http://localhost:8000/1rMyzi6
# HTTP/1.1 307 Temporary Redirect
# location: https://www.visma.com/careers/some/very/long/path
```

**Check statistics**

```bash
curl http://localhost:8000/api/stats/1rMyzi6
```

```json
{
  "short_code": "1rMyzi6",
  "short_url": "http://localhost:8000/1rMyzi6",
  "original_url": "https://www.visma.com/careers/some/very/long/path",
  "created_at": "2026-08-19T16:42:31.357331Z",
  "visit_count": 1
}
```

**Custom short code**

```bash
curl -X POST http://localhost:8000/shorten \
     -H "Content-Type: application/json" \
     -d '{"url": "https://example.com", "custom_code": "visma"}'
# -> http://localhost:8000/visma
```

---

## 5. Data model

Table `urls`:

| Column | Type | Notes |
| --- | --- | --- |
| `id` | integer, PK | Surrogate primary key |
| `short_code` | varchar(16), unique, indexed | The generated or custom code |
| `original_url` | varchar(2048) | The target URL |
| `visit_count` | bigint, default 0 | Incremented on every redirect |
| `created_at` | timestamptz, default `now()` | Set by the database, not the app |

The unique index on `short_code` serves double duty: it makes the redirect lookup
a single index hit, and it is the mechanism that guarantees codes are never reused
even if two requests race.

---

## 6. Design notes

**Short-code generation.** Codes are 7 random base62 characters from
`secrets.choice`, giving ~3.5 trillion combinations. Random codes are preferred over a
sequential-ID encoding because sequential codes are enumerable — anyone could walk
the whole database by counting up.

**Collision handling.** Rather than checking "does this code exist?" before inserting
(which is racy under concurrency), the insert is simply attempted and the unique
constraint is trusted: an `IntegrityError` triggers a retry with a new code. The
database, not the application, is the source of truth.

**307 instead of 301.** Browsers cache permanent redirects aggressively, so a `301`
would mean later visits never reach the API — breaking visit counting and making the
target impossible to change. A temporary redirect keeps the service in the loop.

**Validation at the edge.** `AnyHttpUrl` in the Pydantic schema rejects malformed
input before any handler code runs, so the database only ever stores well-formed URLs.

**Configuration.** All environment-specific values (database URL, public base URL,
code length) come from environment variables via `pydantic-settings`; no secrets or
hostnames are hard-coded.

**Known trade-off.** Tables are created at startup with `Base.metadata.create_all()`,
which suits an assignment-sized project but cannot evolve a schema safely. A production
version would use Alembic migrations, and would also add rate limiting on `/shorten`
and caching of hot codes in Redis.

---

## 7. Running the tests

```bash
pytest -q
```

```
9 passed
```

The suite runs against an in-memory SQLite database, so no PostgreSQL server is
required to run it. It covers short-link creation, invalid-URL rejection,
deduplication, custom codes, conflict handling, redirects, 404s and visit counting.

The API was additionally verified end-to-end against real PostgreSQL 16 via
`docker compose`.

---

## 8. Tech stack

- **FastAPI** — API framework, with automatic OpenAPI docs
- **PostgreSQL 16** — persistence
- **SQLAlchemy 2.0** — ORM, modern typed `Mapped[...]` style
- **psycopg 3** — PostgreSQL driver
- **Pydantic v2 / pydantic-settings** — validation and configuration
- **pytest + httpx** — testing
- **Docker Compose** — one-command local environment

---

*Author: Varun Y R — assessment submission for Visma.*
