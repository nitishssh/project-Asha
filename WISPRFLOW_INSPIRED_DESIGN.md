# Asha Voice interaction design

This is an original adaptation of public Wispr Flow product patterns, not a copy of Wispr's private design files, code, or assets.

## Product pattern

Wispr Flow's public product pages emphasize a single action: speak naturally and get usable text back. Asha keeps that simplicity but adds the safety steps required for field records.

```text
context → one voice action → clear state → visible result → worker confirmation
```

## Asha translation

- Minimal chrome: show Asha, current language, and visit context only.
- Primary action: one large `Tap to speak` control. On capture it becomes `Stop recording`.
- State feedback: use plain labels (`Listening`, `Transcribing`, `Needs review`, `Saved offline`) rather than decorative animation alone.
- Result first: show the heard transcript before extracted fields.
- Safety: extracted values are proposals until the worker explicitly confirms them.
- Secondary actions: sample visits, silent mode, diagnostics, and language settings stay visually subordinate.
- Accessibility: keep text labels, large touch targets, contrast, and typed fallback available in every voice state.

## Visual tokens

- Canvas: `#07161F`
- Elevated surface: `#112B35`
- Accent: `#8FD1C2`
- Recording/error: `#D0756A`
- Primary text: `#F7FAF9`
- Secondary text: `#A6B9C0`
- Radius: 16–24dp
- Primary target: at least 56dp high
- Secondary target: at least 44dp high

## States

| State | Primary label | Supporting copy |
| --- | --- | --- |
| Ready | Tap to speak | Speak naturally; Asha will structure the visit. |
| Listening | Stop recording | Listening in Malayalam / selected language |
| Processing | Transcribing… | Keep this screen open |
| Transcribed | Review transcript | Heard text is editable |
| Needs review | Review fields | Extracted values show evidence |
| Saved | Visit saved | Saved locally or synced |
| Error | Try voice again | State the cause and offer typed fallback |
