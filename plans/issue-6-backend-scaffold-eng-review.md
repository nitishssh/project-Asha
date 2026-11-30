# Engineering Review — Issue #6 Backend Scaffold

> **Status: historical.** This review was written against the earlier single-file backend.
> The line references below (`backend/main.py:90-321`, `backend/test_main.py`, `backend/test_auth.py`)
> no longer exist. Since then the routers have been split under `backend/routers/`, a missing
> `ASHA_JWT_SECRET` now gets a random per-process key, and CORS uses an allowlist. The async
> SQLAlchemy/PostgreSQL migration (R4) has not started and no database dependencies are installed yet.

Target: current branch diff, narrowed to the backend scaffold
Branch: `feature/voice-copilot-mvp`
Review basis: current backend code, scaffold plan, TRD/PRD requirements, and `pytest -q` runtime evidence.

## Accepted decisions

### R1: Align implementation with the scaffold plan

- Use package-safe imports and make `python -m uvicorn backend.main:app --port 8080` the supported root command.
- Split current endpoints into small routers without introducing a service layer yet.
- Initialize SQLite explicitly at startup.
- Replace stale hospital-receptionist tests with current ASHA API contract tests.

### R2: Safe-by-default configuration

- Require a strong `JWT_SECRET` outside an explicit local-demo mode.
- Configure CORS from an allowlist; do not use wildcard origins outside demo mode.
- Preserve JWT for this scaffold and document token revocation as pilot work.
- Scope draft updates by worker and kind, and test storage failures.

### R3: Full contract and safety test suite

- Test health, login, assignment isolation, extraction, draft creation, confirmation gates, referrals, NCD sync, and simulation outcomes.
- Use an isolated temporary database for tests.
- Add an exact-command startup smoke test.

### R4: Async database/PostgreSQL direction

- The user selected async database access or PostgreSQL now.
- This is a scope expansion beyond the current Issue #6 focused SQLite scaffold and must be designed before implementation.
- The migration plan must define the database driver, schema/migration tool, local developer setup, CI service, connection lifecycle, transaction semantics, and supported deployment target.

## Review findings

### Architecture

1. **[CRITICAL] (confidence: 10/10) `backend/main.py:16`** — `from auth import ...` breaks the documented repository-root import `backend.main:app`.
2. **[INFORMATIONAL] (confidence: 10/10) `backend/main.py:90-321`** — all API surfaces remain in one module despite the plan requiring router boundaries.
3. **[CRITICAL] (confidence: 10/10) `backend/test_main.py:9-23` and `backend/test_auth.py:13-46`** — tests target the retired hospital workflow and not the current ASHA API.
4. **[INFORMATIONAL] (confidence: 8/10) `backend/main.py:110-128`** — request-time schema creation makes readiness and test isolation implicit.

### Code quality and error paths

1. **[CRITICAL] (confidence: 9/10) `backend/auth.py:16`** — known fallback JWT secret permits forged tokens if configuration is omitted.
2. **[CRITICAL] (confidence: 8/10) `backend/main.py:91`** — wildcard CORS is too broad for a bearer-token worker API.
3. **[INFORMATIONAL] (confidence: 8/10) `backend/auth.py:78-95`** — role, persona, and scopes remain valid for the full token lifetime; revocation is not possible.
4. **[INFORMATIONAL] (confidence: 8/10) `backend/main.py:259-260`** — draft update does not repeat worker/kind ownership predicates.
5. **[INFORMATIONAL] (confidence: 10/10) `backend/main.py:115-128`** — database/path errors become opaque request-time 500s.

### Tests

1. **[CRITICAL] (confidence: 10/10) `backend/test_main.py:9-23` and `backend/test_auth.py:13-46`** — current suite has 7 collected tests, 4 failures, and no current API contract coverage.
2. **[CRITICAL] (confidence: 9/10) `backend/main.py:137-143`** — assignment isolation has no negative cross-persona test.
3. **[CRITICAL] (confidence: 9/10) `backend/main.py:230-254`** — identity and critical-field confirmation gates have no tests.
4. **[INFORMATIONAL] (confidence: 9/10) `backend/main.py:110`** — tests share the real SQLite path and will become order-dependent once current endpoint tests are added.
5. **[INFORMATIONAL] (confidence: 8/10) `plans/issue-6-backend-scaffold.md:18`** — planned startup/curl verification is absent.

### Performance and operations

1. **[INFORMATIONAL] (confidence: 9/10) `backend/main.py:115-128`** — every database operation repeats schema creation.
2. **[INFORMATIONAL] (confidence: 8/10) `backend/main.py:313-314`** — day summary loads every worker record into memory.
3. **[INFORMATIONAL] (confidence: 8/10) `backend/main.py:121-124`** — generic records table lacks query indexes and retention policy.
4. **[INFORMATIONAL] (confidence: 9/10) `backend/.env.example:14-15`** — `0.0.0.0` local bind plus wildcard CORS increases accidental LAN exposure.

## Required implementation sequence

```text
1. Choose and document the async/PostgreSQL deployment contract
   |
2. Make backend.main importable and initialize database lifecycle
   |
3. Split routers without changing endpoint behavior
   |
4. Enforce JWT/CORS/ownership safety defaults
   |
5. Replace stale tests with isolated contract and safety tests
   |
6. Run root startup smoke test, pytest, and API curl checks
```

## Test plan

| Area | Required proof |
|---|---|
| Startup | Fresh checkout starts with the documented command and `/api/v1/health` returns 200 |
| Auth | Valid login, invalid login, malformed/expired token, missing secret in non-demo mode |
| Assignment | Rural and urban workers cannot read or mutate each other’s patients/drafts |
| Extraction | Newborn weight, NCD BP, ambiguous/duplicate measurements, invalid payloads |
| Safety gates | Identity false, critical confirmation false, missing required fields, successful confirmation |
| Persistence | Temporary database isolation, startup schema, storage/lock failure behavior |
| Connectors | Pending, delivered, failed, and simulation-only labeling |
| Operations | CORS allowlist and exact root startup command |

## Outside voice

The plan is strongest when it treats the backend as a small, boring contract surface. The accepted PostgreSQL/async choice is the one exception: it may be right for the intended pilot, but it is not a safe implementation detail to leave implicit. The next plan revision should specify the migration and local developer path before code is written.

## GSTACK REVIEW REPORT

| Runs | Status | Findings |
|---|---|---|
| Architecture | COMPLETE | Root import mismatch, missing router boundaries, stale test contract, implicit DB initialization |
| Code quality | COMPLETE | Unsafe JWT/CORS defaults, token lifetime limits, ownership predicate, storage errors |
| Tests | COMPLETE | 4/7 existing tests fail; safety, isolation, and startup coverage missing |
| Performance | COMPLETE | User selected async/PostgreSQL direction; migration contract required before implementation |
| Outside voice | COMPLETE | PostgreSQL/async is the only scope expansion requiring a plan revision |

VERDICT: CODEX — revise the implementation plan to define the async/PostgreSQL contract, then implement the accepted architecture, safety defaults, and full test suite. Do not start coding against an unspecified database migration.

NO UNRESOLVED DECISIONS
