# TODOS

## T1 — Hackathon scope triage
What: Consider cutting P0-critical to 4 tasks (persona select, day plan, voice → draft review, TTS readback) if team is small or time is short.
Why: 8 P0-critical tasks on Android + backend + ASR pipeline in 24–48h is aggressive. The plan fallback review flagged this.
Pros: More polish on fewer flows, lower demo failure risk.
Cons: Referral flow and safety gates (critical differentiators) may not be shown.
Context: The P0-critical/P0-desirable split already allows triage. This TODO is for the team to make explicitly before hackathon start, not during.
Effort: human: S (planning), CC: N/A.
Priority: P1 (decide before hackathon day).
Depends on: Team size confirmation.

## T2 — Android-native vs PWA for hackathon
What: Evaluate building a React/PWA first for the hackathon demo (Android native for the pilot).
Why: PWA runs on any laptop/phone immediately; no APK sideload, no build tooling friction for judges.
Pros: Faster hackathon setup, universal access, easier for judges to interact with.
Cons: Offline cache (Room DB) not available in PWA; Android TTS API unavailable (use Web Speech API instead); pilot context is Android-native.
Context: The plan chose Android-native for stated reasons (structured forms, offline storage, clinical data privacy). This TODO is for teams where Android build capacity is a constraint.
Effort: human: M–L (new platform setup), CC: M.
Priority: P2 (revisit if Android build stalls on day 1).
Depends on: Team's Android capability assessment.

## T3 — Claude API extraction caching
What: Implement prompt caching for the system prompt + programme schema in the extraction service.
Why: The system prompt + schema is constant per visit session. Repeated extraction calls on the same session waste ~$0.003/call in input tokens.
Pros: Lower cost at pilot scale, reduced latency contribution.
Cons: Slight implementation complexity.
Effort: human: ~1h, CC: ~10min.
Priority: P2.

## T4 — Schema versioning for extraction output
What: Add `schema_version` field to the extraction JSON output from day 1.
Why: Changing field names (e.g., CBAC v2 adds new fields) will break historical record comparison without versioning.
Pros: Forward compatibility for form schema evolution.
Effort: human: ~30min, CC: ~5min.
Priority: P1 (implement on first commit).

## T5 — SQLite → PostgreSQL migration
What: Plan the backend database migration from SQLite (hackathon) to PostgreSQL (pilot).
Why: SQLite has concurrency and scale limits unacceptable for a multi-ASHA pilot.
Effort: human: ~1 day, CC: ~30min.
Priority: P1 (before pilot begins).

## T6 — Supervisor aggregate view
What: Implement aggregate performance view for supervisor role (P1 in functional requirements).
Why: Provides programmatic visibility into documentation gaps and unresolved tasks across the ASHA cluster.
Effort: human: ~1 day, CC: ~20min.
Priority: P1 (pilot prerequisite). Marked TASTE at autoplan gate — include after hackathon validation.

## T7 — PWA web demo alongside Android (deferred E4)
What: Build a PWA alongside the Android app for accessibility.
Why: Judges can access the demo without APK installation.
Effort: human: M / CC: ~1h.
Priority: P2.

## T8 — Gemini Live streaming API (deferred E5)
What: Evaluate Gemini Live for real-time streaming voice (vs push-to-talk batch).
Why: Better UX for continuous observation documentation.
Risk: HIGH — different ASR architecture, requires validation for Malayalam.
Effort: human: L / CC: ~2h.
Priority: P2 (after offline/quality baseline established).

## T9 — Self-hosted Whisper/faster-whisper adapter
What: Add a provider implementation behind the existing backend transcriber boundary and benchmark it against Google Speech-to-Text on the Malayalam–English fixture set.
Why: Keep the product independent of Wispr Flow API availability, reduce vendor lock-in, and create a path toward privacy and cost control.
Acceptance: Same transcript contract, timeout/error mapping, typed fallback preserved, WER gate measured, and no client-side provider credentials.
Priority: P1 after the current demo ship.
Depends on: Current ASR contract tests and benchmark fixtures.
