# Issue #39 — SQLite to PostgreSQL pilot migration

Status: implementation plan

## Goal

Move the pilot deployment from the single-process SQLite demo to managed PostgreSQL without changing the worker authorization, confirmation gates, or simulation-only connector contract.

## Migration shape

```text
FastAPI request
    -> async SQLAlchemy session
    -> explicit transaction
    -> PostgreSQL tables + indexes
    -> response
```

SQLite remains the default for local tests and the offline demo. PostgreSQL is enabled with `DATABASE_URL=postgresql+asyncpg://...`.

## Required work

1. Introduce SQLAlchemy 2 async engine/session lifecycle with one engine per process.
2. Define models for drafts, fields, edits, submissions, referrals, referral events, and sync jobs.
3. Add Alembic migrations with a schema version table and foreign keys.
4. Preserve unique idempotency keys and indexes for worker, patient, visit, recipient, and status lookups.
5. Run transactions with `BEGIN`/commit/rollback around submission and status transitions.
6. Add a disposable PostgreSQL service to CI and run the contract suite against SQLite and PostgreSQL.
7. Document local setup with Docker Compose or an equivalent one-command database.
8. Add a dry-run migration/import path for existing demo SQLite data; never mutate the source file in place.

## Safety gates

- No endpoint behavior changes during the storage migration.
- Assignment isolation and bearer-token checks must pass on both databases.
- Submission confirmation gates must remain database-enforced.
- Simulation receipts remain explicitly labeled `SIMULATION ONLY`.
- Rollback path: keep SQLite demo mode available until the pilot deployment passes the dual-backend contract suite.

## Not in scope

- Multi-region deployment, read replicas, sharding, or operational failover.
- Migrating the Android Room database; it remains device-local.
- Changing the public API or adding new worker roles.
