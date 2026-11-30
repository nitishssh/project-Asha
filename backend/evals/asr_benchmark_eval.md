# ASR Benchmark — GCP STT vs Whisper Evaluation Report

**Live evaluation pending.** This template is for recording observed results.

> **Issue**: #3 — [Pre-hack] Benchmark ASR: GCP STT + Whisper on 20 Malayalam clinical utterances (gate: WER>15% → typed-fallback)
> **Evaluator**: ___________
> **Date**: ___________
> **Audio Contract**: `LINEAR16`, `16000 Hz`, `1 channel (mono)`, `.wav`

---

## Prerequisites & Audio Contract

| Requirement | Value |
|---|---|
| Utterance fixture | `backend/evals/asr_utterances.json` (20 synthetic utterances: 5 names, 5 measurements, 5 medical terms, 5 code-switch) |
| Audio encoding | `LINEAR16` (16-bit PCM, `sampwidth = 2`, `comptype = NONE`) |
| Sample rate | `16000 Hz` |
| Channels | `1` (mono) |
| GCP STT config | `language_code = ml-IN`, `alternative_language_codes = ["en-IN"]` |
| Whisper config | `language = ml`, model `whisper-1` (API) or `small`+ (local) |

---

## Summary Scores (auto-filled from `benchmark_asr.py` JSON)

| Engine | Overall WER (%) | Critical Token Accuracy (%) | Avg Latency (ms) | Gate (≤ 15%) |
|---|---|---|---|---|
| **GCP Speech-to-Text** | ___% | ___% | ___ ms | PASS / FAIL |
| **Whisper** | ___% | ___% | ___ ms | PASS / FAIL |

---

## Per-Category WER Breakdown

| Category (5 utterances each) | GCP STT WER (%) | Whisper WER (%) | Notes |
|---|---|---|---|
| Names (`N1`–`N5`) | ___% | ___% | |
| Measurements (`M1`–`M5`) | ___% | ___% | |
| Medical terms (`T1`–`T5`) | ___% | ___% | |
| Code-switch (`C1`–`C5`) | ___% | ___% | |

---

## Go / No-Go Gate Decision

| Outcome | Applies? | Action |
|---|---|---|
| Either engine WER ≤ 15% | ☐ | `GO` — Use the lowest-WER passing engine as backend ASR |
| Both engines WER > 15% | ☐ | `TYPED_FALLBACK` — Start in typed-fallback mode; voice as stretch goal |

**Final recommendation**: ___________
**Results JSON**: `backend/evals/results/asr_YYYYMMDD_HHMMSS.json`
