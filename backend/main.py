from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .routers import auth, connector, extraction, supervisor, sync


app = FastAPI(title="ASHA Voice Copilot API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for router in (auth.router, extraction.router, sync.router, connector.router, supervisor.router):
    app.include_router(router, prefix="/api/v1")


@app.get("/api/v1/health", tags=["health"])
def health() -> dict:
    return {"status": "ok", "product": "asha_voice_copilot", "simulation_only": True}
