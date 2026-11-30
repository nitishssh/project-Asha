# ASHA Voice Copilot — Technical Requirements Document

**Product:** WisprFlow ASHA Worker MVP  
**Version:** 0.1  
**Status:** Implementation baseline  
**Date:** 29 November 2026

## 1. Product scope

ASHA Voice Copilot is a voice-first work assistant for Accredited Social Health Activists (ASHAs). It helps an ASHA review assigned work, open the correct synthetic patient record, capture permitted observations in Malayalam mixed with English medical terms, verify structured drafts, create follow-up/referral actions, and reconcile the day.

The MVP is ASHA-worker-only. ANM, CHO, supervisor, public patient, hospital receptionist, and administrator workflows are not product surfaces. Referral acknowledgement is represented only as a clearly labeled simulated connector state so the end-to-end demo can be shown without claiming a live integration.

### MVP goals

- Demonstrate one believable workday for a rural or urban ASHA.
- Support two programme paths: maternal/newborn and hypertension/diabetes follow-up.
- Make voice capture faster than manual note construction while preserving worker review.
- Make uncertainty, missing fields, offline state, and simulated sync visible.

### Non-goals

- Diagnosis, prescription, medication changes, or autonomous clinical decisions.
- Real patient data, real government writes, or assumed SHAILI/eHealth/ABDM APIs.
- Passive listening, always-on recording, automated patient outreach, or WhatsApp transfer.
- ANM inbox, supervisor dashboard, or multi-role administration in this MVP.

## 2. Safety and product principles

1. **Speak once, verify once:** the assistant creates a draft; the ASHA confirms critical fields.
2. **The worker remains responsible for observations:** the system does not infer a diagnosis from measurements.
3. **No silent writes:** finalizing a visit, preparing a referral, and queuing an external action require explicit confirmation.
4. **Identity before documentation:** the worker must confirm at least two available identifiers before recording a visit.
5. **No guessing:** missing or ambiguous values remain `not_captured` or `needs_confirmation`.
6. **Simulation honesty:** every connector result, receipt, and export is labeled `SIMULATION ONLY`.
7. **Emergency care wins:** the app must not delay local emergency escalation for transcription or synchronization.

## 3. Target user and primary flow

```text
Open app
  → choose synthetic ASHA persona
  → view cached day plan
  → select assigned patient
  → confirm identity
  → choose maternal/newborn or NCD checklist
  → push-to-talk short observation
  → review extracted fields and uncertainty
  → correct / mark not captured
  → save local draft
  → optionally prepare follow-up or referral
  → explicitly confirm simulated action
  → view receipt / pending / failed state
  → reconcile day summary
```

The primary voice action for the current patient must be reachable within two taps from the patient detail screen. Typed entry is always available as a fallback.

## 4. High-level architecture

```text
┌──────────────────────────────────────────────┐
│ Android ASHA client                          │
│ Compose UI · AudioRecord · TTS · Room/queue  │
└───────────────┬──────────────────────────────┘
                │ HTTPS JSON / multipart audio
                ▼
┌──────────────────────────────────────────────┐
│ FastAPI backend                               │
│ auth boundary · extraction · validation       │
│ deterministic workflow rules · mock adapter  │
└───────┬───────────────────────┬──────────────┘
        │                       │
        ▼                       ▼
 ASR provider              Claude extraction
 backend-only              backend-only, constrained JSON

Android local state: synthetic assignments, drafts, action queue, receipts, audit events
```

The deterministic workflow engine owns statuses, required fields, identity gates, and connector permissions. ASR and extraction providers may suggest text and fields but cannot finalize a visit or change workflow state.

### Stack decisions

| Layer | WisprFlow MVP choice |
|---|---|
| Worker app | Native Android with Kotlin, Jetpack Compose, ViewModel and coroutines. Keep the browser prototype available for local workflow testing. |
| API | Python, FastAPI and Pydantic. Use REST and OpenAPI with a single deployable service. Keep authentication, assignments, extraction and simulated sync in separate modules. |
| Authentication | Email/password and short-lived JWT bearer access tokens. Only `asha_worker` exists. Check assignment ownership on every patient-linked operation. Use a maintained JWT library and an environment-provided signing key for shared demos. |
| Server storage | SQLite on a persistent volume for the single-instance demo. Store confirmations and sync receipts transactionally. Revisit PostgreSQL when multiple API instances or sustained concurrent writes are required. |
| Device storage and sync | Room for cached assignments and drafts. Use SQLCipher with a random database passphrase wrapped by an Android Keystore key for encrypted storage. WorkManager retries explicitly confirmed actions when connectivity returns, reusing the same opaque idempotency key. |
| Voice capture | Android AudioRecord with short push-to-talk WAV uploads. Use a provider-neutral backend transcriber interface configurable for Indian language codes (`as-IN`, `bn-IN`, `gu-IN`, `hi-IN`, `kn-IN`, `ml-IN`, `mr-IN`, `or-IN`, `pa-IN`, `ta-IN`, `te-IN`, `ur-IN`) plus English for code-mixed medical terms. Google Cloud Speech-to-Text remains the release adapter for the current demo; evaluate self-hosted Whisper/faster-whisper next. Keep typed entry available throughout. Do not depend on a Wispr Flow SDK/API. |
| Extraction and review | Start with deterministic synthetic fixtures and manual corrections. Add backend-only Claude extraction behind a provider interface and validate output against programme schemas. Android TextToSpeech is optional alongside visual review. |
| Demo operations | One FastAPI instance with HTTPS for shared access. Keep provider credentials on the server. Use FastAPI integration tests and Android emulator checks for review, offline drafts, and retries. |

**Build order.** First make the existing JWT and worker-assignment checks consistent and persist the typed workflow in SQLite. Next connect the Android client and verify cached assignments, draft recovery, and explicit confirmation. Then run the speech benchmark and enable voice if it meets the PRD gate and preserves critical measurements in the review flow.

The WisprFlow name identifies the MVP, not a required vendor integration. The product uses a provider-neutral transcriber boundary: Google Speech-to-Text is the current release adapter, with typed and simulation fallbacks; self-hosted Whisper/faster-whisper is the next provider to benchmark and add. The demo must not depend on a Wispr Flow SDK or API. In the current repository, the browser client, FastAPI service, and demo JWT flow exist. Android, durable storage, and provider-backed voice are target components. The JWT choice supersedes older unauthenticated hackathon notes in the PRD.

## 5. Functional requirements

| ID | Requirement | Acceptance criterion |
|---|---|---|
| ASHA-01 | Demo persona selection | Worker can select rural or urban synthetic persona; demo state is visible |
| ASHA-02 | Day plan | Assigned visits show programme, due date, priority rationale, and last-sync time |
| ASHA-03 | Patient identity | Patient detail shows at least two identifiers and blocks visit capture until confirmation |
| ASHA-04 | Push-to-talk | Recording starts and stops only from explicit user action; no ambient recording |
| ASHA-05 | Mixed-language capture | Short Malayalam-English utterance produces a reviewable draft or typed fallback |
| ASHA-06 | Maternal/newborn checklist | Supports approved MVP fields such as visit type, weight, feeding, danger-sign observations, and next action |
| ASHA-07 | NCD checklist | Supports follow-up activity, BP value/unit, prescribed follow-up, facility visit, and next action without interpreting a diagnosis |
| ASHA-08 | Critical-field review | Weight, BP, dates, names, units, and patient identity require confirmation when captured or uncertain |
| ASHA-09 | Missing fields | Required missing fields are displayed and can be marked `not_assessed` only where permitted |
| ASHA-10 | Follow-up | Worker can create owner, due date, status, contact attempt, outcome, and source plan |
| ASHA-11 | Referral draft | Worker can prepare a reviewed referral summary; no connector action occurs without confirmation |
| ASHA-12 | Offline draft | Cached assignments and manual drafts remain usable without network; sync state is explicit |
| ASHA-13 | Simulation adapter | Connector returns pending, success, or failed simulation receipts; never claims government submission |
| ASHA-14 | Day summary | Shows completed, deferred, incomplete, pending referral, failed sync, and queued actions |

## 6. Programme schemas

### Shared visit envelope

```json
{
  "visit_id": "synthetic-visit-001",
  "patient_reference": "SYN-2048",
  "programme": "newborn",
  "checklist_version": "2026-demo-1",
  "identity_confirmed": true,
  "observations": [],
  "follow_up": null,
  "referral": null,
  "status": "draft",
  "provenance": "voice | typed | cached_assignment",
  "updated_at": "2026-11-29T10:00:00Z"
}
```

### Maternal/newborn fields

- visit type and scheduled day
- weight and unit
- feeding observation
- temperature if recorded by the worker/authorized person
- checklist observations and explicit not-assessed values
- red-flag checklist result from the approved demo protocol
- next visit date and follow-up owner

### NCD follow-up fields

- condition/programme context: hypertension or diabetes
- BP reading and unit, if taken by an authorized person
- prescribed follow-up activity
- facility visit completed or not completed
- medicine-taking observation, without recommending changes
- next action, due date, and escalation/referral note

The system stores observations and provenance; it does not convert a reading into a diagnosis or treatment recommendation.

## 7. Core state machines

### Visit draft

```text
assigned → identity_pending → identity_confirmed
                              → draft
                              → needs_review
                              → confirmed
                              → queued
                              → synced | sync_failed
```

The worker can return a draft from `needs_review` to editing. `queued` means local queueing only; it is not an external submission.

### Referral

```text
not_created → draft → worker_confirmed → simulation_pending
                                       → simulation_delivered
                                       → simulation_failed
```

`simulation_delivered` is not `acknowledged`, `accepted`, or `resolved`.

## 8. API requirements

Base path: `/api/v1`. All API responses include `schema_version` and simulation metadata where relevant.

### Authentication: JWT only

The MVP uses stateless JWT bearer authentication only. There is no OAuth, Google login, cookie session, or server-side session store.

- `POST /auth/login` accepts an email and password and returns an access token.
- Tokens use HS256 for the local MVP, include `sub`, `email`, `role`, `persona`, `iss`, `iat`, and `exp`, and expire after 30 minutes by default.
- The signing secret is supplied through `JWT_SECRET`; the development fallback must never be used outside local demo mode.
- All worker endpoints require `Authorization: Bearer <token>`.
- `GET /auth/me` returns the authenticated synthetic ASHA worker.
- Failed login and invalid/expired tokens return `401` without revealing which credential was incorrect.
- Refresh tokens are intentionally out of scope. The client returns to login after expiry.

#### MVP role

The only supported role is `asha_worker`. Rural and urban are personas, not authorization roles.

| Scope | Permitted action |
|---|---|
| `profile:read` | Read the authenticated worker profile |
| `day_plan:read` | Read the worker's assigned day plan and statuses |
| `patient:read_assigned` | Read minimum context for assigned synthetic patients |
| `visit:draft` | Create/update a visit draft and request extraction |
| `visit:confirm` | Confirm a reviewed visit draft |
| `follow_up:create` | Create a follow-up task for an assigned patient |
| `referral:create` | Prepare and explicitly confirm a referral draft |
| `sync:read` | View the worker's local/simulation sync queue |
| `sync:retry` | Retry the worker's failed queued actions |

Every patient and visit query must be constrained by the authenticated worker's assignment. A valid JWT alone must never grant arbitrary patient lookup.

#### Explicitly excluded roles

`anm`, `cho`, `supervisor`, `programme_admin`, `doctor`, and `system_admin` are not implemented in the MVP. Their future scopes must not be approximated by giving `asha_worker` broader access.

Demo accounts are synthetic only: `asha.rural@example.demo` / `demo-rural-123` and `asha.urban@example.demo` / `demo-urban-123`.

### `GET /day-plan`

Returns the synthetic worker's assigned visits, programme, due state, priority rationale, and `last_synced_at`.

### `GET /patients/{patient_reference}`

Returns only the synthetic patient's minimum assigned-work context. Patient detail must not be accessible by arbitrary search in the MVP.

### `POST /extract`

Accepts either a text fallback or short audio upload plus programme, checklist version, patient reference, and current field context. Returns constrained structured fields, original utterance excerpt, missing required fields, and `needs_confirmation`.

The backend must validate model output against the programme schema. Invalid JSON or unsupported fields produce an extraction error and leave the local draft unchanged.

### `POST /visits/{visit_id}/draft`

Saves a reviewed local/server draft with an idempotency key. This is not an external write.

### `POST /visits/{visit_id}/confirm`

Requires explicit confirmation of identity and all critical fields. It transitions the visit to `confirmed` and returns a receipt.

### `POST /referrals/{referral_id}/simulate-send`

Requires worker confirmation and returns a simulation-only delivery result. It must be safe to retry with the same idempotency key.

### `GET /sync/queue` and `POST /sync/retry`

Expose queued, succeeded, and failed local actions. Retries must not duplicate a visit or referral.

## 9. Data and offline requirements

The Android client uses Room with SQLCipher or equivalent encrypted storage for the MVP implementation path. Store:

```text
worker_profile
assigned_patient
visit_draft
checklist_observation
follow_up_task
referral
sync_job
audit_event
```

Every action has a stable local ID, created/updated timestamps, provenance, checklist version, and idempotency key. Raw audio is not stored by default. Cached data must show age and be deletable on logout or demo reset.

Conflict policy: never silently overwrite a newer server version. Surface both timestamps and require worker reconciliation or discard.

## 10. Non-functional requirements

- **Voice interaction:** short utterances should return a reviewable draft within the MVP latency target of P50 ≤2.5 seconds and P95 ≤6 seconds when connected.
- **Offline:** day plan and manual draft entry remain usable with no network; offline ASR is not promised unless separately benchmarked.
- **Security:** API keys remain backend-only; TLS in connected environments; encrypted local queue; no real patient data.
- **Accessibility:** large controls, Malayalam labels where available, visible text read-back, high-contrast review states, and optional TTS.
- **Reliability:** app restart must preserve drafts and queue state; retries must be idempotent.
- **Auditability:** record worker action, patient reference, field edits, confirmation, connector result, and timestamps while minimizing raw speech retention.

## 11. Testing requirements

### Required automated tests

- schema validation for both programme paths
- missing required field handling
- ambiguous patient identity blocks confirmation
- BP/weight/date/unit values require review
- negation handling such as “no feeding difficulty”
- Malayalam-English code-switching fixtures
- wrong-patient and duplicate-name scenarios
- app restart with an unsynced draft
- sync timeout, retry, and duplicate retry
- failed simulation connector never becomes success
- explicit confirmation required before confirm/referral actions

### Demo acceptance scenario

1. ASHA selects a synthetic persona and sees today’s plan.
2. She opens a newborn visit and confirms identity.
3. She dictates a mixed-language observation.
4. The app displays the captured phrase and structured fields.
5. She corrects or confirms weight/feeding fields.
6. She creates a follow-up or referral draft.
7. She explicitly confirms it and sees a simulation-only receipt.
8. The evening summary shows the resulting status and any pending/failed action.

## 12. Delivery phases

1. **MVP demo:** synthetic day plan, two checklists, typed extraction, review/confirm, local draft state, simulated referral, day summary.
2. **Voice hardening:** backend ASR, Malayalam-English evaluation set, targeted re-asks, TTS read-back, critical numeric tests.
3. **Offline hardening:** encrypted Room queue, idempotent sync, conflict UI, restart recovery.
4. **Pilot readiness:** authorization, real workflow review, RBAC, retention policy, clinical checklist ownership, security review, and approved connector contracts.

No real patient data or live health-system integration is permitted before the pilot-readiness phase is complete.
