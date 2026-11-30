# ASHA Voice Copilot — PWA Web Demo

A mobile-first, simulation-only Progressive Web App (PWA) demo for judges to test ASHA Voice Copilot without installing an Android APK.

> **Simulation Notice:** Uses synthetic Kerala households and simulation connectors only. No real patient data, no government API writes, and no API keys are shipped in `pwa/`.

## Quickstart (Judge Demo)

1. **Start the FastAPI backend** (from repo root, needed for the live Supervisor View):
   ```sh
   python -m uvicorn backend.main:app --port 8080
   ```
2. **Start the PWA** (in another terminal):
   ```sh
   cd pwa
   npm install
   npm run dev
   ```
3. Open `http://localhost:5173` in your browser (or mobile viewport).

## PWA vs. Native Android Trade-offs (`TODOS.md` T2)
- **Why PWA for Hackathon Demo:** Zero APK sideload friction; runs immediately on any laptop or phone browser for judges.
- **Why Native Android for Pilot:** Production fieldwork requires SQLCipher-encrypted Room DB via Android Keystore, `AudioRecord` LINEAR16 WAV capture, and guaranteed offline Android `TextToSpeech` — capabilities not available to the same degree in browser `localStorage` / Web Speech APIs.
