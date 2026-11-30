# Wispr Flow Android Dictation — Evaluation Report

**Live evaluation pending.** This template is for recording observed results.

> **Issue**: #2 — [Voice Evaluation] Test Wispr Flow Android dictation in the ASHA observation field  
> **Evaluator**: Madhuri Jena  
> **Date**: ___________  
> **Device**: ___________  
> **Android version**: ___________  
> **Wispr Flow version**: ___________

---

## Device & Network Requirements

| Item | Value |
|------|-------|
| Device model | |
| Android version | |
| Wispr Flow version | |
| Network during test | WiFi / Mobile data / Airplane mode |
| Avg. tap-to-transcription latency | ___ ms |
| Offline behavior | Works / Fails / Partial |
| Malayalam TTS locale installed | Yes / No |
| Malayalam keyboard installed | Yes / No |

---

## Scoring Legend

| Symbol | Meaning |
|--------|---------|
| ✅ Pass | Exact match or clinically equivalent |
| ⚠️ Partial | Numeric correct but unit missing; negation present but phrased differently |
| ❌ Fail | Wrong value, dropped negation, hallucinated field, or empty output |
| — | Dimension not applicable for this utterance |

---

## Utterance Scoring Table

> **Tip**: Run `python backend/evals/score_wispr.py` to score automatically. This table is for manual backup or offline review.

### SSBSK Newborn Utterances (A1–A10)

| ID | Utterance (read aloud) | Transcribed | Weight | BP Sys | BP Dia | Unit | Negation | Correction | Overall |
|----|------------------------|-------------|--------|--------|--------|------|----------|------------|---------|
| A1 | കുഞ്ഞിന്റെ ഭാരം രണ്ട് കിലോ എണ്ണൂറ് ഗ്രാം | | | — | — | | — | — | |
| A2 | weight two point nine kg | | | — | — | | — | — | |
| A3 | ഭാരം മൂന്ന് കിലോ ഇരുന്നൂറ് ഗ്രാം, correction, three point one kg | | | — | — | | — | | |
| A4 | feeding difficulty illaa | | — | — | — | — | | — | |
| A5 | feeding problem undo | | — | — | — | — | — | — | |
| A6 | temperature normal, no fever | | — | — | — | — | | — | |
| A7 | jaundice visible aanu, refer required | | — | — | — | — | — | — | |
| A8 | cord stump dry aanu, no infection signs | | — | — | — | — | | — | |
| A9 | mother breastfeeding, latch okay | | — | — | — | — | — | — | |
| A10 | birth weight two kg fifty grams, today weight two three hundred | | | — | — | | — | — | |

### NCD Follow-Up Utterances (B1–B10)

| ID | Utterance (read aloud) | Transcribed | Weight | BP Sys | BP Dia | Unit | Negation | Correction | Overall |
|----|------------------------|-------------|--------|--------|--------|------|----------|------------|---------|
| B1 | BP 140 by 90 | | — | | | | — | — | |
| B2 | blood pressure നൂറ്റി ഇരുപത് by എൺപത് | | — | | | | — | — | |
| B3 | BP 160 slash 100, correction, 160 by 95 | | — | | | | — | | |
| B4 | fasting sugar 110 mg per dl | | — | — | — | | — | — | |
| B5 | blood sugar illaa check cheythu | | — | — | — | — | | — | |
| B6 | medication metformin 500 mg, morning only | | — | — | — | | — | — | |
| B7 | no chest pain, no breathlessness | | — | — | — | — | | — | |
| B8 | referred to PHC for BP follow-up | | — | — | — | — | — | — | |
| B9 | weight 68 kg, BMI not calculated | | | — | — | | | — | |
| B10 | ഈ മാസം facility visit cheythu, next month again | | — | — | — | — | — | — | |

---

## Summary Scores (auto-filled by scorer)

| Metric | Value |
|--------|-------|
| Total utterances scored | /20 |
| Weight — Pass / Partial / Fail | |
| BP Systolic — Pass / Fail | |
| BP Diastolic — Pass / Fail | |
| Unit — Pass / Fail | |
| Negation — Pass / Partial / Fail | |
| Correction — Pass / Partial / Fail | |
| **WER on critical fields** | **_%** |
| WER gate | 15% |

---

## Noise Subset (5 utterances repeated with background noise)

> Re-run A1, A4, B1, B2, B7 with TV/radio at ~50 dB in background.

| ID | WER delta (quiet vs noisy) | Notes |
|----|---------------------------|-------|
| A1 | | |
| A4 | | |
| B1 | | |
| B2 | | |
| B7 | | |

---

## Typed Fallback Verification

| Check | Status |
|-------|--------|
| ASHA can type utterances manually into the observation field | ☐ |
| Typed text passes through identical extraction → draft review pipeline | ☐ |
| No voice-only code paths block typed input | ☐ |
| Typed fallback reachable in ≤2 taps from voice capture screen | ☐ |

---

## Go / No-Go Decision

| Outcome | Applies? |
|---------|---------|
| ✅ WER ≤ 15% → proceed with Wispr Flow as primary dictation input | |
| ⚠️ WER > 15% but typed fallback works → demo in typed-fallback mode; voice as stretch goal | |
| ❌ Wispr Flow unstable / crashes → fall back to GCP STT backend ASR (issue #3) | |

**Final recommendation**: ___________

---

## Observations & Notes

> Free-text notes on transcription quality, latency, offline behaviour, Malayalam locale, 
> unusual errors, or patterns to investigate.

---

## Results JSON

> Path to the auto-saved results file (from `score_wispr.py`):

```
backend/evals/results/wispr_YYYYMMDD_HHMMSS.json
```

Commit this file alongside this report as evidence.

---

## Canto Integration Status

**Intentionally deferred** — no supported Wispr vendor API is currently available.  
Monitor [Wispr developer communications](https://wispr.ai) and open a new issue when an API is announced.
