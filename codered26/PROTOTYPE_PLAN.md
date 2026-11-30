# Triage — Hackathon Prototype Plan (CodeRed '26, Cassette Labs Track)

Voice-first AI hospital receptionist that manages the patient journey end-to-end.
This plan maps **what we reuse** from the existing ASHA Voice Copilot backend vs **what we build new** for the hospital front desk, with a 24-hour build order.

---

## 1. Reuse map — what already exists

The ASHA project already gives us the hard parts of a voice→structured-data pipeline. We re-target it from "field health worker" to "hospital front desk."

| Component | In ASHA project | Reuse for Triage | Change needed |
|---|---|---|---|
| FastAPI backend + `POST /api/v1/extract` | ✅ built (`backend/main.py`, port 8080) | ✅ same endpoint shape | New schemas + new routers |
| Claude extraction (sonnet-4-6, temp 0, max_tokens 2048) | ✅ constrained JSON extraction | ✅ same call site (backend-only) | New system prompt + hospital schema |
| ASR (GCP STT / Whisper, Malayalam+English, backend-only) | ✅ pipeline defined | ✅ identical | None (reuse) |
| TTS read-back confirmation | ✅ pattern defined | ✅ for name/dept/token read-back | Fields change, mechanism same |
| Safety gates (explicit confirm, no silent write, identity block) | ✅ core principle | ✅ unchanged — the differentiator | None |
| Offline queue + idempotency keys (ISO-8601 UTC) | ✅ defined | ✅ for queue/token resilience | None |
| Review-before-commit UI pattern | ✅ defined | ✅ becomes the staff dashboard card | Re-skin for staff |
| Error contracts (413/422/429 with fix+recovery) | ✅ defined | ✅ keep as-is | None |

**Takeaway for Slide 10:** the voice→extract→validate→review→confirm loop is done. Hackathon work is schemas, routing logic, queue model, and a staff dashboard.

---

## 2. What's new for the hospital front desk

Four new pieces, in priority order:

1. **Hospital intake schemas** (replace ASHA programme forms):
   - `registration` — name, age, sex, phone, ABHA/patient-id, new-vs-returning.
   - `triage` — chief complaint, duration, symptom list, red-flags, optional vitals.
   - `routing` — symptom→department mapping + priority flag.
2. **Department routing logic** — deterministic rules first (symptom keyword → specialty), with Claude for ambiguous free-text. Hard-coded red-flag list (chest pain, breathlessness, stroke signs, severe bleeding) → priority escalation.
3. **Queue / token model** — SQLite tables: `patients`, `visits`, `queue` (token, department, priority, status). Deterministic engine assigns tokens; LLM never touches this.
4. **Staff dashboard** — live queue + per-patient verified intake card with an **Approve** button. This is the human-in-loop gate made visible.

---

## 3. Data model (SQLite, demo)

```
patients(id, name, age, sex, phone, abha_id, created_at)
visits(id, patient_id, chief_complaint, duration, symptoms_json,
       red_flag BOOLEAN, department, status, created_at, idempotency_key)
queue(id, visit_id, token, department, priority INT, status, updated_at)
approvals(id, visit_id, staff_id, action, approved_at)   -- audit of every human approve
```

- `status` transitions owned by the deterministic engine, never the LLM.
- `red_flag` + `priority` drive queue ordering.
- `approvals` table = the "no silent write" proof (every commit has a human row).

---

## 4. Extraction contract (re-targeted)

`POST /api/v1/extract` — same shape, new schema. Request: audio (or text fallback) + `stage` (`registration` | `triage`). Response:

```json
{
  "stage": "triage",
  "schema_version": "1.0",
  "fields": {
    "chief_complaint": "fever + chest pain",
    "duration": "2 days",
    "symptoms": ["fever", "chest_pain"],
    "red_flag": true
  },
  "suggested_department": "General Medicine",
  "priority": "urgent",
  "missing_required_fields": [],
  "needs_confirmation": ["chest_pain"],
  "original_utterance": "enikku randu divasamayi pani und, chest-il vedana und"
}
```

- Keep `max_tokens=2048`, `temperature=0`, backend-only call (API key never client-side).
- Keep `needs_confirmation` → drives the targeted re-ask and TTS read-back.
- Add `schema_version` from day 1 (ASHA TODO T4 — same lesson applies).

---

## 5. 24-hour build order

- **Hour 0–1:** Fork backend; swap ASHA schemas for `registration`/`triage`/`routing`; new system prompt; `curl` test `/api/v1/extract` with a sample Malayalam+English triage utterance.
- **Hour 1–3:** Queue/token data model + deterministic routing engine (symptom→dept, red-flag→priority). Unit-test routing with 10 sample complaints.
- **Hour 3–5:** Wire ASR in → extraction → routing → token assignment. End-to-end `curl`/script run: utterance → token.
- **Hour 5–8:** Staff dashboard (live queue + intake card + Approve). This is the demo surface — keep it simple (single-page web app hitting the FastAPI backend).
- **Hour 8–11:** TTS read-back of name/department/token; `needs_confirmation` re-ask loop; safety gates visibly firing.
- **Hour 11–16:** Patient-facing capture surface (web mic / kiosk page) + the 3 red-flag escalation demo paths. Typed-input fallback if ASR is shaky.
- **Hour 16–20:** Polish the 60-second demo scenario (Slide 6); add 2 backup scenarios (returning patient, non-urgent routing).
- **Hour 20–24:** Harden: offline queue, error states, rehearse the live run, record a backup video.

---

## 6. Platform decision (important)

ASHA TODO **T2/T7** debated Android-native vs PWA. **For a hospital kiosk/counter demo, go PWA/web** — not Android-native:
- A hospital front desk runs on a counter PC/kiosk, not a worker's phone → web is the natural form factor.
- Judges interact instantly in a browser; no APK sideload.
- Web Speech API for quick TTS/mic; backend still does the real ASR + Claude extraction.
- The offline/Android-native argument that applied to field ASHAs does **not** apply to a fixed hospital counter.

**Recommendation:** React (or plain HTML/JS) single-page app + the existing FastAPI backend. Reuse 100% of the backend; build a new thin web front end instead of an Android client.

---

## 7. Demo safety script (say these out loud on stage)

- "Notice it read the token and department back before anything was saved."
- "The receptionist tapped Approve — the AI never wrote to the record on its own."
- "Chest pain triggered a priority escalation automatically, flagged red for staff."
- "All patients here are synthetic; no real data, no raw voice stored."

---

## 8. Scope cuts if time runs short (decide before Hour 0)

Mirror ASHA TODO T1 — cut to the spine if the team is small:
- **Must-keep:** voice → triage extraction → department routing → token → staff Approve (the end-to-end spine + safety gate). This alone wins the track.
- **First to cut:** post-consult follow-up scheduling, ABHA/insurance capture, offline sync polish.
- **Never cut:** read-back confirmation + human Approve — they are the entire trust story.
