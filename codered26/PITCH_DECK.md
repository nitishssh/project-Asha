# CodeRed '26 — Round 1 Pitch Deck

**Track:** Cassette Labs — Voice-First AI Hospital Receptionist (manages patient journeys end-to-end)
**Working product name:** **Triage** — *Voice-First AI Front Desk for Hospitals* (name is a placeholder; swap freely)
**Team:** Nitish Stark · Twinkle · Diavyank *(update as needed)*
**Round 1 deadline:** 30 Nov 2026 (PPT submission)

> How to use this file: each `## Slide N` block = one slide. The bolded **Headline** goes big on the slide; bullets are speaker/slide content. Keep ~6 bullets max per slide. A matching speaker-note line is at the end of each slide.

---

## Slide 1 — Title

**Triage — the hospital front desk that listens.**

- A voice-first AI receptionist that manages a patient's entire journey: arrival → registration → triage → routing → follow-up.
- Speaks the patient's language (Malayalam / Hindi / English, code-mixed).
- Every action is verified by a human staff member — zero silent writes.
- CodeRed '26 · Cassette Labs Track · Team [name]

*Note: Open on the one-liner. "The front desk is the slowest, most overloaded node in every Indian hospital. We made it talk back — safely."*

---

## Slide 2 — The Problem

**The hospital front desk is a bottleneck that scales with every patient.**

- A single receptionist handles registration, queue tokens, "which doctor do I see?", insurance/ABHA capture, and phone calls — all at once, in 3+ languages.
- Patients wait in the wrong line, fill wrong forms, and get routed to the wrong department. Peak OPD queues routinely exceed 30–60 min before a patient even reaches a clinician.
- Data entered under time pressure is incomplete or wrong — and errors here propagate into the entire clinical record.
- Existing "digital front desk" tools are touch kiosks that assume literacy, a smartphone, and one language. Most Indian patients have none of those guaranteed.

*Note: Anchor on a relatable scene — the 9 AM OPD crowd. Everyone has seen it.*

---

## Slide 3 — Who Feels It

**Three people lose time at the front desk. We give it back to all three.**

- **Patient** — confused about where to go, repeats the same details at every counter, waits blind with no idea of queue position.
- **Receptionist** — context-switching across registration, triage questions, routing, and billing; the human rate-limiter of the whole hospital.
- **Doctor** — receives a patient with a half-captured complaint and no structured intake, so the first 3 minutes of every consult are re-interrogation.

*Note: This slide makes it a system problem, not a kiosk problem.*

---

## Slide 4 — The Solution

**One voice agent that owns the patient journey — and hands clean, verified data to staff.**

- Patient (or staff) speaks naturally at a kiosk/phone/counter mic; Triage transcribes, understands, and fills the right structured form.
- It identifies new vs returning patients, books/checks-in appointments, runs a safe triage intake, and routes to the correct department by symptom.
- It reads critical details back aloud for confirmation, then queues a **draft** for a human to approve — never submits silently.
- Output: a structured, validated patient record + routing decision, ready for the HIS/EMR — not another disconnected database.

*Note: Emphasize "speech-to-workflow, not a chatbot." It drives real forms.*

---

## Slide 5 — The End-to-End Patient Journey (core slide)

**Every step of the journey, one conversation.**

```
  ┌──────────────────────── TRIAGE VOICE FRONT DESK ─────────────────────────┐
  │                                                                          │
  1 ARRIVE & IDENTIFY   →  2 REGISTER / CHECK-IN  →  3 TRIAGE INTAKE          │
  "I have a fever and      New patient? capture      chief complaint,         │
   chest pain since 2d"    name/age/ABHA.            duration, red-flags,     │
                           Returning? look up.       vitals → structured     │
                                                                              │
  4 ROUTE TO DEPARTMENT  →  5 QUEUE & TOKEN         →  6 FOLLOW-UP            │
  symptom → specialty       assign token, tell the    schedule review,       │
  (Cardiology/General),     patient wait position     lab/med reminders,     │
  flag emergencies first    aloud in their language   confirmation SMS/call  │
  │                                                                          │
  └───────────► every write is a HUMAN-APPROVED DRAFT, read back aloud ◄──────┘
```

- The patient speaks once; Triage carries the information across all six stages.
- Red-flag symptoms (chest pain, breathlessness, stroke signs) are escalated to front of queue and flagged to staff immediately.
- Staff dashboard shows the live queue with verified structured intake per patient.

*Note: Spend the most time here — this is the "manages patient journeys end-to-end" proof for the Cassette Labs track.*

---

## Slide 6 — How It Works (demo scenario)

**60-second demo: walk-in fever patient, end to end.**

1. Patient: *"Enikku randu divasamayi pani und, chest-il vedana und"* (Malayalam+English: "I've had fever for two days and chest pain").
2. Triage extracts → `{complaint: fever+chest_pain, duration: 2d, red_flag: chest_pain}` and asks one targeted clarification.
3. Red-flag detected → routes to **General Medicine, priority token**, reads back: *"Chest pain — I'm sending you to the doctor first. Token A-12."*
4. Staff sees the verified intake card; taps **Approve**; token prints.
5. Post-consult: Triage schedules a 1-week review and sends a reminder.

*Note: For Round 1 PPT, show these as 5 annotated screens/mock frames. For Round 2/3 this is the live flow.*

---

## Slide 7 — Architecture & Tech

**A thin voice layer over a deterministic workflow engine.**

```
Patient voice (kiosk / phone / counter mic)
  → ASR: Malayalam + English (GCP Speech-to-Text / Whisper), backend-only
  → Extraction: Claude (claude-sonnet-4-6, temp 0) → validated JSON intake
  → Deterministic workflow engine owns status, routing & write permissions
  → TTS read-back confirmation → human approve → HIS/EMR connector (simulated for demo)
  → Staff dashboard (live queue + verified intake cards)
```

- **Backend:** FastAPI + SQLite (demo) → PostgreSQL (scale). Endpoint `POST /api/v1/extract`.
- **Key design choice:** the LLM *extracts and understands*; a deterministic engine *decides and writes*. No model ever submits autonomously.
- **Latency target:** P50 ≤ 2.5s, P95 ≤ 6s from utterance to reviewable draft.

*Note: Judges love "LLM proposes, deterministic engine disposes." It's the safety story and the architecture story in one line.*

---

## Slide 8 — Why Voice-First & Multilingual

**In an Indian hospital, voice isn't a feature — it's the only universal interface.**

- Works for patients who can't read, don't have a smartphone, or speak only a regional language — exactly the people touch kiosks fail.
- Code-mixed speech ("fever," "BP," "sugar" inside a Malayalam/Hindi sentence) is how people actually talk; we extract against a medical schema, so mixed language is a feature, not a failure mode.
- Hands-free and faster than typing at a crowded counter.

*Note: Tie back to Slide 2 — the kiosks assume literacy + phone + one language.*

---

## Slide 9 — Safety & Trust (differentiator)

**A hospital front desk that can't be wrong silently.**

- **No silent submission** — every registration, routing, and booking is a human-approved draft.
- **Read-back confirmation** of all critical fields (name, age, complaint, department, token) before commit.
- **Patient-identity guardrail** — ambiguous or conflicting identity blocks the workflow and asks for correction.
- **No autonomous diagnosis** — Triage routes and documents; it never tells a patient what they have.
- **Minimal-data by default** — no raw voice retained; demo uses synthetic patients only.

*Note: This is the slide that separates a toy chatbot from something a hospital would actually trust. Lead with it in Q&A.*

---

## Slide 10 — What's Already Built (de-risked)

**We're not starting from zero — the hard pipeline already runs.**

- FastAPI + Claude extraction backend with `/api/v1/extract`, structured-JSON output, schema validation, and error contracts — **built and tested** (carried over from our ASHA health-worker project).
- Proven Malayalam+English voice → structured-form pipeline with human-in-loop review, TTS read-back, and safety gates.
- For CodeRed we re-target the same engine from "field health worker" to "hospital front desk": new schemas (registration, triage, routing), queue model, and staff dashboard.

*Note: Honesty wins here — say clearly what's reused vs new. It signals you can actually ship in 24h.*

---

## Slide 11 — Differentiation

**Not a chatbot. Not a kiosk. A verified voice workflow engine.**

| | Touch kiosks | Generic AI chatbots | **Triage** |
|---|---|---|---|
| Works without literacy/phone | ✗ | ✗ | **✓ (voice)** |
| Code-mixed Indian languages | ✗ | partial | **✓** |
| End-to-end journey (not just Q&A) | partial | ✗ | **✓** |
| Human-approved, no silent writes | n/a | ✗ | **✓** |
| Structured output into HIS/EMR | ✗ | ✗ | **✓** |

*Note: The "no silent writes" + "structured into EMR" row is what a hospital procurement officer cares about.*

---

## Slide 12 — Impact & Market

**Shrink the front-desk bottleneck; clean the data at its source.**

- **Patient:** shorter time-to-right-department, in their own language.
- **Hospital:** one receptionist's throughput multiplied; fewer mis-routed patients; cleaner intake data reduces downstream clinical errors.
- **Market:** ~70,000 hospitals in India; every OPD has a front desk. Start with mid-size private hospitals and clinic chains (clear budget, acute queue pain), expand to public OPDs.

*Note: Keep the number honest — directional, not a forecast.*

---

## Slide 13 — Roadmap

**24 hours to a working demo; a clear path past it.**

- **Round 1 (now):** this deck + validated architecture + reused extraction backend.
- **Round 2/3 (hackathon build):** live demo — walk-in → triage → routing → token → staff approval, multilingual, with the safety gates firing on stage.
- **Post-hackathon pilot:** integrate with a real HIS/EMR (ABDM/ABHA consent-based), measure queue-time reduction and intake accuracy in one partner hospital OPD.

*Note: End on the pilot — judges reward teams who know what "real" looks like.*

---

## Slide 14 — Close / Ask

**Triage: speak once, get to the right doctor, verified every step.**

- A voice-first AI receptionist that owns the full patient journey — safely.
- Built on a de-risked, already-running extraction engine.
- Ask: a shot at Round 2/3 to demo it live at BMSIT&M.
- Team [name] · [contact] · [repo link]

*Note: Land the one-liner again. Thank the judges. Have the architecture slide ready for Q&A.*

---

### Appendix (keep as backup slides, not in main flow)

- **A1 — Data & privacy:** synthetic patients only in demo; no raw voice retained; ABDM/ABHA consent model for pilot.
- **A2 — Failure handling:** low-confidence transcription → "needs confirmation" state + targeted re-ask; offline → local queue with idempotent sync; TTS language missing → visual confirm fallback.
- **A3 — Costs:** metered ASR + Claude credits with a strict spend cap for the demo; LLM only on extraction, not on every turn.
- **A4 — Why we'll finish in 24h:** extraction backend, schema validation, and voice→review→confirm loop already exist; hackathon work is schemas + routing + dashboard.
