"""Backend package for server-side utilities.

Exposes a FastAPI `app` so the backend can be run as `uvicorn backend:app`
or via `backend/main.py`. CORS is enabled so the React frontend (dev server
on a different port) can call the API.
"""

import os
from pathlib import Path
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Load root .env so the API honors APP_USERNAME/APP_PASSWORD, Azure keys, MongoDB URI, etc.
_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
if _ENV_PATH.is_file():
    load_dotenv(_ENV_PATH)
else:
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
    # A failure here means the API has no routes (every /api call would 404), so
    # stop the deploy instead of starting a half-working server. Set
    # ALLOW_ROUTE_FAILURE=true only for tooling that must import this module offline.
    import logging

    logging.getLogger(__name__).exception("Failed to register API routes")
    if os.getenv("ALLOW_ROUTE_FAILURE", "false").lower() not in ("true", "1", "yes"):
        raise

# Serve React static frontend in production (when frontend/dist exists)
from pathlib import Path
from fastapi import HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"

if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    samples_dir = FRONTEND_DIST / "samples"
    if samples_dir.exists():
        app.mount("/samples", StaticFiles(directory=str(samples_dir)), name="samples")

    @app.get("/", include_in_schema=False)
    async def serve_index():
        index_file = FRONTEND_DIST / "index.html"
        if index_file.is_file():
            return FileResponse(str(index_file))
        return {"message": "Therapy Notes Summarizer API is running", "docs": "/docs"}

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str):
        # Pass through /api, /docs, /openapi.json so API 404s stay clean JSON
        if full_path.startswith("api") or full_path.startswith("docs") or full_path.startswith("openapi.json"):
            raise HTTPException(status_code=404, detail="API route not found")

        target_file = FRONTEND_DIST / full_path
        if full_path and target_file.is_file():
            return FileResponse(str(target_file))

        index_file = FRONTEND_DIST / "index.html"
        if index_file.is_file():
            return FileResponse(str(index_file))

        raise HTTPException(status_code=404, detail="Frontend file not found")
