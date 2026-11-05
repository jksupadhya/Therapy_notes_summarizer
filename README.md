<<<<<<< HEAD
# Therapy Notes Summarizer

A clinical-documentation assistant for therapists. Upload a therapy session
(audio or text), get an editable transcript, generate **summaries**, **key
entities**, and **SOAP/BIRP** notes, and ask **evidence-based questions** about
the session via Retrieval-Augmented Generation (RAG).

The app is a **React (Vite + TypeScript) frontend** talking to a **FastAPI**
backend over HTTP. AI features use Azure OpenAI when configured and fall back to
offline heuristics otherwise.

---

## Features

- **Secure sign-in** — token-based demo login for clinical staff.
- **Dashboard** — session overview with at-a-glance metrics and quick actions.
- **Transcription** — audio (MP3/WAV/M4A) or text upload, with view/edit.
- **Summaries & notes** — overall summary, key entities, SOAP and BIRP notes.
- **QnA (RAG)** — answers grounded in the uploaded session, with guardrails.
- **Accessible UI** — high-contrast, keyboard-navigable design (see [DESIGN.md](DESIGN.md)).

---

## Project structure

```
Therapy_notes_summarizer/
├── frontend/                 # React app (Vite + TypeScript)
│   ├── index.html
│   ├── package.json
│   ├── vite.config.ts        # Dev proxy: /api, /health → backend:8000
│   └── src/
│       ├── main.tsx          # Providers (auth, session, router)
│       ├── App.tsx           # Routes + auth gate
│       ├── api.ts            # Backend client
│       ├── auth.tsx          # Token auth context (localStorage)
│       ├── session.tsx       # Shared session state
│       ├── index.css         # Design system (tokens + components)
│       ├── components/       # Layout, Sidebar, Header
│       └── pages/            # Login, Dashboard, Transcript, Summary, QnA
├── backend/                  # FastAPI service
│   ├── __init__.py           # App, CORS, .env load, route registration
│   ├── main.py               # uvicorn entry point
│   ├── apis.py               # REST endpoints (incl. /api/login)
│   └── rag.py                # Chunking, embeddings, ChromaDB, guardrails
├── utils/                    # Shared helpers (AI + audio)
│   ├── ai_integration.py     # transcribe / summarize / SOAP / BIRP / entities
│   └── audio_processor.py    # ffmpeg-based audio pre-processing
├── assets/                   # Logo and images
├── samples/                  # Example transcripts & guidance
├── data/                     # RAG data (chromadb/, chunks/) — generated
├── uploads/                  # Runtime file storage (gitignored)
├── requirements.txt          # Backend deps
├── .env.example              # Copy to .env and fill in
├── README.md                 # This file
├── DESIGN.md                 # Design system
└── CLAUDE.md                 # Guidance for AI coding agents
```

---

## Setup

### 1. Backend (Python)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Frontend (Node 18+)

```powershell
cd frontend
npm install
```

### 3. Configure environment

Copy `.env.example` to `.env` (repo root) and fill in values:

```powershell
Copy-Item .env.example .env
```

| Variable | Purpose |
| --- | --- |
| `APP_USERNAME`, `APP_PASSWORD` | Login credentials (validated by the backend) |
| `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_KEY` | Azure OpenAI access (optional) |
| `AZURE_OPENAI_DEPLOYMENT_GPT`, `AZURE_OPENAI_DEPLOYMENT_EMBED` | Deployment names |
| `OPENAI_API_KEY` | Non-Azure OpenAI fallback (optional) |
| `CORS_ORIGINS` | Comma-separated allowed origins (default `*`) |
| `FFMPEG_BIN` | Path to `ffmpeg.exe` if not on PATH (audio only) |

> Without Azure/OpenAI credentials the app still runs, using offline heuristic
> summaries and transcription stubs.

---

## Running

Run the two processes in separate terminals.

**Terminal 1 — backend (port 8000):**

```powershell
python backend/main.py
# API docs: http://127.0.0.1:8000/docs
```

**Terminal 2 — frontend dev server (port 5173):**

```powershell
cd frontend
npm run dev
```

Open <http://localhost:5173>, sign in with your `APP_USERNAME` /
`APP_PASSWORD`, and start from the **Dashboard**. The Vite dev server proxies
`/api` and `/health` to the backend, so everything stays on one origin.

### Production build

```powershell
cd frontend
npm run build      # outputs static files to frontend/dist
npm run preview    # serve the build locally
```

Serve `frontend/dist` behind any static host. Point it at the backend by
keeping them same-origin (reverse proxy `/api` → FastAPI) or by enabling
`CORS_ORIGINS` for your frontend host.

---

## How it works

```
Browser ──HTTP──> React (Vite) ──/api──> FastAPI ──> AI layer
                  (login, dashboard,      (REST)      (utils/ai_integration,
                   pages, RAG QnA UI)                  backend/rag + ChromaDB)
```

### API endpoints

| Endpoint | Method | Purpose |
| --- | --- | --- |
| `/health` | GET | Service health + endpoint list |
| `/api/login` | POST | Validate credentials, return a session token |
| `/api/transcribe` | POST | Transcribe audio, index for RAG, return `transcript_id` |
| `/api/ingest` | POST | Index raw text/TXT into RAG (skips transcription) |
| `/api/summary` | POST | Overall summary |
| `/api/entities` | POST | Key entities |
| `/api/soap` | POST | SOAP note |
| `/api/birp` | POST | BIRP note |
| `/api/qna` | POST | RAG answer with sources, guardrails, caching |

### RAG / QnA

Transcripts are chunked, embedded (Azure OpenAI embeddings), and stored in a
persistent **ChromaDB** under `data/chromadb/`. Questions retrieve the top
relevant chunks, which are reranked and passed to the model with guardrails
that keep answers grounded in the session and avoid diagnoses/PII. Answers
below a confidence threshold are flagged. Results are cached per
`(question, transcript_id)`.

---

## Troubleshooting

- **Login fails** — the backend validates credentials; make sure it's running
  and that `.env` defines `APP_USERNAME` / `APP_PASSWORD` (defaults are
  `admin` / `change-me`).
- **Network/404 on `/api/*`** — start the backend and confirm the Vite proxy
  target (`VITE_API_TARGET`, default `http://127.0.0.1:8000`).
- **Audio fails / ffmpeg not found** — install ffmpeg (`winget install FFmpeg.FFmpeg`)
  or set `FFMPEG_BIN`. Text uploads (`.txt`) need no ffmpeg.
- **No AI output / generic results** — check Azure/OpenAI credentials in `.env`;
  otherwise the offline fallback is in use.

---

## Security notes

- `.env` is gitignored. Never commit real keys. If a key has ever been
  committed or shared, **rotate it**.
- The login is a lightweight demo gate (single credential pair from `.env`,
  in-memory tokens). For production, integrate a real identity provider and
  verify the token on each request — see `backend/apis.py` and `frontend/src/auth.tsx`.
=======
# Therapy_notes_summarizer
>>>>>>> origin/main
