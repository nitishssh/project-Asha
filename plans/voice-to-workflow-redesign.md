# Voice-to-workflow redesign

## Goal

Make the Android app and PWA deliver the same trustworthy voice-first flow:
identity gate → tap to record → live recording state → transcribe → extract → review evidence → confirm → saved/queued receipt.

## Premises to validate

1. The primary failure is not the dark theme; it is that Android presents a demo loader where workers expect voice capture.
2. Speech capture must work with an India language, including Malayalam, while the product remains provider-neutral.
3. No model output is saved or submitted without explicit worker confirmation.
4. Android and PWA should share the same state vocabulary and review language, even if their rendering technology differs.

## Existing leverage

- PWA capture and extraction flow: `pwa/src/components/VisitFlow.tsx` and `pwa/src/lib/backendClient.ts`.
- Backend transcription/extraction: `backend/routers/voice.py`, `backend/routers/extraction.py`, and provider adapters.
- Android review state machine: `android/app/src/main/java/com/asha/voicecopilot/review/MeasurementReadback.kt` and `DraftReviewController.kt`.
- Android visual shell: `android/app/src/main/java/com/asha/voicecopilot/review/DraftReviewActivity.kt`.
- Agreed visual system: `DESIGN.md`.

## Proposed implementation

1. Normalize capture states and copy across PWA and Android: locked, ready, listening, processing, transcribed, needs review, error, offline, saved.
2. Add Android microphone capture using the platform speech recognizer first, with explicit permission/error states and typed fallback. Keep server transcription as the provider-neutral upgrade path.
3. Make the primary Android action honest and stateful: `Tap to speak`, `Stop recording`, `Transcribing…`, `Extracting…`, then `Review fields`.
4. Align Android review rows with evidence labels and compact edit controls.
5. Fix Android system/navigation bar colors and responsive spacing.
6. Keep sample visits as secondary demo controls, never as the primary voice action.
7. Add tests for state transitions, permission denial, empty transcript, transcription failure, extraction failure, offline queueing, and explicit confirmation.

## Non-goals

- Replacing the existing backend provider adapters.
- Claiming clinical submission or government integration.
- Adding a new speech vendor before the platform flow is correct.

## Acceptance criteria

- A fresh Android launch clearly shows `Tap to speak`.
- Starting capture visibly changes to `Stop recording` with elapsed time.
- Stopping capture shows `Transcribing…` and then a visible transcript or actionable error.
- Extracted fields show evidence and remain editable before confirmation.
- Confirming produces a saved/queued receipt; no unconfirmed draft is reported as submitted.
- Android and PWA use the same state labels and dark voice-first visual hierarchy.

## Review notes

This plan is intentionally staged. The first implementation slice is Android capture state and truthful primary action, followed by review parity and polish.
