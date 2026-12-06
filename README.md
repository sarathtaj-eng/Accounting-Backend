# BizNexa Backend — Cloudflare Python Worker

This package adapts the existing FastAPI API to Cloudflare Python Workers and connects PostgreSQL through the existing Hyperdrive binding. The quote, contact, assessment and health endpoints are retained.

## Cloudflare configuration

- Worker name: `accounting-backend`
- Entry point: `worker.py`
- Hyperdrive binding: `HYPERDRIVE`
- Existing Hyperdrive configuration ID is set in `wrangler.jsonc`.
- No database password is stored in this repository. Credentials are supplied by the Hyperdrive binding.

## Cloudflare Git integration build settings

In the Cloudflare Worker dashboard, open **Settings → Builds → Build configuration** and set:

- **Build command:** `uv sync`
- **Deploy command:** `uv run pywrangler deploy`
- **Root directory:** `/`

These explicit commands are important. Do not use `pip install -r requirements.txt` or `npx wrangler deploy` for this Python Worker. The `requirements.txt` file is retained only for traditional local FastAPI development. The project is pinned to Python 3.13 (`>=3.13,<3.14`) to avoid selecting Python 3.14 in a generic build environment.

## Deploy using Python Workers

Cloudflare Python Workers are deployed with `pywrangler`, not by treating this repository as a conventional Uvicorn server. Install Node.js and `uv`, then run:

```bash
uv sync
uv run pywrangler dev
```

Test `GET /api/health`, then test quote/contact/assessment submissions using test data. When local tests pass, deploy with:

```bash
uv run pywrangler deploy
```

The Worker must be connected to the existing `HYPERDRIVE` binding. Do not add a `DATABASE_URL` containing a password to GitHub.

## Important notes

- The database schema is created on the first stored enquiry, rather than during application startup, because Cloudflare provides the database binding at request time.
- The current in-memory rate limiter is retained from the original starter backend; it is per Worker isolate and is not a global production rate limit.
- Run production schema migrations before making schema changes.
- Python Workers currently support synchronous SQLAlchemy, not async SQLAlchemy.
- Keep the frontend's API base URL unchanged until this Worker is deployed and the endpoints have been tested.

## Local traditional FastAPI development

The `requirements.txt` file is retained for local Uvicorn development. For local development without Cloudflare bindings, set a private `DATABASE_URL` in `.env` and adapt the binding lookup for a local environment. Never commit `.env`.


## Important Cloudflare deployment note

Do not add a `requirements.txt` file to this repository. Pywrangler requires
Python dependencies to be declared in `pyproject.toml` and exits if
`requirements.txt` exists. The Cloudflare build settings should be:

- Build command: `uv sync`
- Deploy command: `uv run pywrangler deploy`
- Root directory: `/`

The existing `pyproject.toml` declares the runtime dependencies and
`workers-py` tooling. For local development outside Cloudflare, install the
runtime dependencies from `pyproject.toml` with `uv sync`.
