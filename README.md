# ASHA Voice Copilot

A voice-first, Android-oriented work assistant for Accredited Social Health Activists (ASHAs) in Kerala, India. It helps an ASHA plan her assigned work, find the correct patient record, document permitted observations in Malayalam mixed with English medical terms, prepare referrals and follow-up tasks for authorized review, and reconcile her work at the end of the day.

**Positioning:** Speak once, verify once, and carry the right information into the right authorized workflow. This is speech-to-workflow, not an independent clinical decision-maker or a generic AI medical scribe.

> **Status:** Proposed; not a government-approved clinical product. MVP uses synthetic data and clearly labeled simulation connectors only. No real patient data, no assumed government API access, no autonomous diagnosis/prescription, no silent submission.

## Delivery

Wispr hackathon MVP, followed by an 8–12-week validation pilot (subject to access, permissions, and ethics review).

## Stack

- **Android:** Kotlin + Jetpack Compose (minSdk 26, targetSdk 35)
- **ASR:** Google Cloud Speech-to-Text or Whisper (Malayalam + English), backend-only
- **Extraction:** OpenAI structured outputs (`gpt-4o-mini`) or Claude (`claude-sonnet-4-6`), backend-only; falls back to local rules without credentials
- **TTS:** Android TextToSpeech API
- **Backend:** FastAPI + SQLite (hackathon) → PostgreSQL (pilot)
- **Offline:** Room DB with SQLCipher encryption, idempotent sync

## Architecture

```
Android (push-to-talk) → AudioRecord (LINEAR16 WAV)
  → POST /api/v1/extract (FastAPI backend)
    → GCP STT / Whisper → OpenAI or Claude extraction → validated JSON
  → Android review + TTS readback → safety gates → confirm
  → Room DB (offline queue) → sync → mock connector (Simulation only)
```

## Repo contents

- [`prd.md`](prd.md) — full Product Requirements Document (reviewed via CEO + DX + Eng passes)
- [`TODOS.md`](TODOS.md) — deferred items and backlog

## Getting started (hackathon)

From the repository root, run `docker compose up --build` and open
[the ASHA Voice Copilot demo](http://localhost:3000). The same port serves the
web app and its API. No API keys or `.env` file are required. Choose a synthetic
ASHA persona and start an assigned visit. The default uses local extraction
rules. If browser speech recognition is unavailable, type the observation.
Optional port and extraction settings are documented in [.env.example](.env.example).

A prebuilt image is published to GitHub Packages on every push to `main`. The
package is private like the repository, so log in to `ghcr.io` with a token that
has `read:packages` first:

```sh
docker run --rm -p 3000:3000 ghcr.io/nitishssh/project-asha:latest
```

For backend-only development with Python 3.12:

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
python -m uvicorn backend.main:app --port 8080
```

In another terminal, run `curl -fsS http://127.0.0.1:8080/api/v1/health`.
Expect `{"status":"ok","product":"asha_voice_copilot","simulation_only":true}`.
The scaffold starts without provider credentials. To use OpenAI extraction, set `OPENAI_API_KEY` and `ASHA_EXTRACTOR=openai` in the backend environment. Keep the key server-side and never put it in the PWA or Android client.

See the **Implementation Quickstart** section in [`prd.md`](prd.md) for the ordered 5-step setup.

## Safety guardrails (non-negotiable)

- 100% explicit confirmation before any simulated government-write/referral action
- Never display a simulation outcome as a real government submission
- Block submission on unresolved critical fields or ambiguous patient identity
- No real patient data at any stage of the MVP
