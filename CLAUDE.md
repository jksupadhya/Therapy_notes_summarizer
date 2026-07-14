# CLAUDE.md

Guidance for AI coding agents working in this repository.

## What this is

Therapy Notes Summarizer: a **React (Vite + TypeScript) frontend** + **FastAPI
backend** that transcribes therapy sessions, generates summaries / SOAP / BIRP /
key entities, and answers questions via RAG (ChromaDB + Azure OpenAI). See
[README.md](README.md) for features and run steps, [DESIGN.md](DESIGN.md) for
the UI system.

## Architecture (how the pieces connect)

- **Frontend** (`frontend/`) is a Vite + React + TypeScript SPA. It talks to the
  backend **only over HTTP** via `src/api.ts`. In dev, `vite.config.ts` proxies
  `/api` and `/health` to the backend (default `http://127.0.0.1:8000`), so the
  browser stays on one origin (no CORS needed in dev).
  - `src/App.tsx` — routes + auth gate (no token → only `/login`).
  - `src/auth.tsx` — token auth context, persisted in `localStorage`.
  - `src/session.tsx` — shared session state (file, transcript, transcriptId,
    summary, entities, soap, birp, qnaHistory); transcript + id persist to
    `localStorage`.
  - `src/pages/` — Login, Dashboard, Transcript, Summary, QnA.
  - `src/index.css` — the design system (CSS variables + component classes).
- **Backend** (`backend/`): `__init__.py` builds the FastAPI `app`, adds CORS,
  calls `load_dotenv()`, and registers routes from `apis.py`. `main.py` runs
  uvicorn. `apis.py` loads AI helpers from the **root `utils/ai_integration.py`**
  (by file path, intentionally) and uses `backend/rag.py` for QnA.
- `utils/` is the **single source of truth** for AI + audio helpers.

## Conventions

- **Ports:** backend 8000 (override `BACKEND_PORT`), frontend dev 5173. If you
  change the backend port, update the Vite proxy target (`VITE_API_TARGET`).
- **Auth:** `POST /api/login` validates `APP_USERNAME` / `APP_PASSWORD` from the
  backend `.env` and returns a token. The frontend stores it and gates the UI.
  Tokens are in-memory and **not** verified per-request yet — if you add
  protected endpoints, verify the `Authorization` header against `_issued_tokens`.
- **Design tokens:** never hardcode colors/fonts in components. Use the CSS
  variables and classes in `src/index.css` (`--primary`, `.card`, `.btn`,
  `.page-header`, etc.). Follow DESIGN.md anti-patterns (no purple/pink gradients,
  no neon, minimal motion).
- **Offline-safe backend:** every AI path must degrade gracefully without
  Azure/OpenAI credentials. `chromadb` and `tiktoken` are optional and guarded
  with try/except; do not add import-time hard failures. (A duplicate tiktoken
  init in `rag.py` previously broke route registration when tiktoken was absent —
  keep the single guarded block.)
- **Adding an endpoint:** define a Pydantic model + handler in `apis.py` inside
  `register_routes`, then add a matching method in `frontend/src/api.ts`.

## Running & checking

```powershell
# backend
python backend/main.py
# frontend
cd frontend; npm run dev
```

Checks after changes:

```powershell
# Frontend: type-check + build
cd frontend; npm run build

# Backend: byte-compile
python -m py_compile backend/__init__.py backend/apis.py backend/main.py backend/rag.py `
  utils/__init__.py utils/ai_integration.py utils/audio_processor.py
```

There is no automated test suite. For a quick backend smoke test, run uvicorn
and hit `/health` and `/api/login`.

## Gotchas

- `data/chromadb/`, `uploads/`, and `frontend/node_modules/`, `frontend/dist/`
  are generated/gitignored. Don't commit them.
- `.env` (repo root) holds secrets and is gitignored. The backend reads it via
  `load_dotenv()`. Use `.env.example` for new variables (placeholders only).
- The backend no longer depends on Streamlit; don't reintroduce a Streamlit
  frontend. Sample transcripts live in `samples/` (inputs, not code).

## Housekeeping

- Keep **README.md**, **DESIGN.md**, and this file current. Don't reintroduce the
  scattered status/setup `.md` files that were consolidated into these three.
