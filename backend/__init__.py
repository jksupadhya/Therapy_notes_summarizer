"""Backend package for server-side utilities.

Exposes a FastAPI `app` so the backend can be run as `uvicorn backend:app`
or via `backend/main.py`. CORS is enabled so the React frontend (dev server
on a different port) can call the API.
"""

import os

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Load .env so the API honors APP_USERNAME/APP_PASSWORD, Azure keys, etc.
load_dotenv()

__all__ = ["app"]

app = FastAPI(title="Therapy Notes Summarizer API")

# Allow the React dev server / static build to call the API. Override with a
# comma-separated CORS_ORIGINS env var; defaults to permissive for local demo.
_origins = os.getenv("CORS_ORIGINS", "*").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in _origins],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routes from the apis module
try:
    from backend import apis

    apis.register_routes(app)
except Exception:
    # Importing should still succeed for offline usage (tests, linting), but a
    # failure here means the API has no routes — make it visible, don't hide it.
    import logging

    logging.getLogger(__name__).exception("Failed to register API routes")
