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

Expected output is **DRY-RUN PASSED** with 0% critical-field error and an inconclusive live recommendation.

---

## Step 2 — Set up Wispr Flow on Android

1. Install **Wispr Flow** from the Play Store on a mid-range Android device (Redmi, Samsung A-series, etc.)
2. Enable the **Flow Bubble** (floating dictation button)
3. Grant microphone permission
4. Ensure the device language includes **Malayalam** (or whichever regional language you're testing)
5. Open the ASHA visit observation field and compare the draft before confirming

---

## Step 3 — Run the live evaluation

```powershell
python backend/evals/score_wispr.py
```

For each of the 20 utterances, the scorer will:
1. Display the utterance to read aloud
2. Wait for you to paste the Wispr Flow transcription
3. Score weight, systolic BP, diastolic BP, units, negation, and corrections where applicable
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
Note the critical-field error rate delta in `wispr_flow_eval.md`.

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

## Critical-field error gate

| Outcome | Action |
|---------|--------|
| Critical-field error ≤ 15% | ✅ Proceed with Wispr Flow as primary dictation input |
| Critical-field error > 15% but typed fallback works | ⚠️ Demo in typed-fallback mode; voice as stretch goal |
| Wispr Flow unstable / crashes | ❌ Fall back to GCP STT backend ASR (issue #3) |

---

Partial checks count as half an error. The scorer preserves the JSON key `wer_percent` for compatibility. Dry runs, single-utterance checks, and interrupted runs yield an inconclusive recommendation. For an interrupted device evaluation, combine the transcripts for all 20 prompts before using the report to make a decision.

## Note on Canto Integration

Wispr's Canto API is **intentionally deferred** — no supported vendor API is currently available.
When an API is announced, open a new issue to evaluate `POST /api/v1/extract` → Canto ASR.


---

## Issue #3 — GCP STT vs Whisper ASR Benchmark

Benchmarks Google Cloud Speech-to-Text (`ml-IN` + `en-IN` alternative) and Whisper (`ml`) on 20 synthetic Malayalam-English clinical utterances (`5` names, `5` measurements, `5` medical terms, `5` code-switch phrases) using the PRD audio contract (`LINEAR16`, `16000 Hz`, `1` channel WAV).

### Files

| File | Purpose |
|------|---------|
| `asr_utterances.json` | 20 synthetic Malayalam-English utterances across 4 categories |
| `benchmark_asr.py` | CLI benchmark runner for GCP STT and Whisper with 15% WER gate |
| `asr_benchmark_eval.md` | Scoring report template for Issue #3 |
| `text_norm.py` | Shared Unicode NFC + mixed-script normalizer |

### Dry-Run Verification

```powershell
python backend/evals/benchmark_asr.py --dry-run
```

### Live Benchmark Run

Install the backend dependencies with `python -m pip install -r backend/requirements.txt`.

Place 20 recorded WAV files (`N1.wav`..`C5.wav`, 16-bit PCM `LINEAR16`, `16000 Hz`, mono) in a directory outside the Git checkout. Configure Google Application Default Credentials and `OPENAI_API_KEY` for the two-engine comparison. For local Whisper, install `openai-whisper` and FFmpeg and add `--whisper-backend local --whisper-model small`.

```powershell
python backend/evals/benchmark_asr.py --audio-dir <recordings-directory>
```

If **both** GCP STT and Whisper exceed `15%` WER, the gate outputs `TYPED_FALLBACK` per the PRD go/no-go decision.

Live evaluation results are pending. Fixture checks do not measure engine or device accuracy.
