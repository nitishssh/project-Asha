# Issue #6 — FastAPI backend scaffold

Status: Draft for autoplan premise confirmation

## Speech provider decision

Decision: keep the implementation provider-neutral and do not make the product depend on a Wispr Flow SDK or API.

- Ship the current Google Speech-to-Text adapter for the demo when credentials are configured.
- Preserve typed fallback and simulation mode as first-class paths.
- Add a follow-up adapter for self-hosted Whisper/faster-whisper and compare it with Google on the synthetic Malayalam–English evaluation set.
- Keep provider credentials and model execution behind the backend; the client only sees the transcriber contract.
- Make the primary and alternative Indian language codes environment-configurable; Malayalam-English remains the default demo configuration.
- This is a follow-up implementation task, not a blocker for the current MVP ship.

## Premises

- The immediate deliverable is a runnable backend foundation that teammates can use from a fresh checkout.
- The existing local prototype is reference material. Its working route and startup conventions can carry forward. Its uncommitted worker workflows belong in scoped follow-up work.
- The merged mock connector module and schema checks are shared dependencies. API wiring follows the scaffold.
- The app remains an ASHA-worker prototype with synthetic data. Health is public. Future worker routes follow the agreed JWT-only and assigned-caseload boundaries.

## Proposed implementation

1. Branch from current main in an isolated worktree.
2. Add a package-importable FastAPI application at `backend/main.py` with `GET /api/v1/health`. Use one repository-root launch command, `python -m uvicorn backend.main:app --port 8080`.
3. Define FastAPI router module boundaries for extraction, sync, and connector operations. Mount routes as their implementations land. Keep OpenAPI limited to callable operations.
4. Review the existing environment template and document which startup settings the app consumes. Local startup requires no provider credentials.
5. Add startup and health tests to CI alongside the existing connector schema suite. Verify a fresh checkout can start the server and return the documented response via curl.

## Scope decisions for review

| Approach | Benefit | Cost |
|---|---|---|
| Focused scaffold | Gives contributors a small PR and a runnable foundation for #7, #10, and #13 | Requires follow-up PRs for worker workflows |
| Import the full local prototype | Makes more of the demo available in one merge | Expands review into auth, persistence, browser code, and obsolete tests |

Recommendation is the focused scaffold. There is no UI change in this plan. Developer onboarding and API structure are in scope for DX review.

## Database migration contract

The local demo uses `sqlite+aiosqlite:///./asha-demo.sqlite3`. Pilot deployments use a managed PostgreSQL URL with the `postgresql+asyncpg://` driver. The application must read `DATABASE_URL`, create one async engine per process, and run schema migrations before serving traffic. SQLite remains supported for tests and offline demo runs; PostgreSQL is the pilot deployment target.

The migration work must include:

- SQLAlchemy async engine/session lifecycle and explicit transaction boundaries.
- Alembic migrations for `records` plus worker/kind indexes.
- A disposable PostgreSQL service in CI.
- A documented local PostgreSQL command or Docker Compose profile.
- Contract tests running against SQLite and PostgreSQL for auth, assignment isolation, confirmation gates, and connector receipts.

This is a separate implementation phase from the initial router split. No endpoint behavior changes are allowed during the database migration.
