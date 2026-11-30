from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Load local backend/.env for development. Production should inject env vars.
load_dotenv(Path(__file__).with_name(".env"))

from .routers import auth, connector, day_plan, day_summary, drafts, extraction, forms, patients, personas, referrals, supervisor, sync, voice


app = FastAPI(title="ASHA Voice Copilot API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:3000",
        "http://localhost:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for router in (
    auth.router,
    extraction.router,
    sync.router,
    connector.router,
    supervisor.router,
    patients.router,
    day_plan.router,
    forms.router,
    drafts.router,
    voice.router,
    personas.router,
    referrals.router,
    day_summary.router,
):
    app.include_router(router, prefix="/api/v1")


@app.get("/api/v1/health", tags=["health"])
def health() -> dict:
    return {"status": "ok", "product": "asha_voice_copilot", "simulation_only": True}
