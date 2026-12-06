"""Cloudflare Python Worker entry point for the BizNexa FastAPI app."""
from workers import asgi
from app.main import app

# Cloudflare's built-in ASGI adapter serves the existing FastAPI application.
Default = asgi.entrypoint(app)
