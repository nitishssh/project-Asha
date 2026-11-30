# ASHA Voice Copilot Design System

## Product posture

ASHA Voice Copilot is a calm field instrument for community health workers. The memorable promise is: **tap, speak, review, trust what was saved**.

The interface is voice-first without being voice-only. Every model or speech result is visible, editable, and confirmable. Never imply that a draft was submitted when it is only transcribed, extracted, queued offline, or awaiting confirmation.

## Information hierarchy

Every visit follows this order:

```text
Patient identity + visit status
        ↓
Primary voice action
        ↓
Listening / processing feedback
        ↓
Transcript and extracted fields
        ↓
Evidence, correction, confirmation
        ↓
Saved / offline receipt
        ↓
Secondary controls and diagnostics
```

The identity header remains compact and visible. Language selection, typed fallback, diagnostics, and sample utterances are secondary controls.

## Visual language

- Use a real, highly readable sans-serif with Malayalam coverage. Do not use a system font as the primary design choice.
- Workspace background: warm near-white with a subtle green tint.
- Voice workspace: deep green-blue, used only for the active capture surface.
- Accent: mint green, reserved for the primary voice action and active recording feedback.
- Semantic colors: amber for needs review, red for safety/error, emerald for confirmed, slate for inactive.
- Use 16–24px radii. Avoid making every element pill-shaped.
- Cards must earn their existence by representing a distinct interaction or state.
- Decorative gradients and rings are allowed only when they communicate the active voice state.

## Voice capture states

| State | User-facing treatment | Primary action |
|---|---|---|
| Locked | Identity header explains what is missing | Confirm identifiers |
| Ready | “Tap to speak” and idle mic | Start recording |
| Listening | Mint active button, elapsed timer, visible level/progress feedback | Stop recording |
| Processing | “Transcribing…” then “Extracting…” with no ambiguous idle state | Wait or cancel |
| Transcribed | Heard text is visible and editable | Review or retry |
| Needs review | Extracted values show evidence and uncertainty | Edit or confirm |
| Error | Plain-language cause and recovery | Retry or type |
| Offline | Local-save explanation and sync status | Use typed/manual fallback |
| Saved | Receipt says saved locally, queued, or synced | Continue next visit |

Recording uses tap-to-toggle by default: tap once to start, tap again to stop. The active control is always labeled “Stop recording,” shows elapsed time, and automatically stops at the configured limit.

## Review language

Use these distinctions consistently:

- **Heard:** speech-to-text output
- **Extracted:** structured field proposed by the model or rules
- **Edited:** value changed by the worker
- **Confirmed:** worker explicitly accepted the value
- **Not captured:** the note did not provide the field
- **Queued offline:** saved locally but not yet synced

Avoid demo-facing copy such as “Judge Quick-Test Sample Utterances” in the worker flow.

## Responsive and accessibility contract

- Phone: one-column flow; voice action stays near the thumb and review follows capture.
- Tablet: identity/context and review may use two columns when width allows.
- All interactive targets are at least 44px.
- Visible labels must remain available when a field contains text; placeholders are not labels.
- Keyboard order follows the information hierarchy.
- Use live regions for listening, processing, errors, and saved/sync status.
- All meaning conveyed by audio or color must also be visible as text or shape.
- Text contrast target is at least 4.5:1.
- Reduced-motion mode removes pulses and transitions but preserves state labels and progress.
- Malayalam and long patient names must wrap without clipping or horizontal scrolling.

## Implementation tasks

- [ ] Add explicit capture state model and state-specific copy to `pwa/src/components/VisitFlow.tsx`.
- [ ] Replace system-font fallback with a selected Malayalam-capable font and CSS tokens.
- [ ] Move diagnostics and sample utterances behind secondary controls.
- [ ] Add visible evidence/status labels for heard, extracted, edited, confirmed, and queued offline values.
- [ ] Add live-region and reduced-motion behavior, then run keyboard and mobile viewport checks.
- [ ] Bring `android/app/src/main/java/com/asha/voicecopilot/review/DraftReviewActivity.kt` into visual parity with the PWA voice/review states.
