from fastapi import FastAPI

from .routers import auth, connector, extraction, sync


app = FastAPI(title="ASHA Voice Copilot API")

for router in (auth.router, extraction.router, sync.router, connector.router):
    app.include_router(router, prefix="/api/v1")


@app.get("/api/v1/health", tags=["health"])
def health() -> dict:
    return {"status": "ok", "product": "asha_voice_copilot", "simulation_only": True}
