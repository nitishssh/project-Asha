# ASHA Voice Copilot

WisprFlow MVP for ASHA workers in Kerala: a voice-first assistant for daily plans, synthetic patient identity verification, maternal/newborn and NCD follow-up workflows, reviewed observations, follow-ups, referrals, and honest offline/simulation states.

This repository is a prototype. It uses synthetic data only and does not provide diagnosis, prescription, live government integration, or silent submission.

## Product documents

- [Product Requirements Document](prd.md)
- [Technical Requirements Document](TRD.md)
- [Deferred work](TODOS.md)

The authoritative scope for the WisprFlow ASHA MVP is [TRD.md](TRD.md). The CodeRed hospital-receptionist concept is out of scope for this product.

## Run the MVP

```bash
python3 -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8080
```

Local demo mode is enabled by default. For non-demo use, set `ASHA_DEMO_MODE=false` and provide a random `JWT_SECRET` of at least 32 characters.

Open `frontend/index.html` in a browser. Demo login credentials are documented in [TRD.md](TRD.md).
