# Wispr Flow Evaluation — README

This directory contains the evaluation scaffold for **Issue #2** of the ASHA Voice Copilot project:
benchmarking Wispr Flow Android dictation against 20 synthetic Malayalam-English clinical utterances.

---

## Files

| File | Purpose |
|------|---------|
| `utterances.json` | 20 test utterances with expected fields and scoring tokens |
| `score_wispr.py` | Interactive CLI scorer — run while dictating through Wispr Flow |
| `wispr_flow_eval.md` | Scoring report template — fill in and commit as evidence |
| `results/` | Auto-saved JSON result files (created by scorer) |

---

## Prerequisites

Python 3.10+ (no extra dependencies — uses stdlib only).

```powershell
# From the repo root
python --version   # must be 3.10+
```

---

## Step 1 — Verify the fixture (dry run)

Before the live evaluation, verify the scorer and fixture are consistent:

```powershell
python backend/evals/score_wispr.py --dry-run
```

Expected output: **✅ DRY-RUN PASSED** with 0% WER.
If it fails, the fixture or scorer has a bug — fix before the live eval.

---

## Step 2 — Set up Wispr Flow on Android

1. Install **Wispr Flow** from the Play Store on a mid-range Android device (Redmi, Samsung A-series, etc.)
2. Enable the **Flow Bubble** (floating dictation button)
3. Grant microphone permission
4. Ensure the device language includes **Malayalam** (or whichever regional language you're testing)
5. Open any text field (Google Keep, the ASHA app observation field, or any `EditText`)

---

## Step 3 — Run the live evaluation

```powershell
python backend/evals/score_wispr.py
```

For each of the 20 utterances, the scorer will:
1. Display the utterance to read aloud
2. Wait for you to paste the Wispr Flow transcription
3. Auto-score the 5 dimensions
4. Show pass/fail/partial per dimension

To resume an interrupted session from a specific utterance:

```powershell
python backend/evals/score_wispr.py --start-from B4
```

To test a single utterance:

```powershell
python backend/evals/score_wispr.py --id A1
```

---

## Step 4 — Noise subset

Repeat utterances **A1, A4, B1, B2, B7** with background noise (TV/radio at ~50 dB).
Note the WER delta in `wispr_flow_eval.md`.

---

## Step 5 — Typed fallback verification

Manually type the same utterances into the observation field and verify the full
extraction → draft review → submission pipeline works without any voice-only code paths.

---

## Step 6 — Commit results

```powershell
git add backend/evals/results/wispr_*.json backend/evals/wispr_flow_eval.md
git commit -m "eval: Wispr Flow dictation evaluation results (issue #2)"
gh issue comment 2 --body "Evaluation complete. Results: backend/evals/results/wispr_YYYYMMDD.json. Recommendation: GO/NO_GO."
```

---

## WER Gate

| Outcome | Action |
|---------|--------|
| WER ≤ 15% | ✅ Proceed with Wispr Flow as primary dictation input |
| WER > 15% but typed fallback works | ⚠️ Demo in typed-fallback mode; voice as stretch goal |
| Wispr Flow unstable / crashes | ❌ Fall back to GCP STT backend ASR (issue #3) |

---

## Note on Canto Integration

Wispr's Canto API is **intentionally deferred** — no supported vendor API is currently available.
When an API is announced, open a new issue to evaluate `POST /api/v1/extract` → Canto ASR.
