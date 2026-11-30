"""Serve the built judge demo and the API on the same port."""
from pathlib import Path

from fastapi.staticfiles import StaticFiles

from .main import app

web_build = Path(__file__).resolve().parents[1] / "pwa" / "dist"
app.mount("/", StaticFiles(directory=web_build, html=True), name="judge-demo")
