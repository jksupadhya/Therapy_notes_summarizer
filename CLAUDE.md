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
- `ml/` holds the offline SOAP/BIRP note models. `train_models.py` trains Random
  Forest and/or linear SGD (`--model auto|rf|sgd`) into
  `ml/models/{soap,birp}_{random_forest,sgd}.joblib` (`active_models.json` names the live one; Random Forest by default, `--live best|sgd` to change); `inference.py` builds notes and must be
  used via `get_summarizer()` (loads models once — never instantiate per request);
  `realtime_trainer.py` learns clinician corrections and saves them to
  `data/feedback/` (gitignored — contains session text). Notes must never invent
  findings: empty sections say so.
- `ml/speaker_roles.py` labels transcript turns **Therapist** / **Client**. It combines
  Whisper word-timestamp turns, MFCC voice clustering (2 voices), and a TF-IDF + logistic
  regression role classifier, decoded with Viterbi. It is trained on MTS-Dialog, plus
  `samples/*.txt` that have no paired `.mp3` (the paired ones are held out for audio
  testing), plus clinician corrections in `data/feedback/speaker_roles.jsonl`. The model
  is `ml/models/speaker_role.joblib`; get it via `get_role_labeler()`, never per request.
  `transcribe_audio()` returns `[00:00:38] Therapist: ...` / `[00:00:45] Client: ...` lines
  (the timestamp is the turn's start in the recording; text-only fallbacks have no timestamp). Never label speakers by
  line position: one person often speaks several turns in a row. Text transcripts go through `POST /api/ml/speaker-roles/label` (`label_lines`: written labels
  kept, unlabelled lines decided by the model). Split lines on `
||
` (Windows files). The ⇄ button in Live
  Voice Chat posts to `/api/ml/speaker-roles/feedback`, which saves the correction and
  retrains in the background.

- **Patient profiles** (`backend/patient_profiles.py`): patient sign-up requires age (or date of
  birth), gender and phone; it also collects optional address, occupation, blood group, allergies,
  conditions and an emergency contact. These are stored on the Mongo user as `profile`
  (`normalize_profile` validates them; age comes from DOB when given). Clinicians edit them via
  `PUT /api/patients/{username}/profile` (Dashboard → patient chart). Each patient is one document
  in the ChromaDB `patient_profiles` collection; `_sync_patient_index()` re-embeds only changed
  profiles (content hash). QnA (`_profile_answer` in `apis.py`) handles named-patient details,
  exact age filters (numeric, not vector search), and semantic "which patient…" searches. A hit
  must contain a distinctive query word, so a vague question never returns a wrong patient.

- **Profiles & lab reports** (portal → "My Profile"): patients edit their own details (`GET/PUT /api/patient/profile`, `pages/patient/PatientProfile.tsx`); clinicians have their own professional profile (`GET/PUT /api/doctor/profile`, `pages/DoctorProfile.tsx`, stored as `doctor_profile`, validated by `backend/doctor_profiles.py`). Both identify the user from the Bearer token, never the URL. Anyone signed in sets their picture with `PUT /api/me/photo` (256px JPEG data URL on the user as `photo`). **Lab reports are clinician-upload only**: staff `POST/DELETE /api/patients/{username}/documents` (PDF/JPEG/PNG/WebP/text, 5 MB, type sniffed from the bytes, `patient_documents` collection); patients can only list and download their own (`/api/patient/documents`, sent as an attachment). Never add patient upload/delete routes.
- **Phone fields** use `components/PhoneInput.tsx` (country flag picker, live formatting, valid/invalid hint) backed by `libphonenumber-js`; logic and tests live in `src/phone.ts`. Flags are local SVGs in `frontend/public/flags/` (copied from the `flag-icons` dev dependency; Windows cannot render flag emoji). Values are stored as `+91 98765 43210`, which `normalize_profile` accepts.
- **MongoDB DNS:** `mongodb+srv` needs a DNS SRV lookup; `mongo_db._harden_dns()` skips an invalid `0.0.0.0` nameserver and waits up to 30s. Set `MONGODB_DNS_SERVERS` if the router DNS is slow. DB errors during a request return 503, not 500.
- **Therapy homework** (`patient_goals` collection, shown in the patient portal's "My Therapy
  Homework"): therapists assign items from Dashboard → patient chart (`POST /api/patient/goals`).
  Live Voice Chat also calls `POST /api/homework/auto-assign`, which runs
  `ai_integration.extract_homework()` over therapist lines only, skipping questions, medication
  instructions and scheduling. Items close to an existing title are skipped.
- **Medication extraction** (`extract_medications` offline path) is sentence-scoped: dose and
  frequency come only from that drug's own clause, never a neighbouring drug. Auto-assign adds
  only drugs the therapist prescribed (`status == 'new'`, not the client) and de-duplicates by
  `canonical_med_key()`. A missing dose is saved as "Not stated in session - confirm", never guessed.

## Conventions

- **Ports:** backend 8000 (override `BACKEND_PORT`), frontend dev 5173. If you
  change the backend port, update the Vite proxy target (`VITE_API_TARGET`).
- **Auth:** `POST /api/login` validates `APP_USERNAME` / `APP_PASSWORD` from the
  backend `.env` and returns a token. The frontend stores it and gates the UI.
  Tokens are signed JWTs. Only `/api/admin/patients` and `/api/security/audit-logs` verify them so far
  (`_require_staff` in `apis.py`: 401 without a token, 403 for patients); the rest of the API still
  trusts the caller. When protecting more routes, send `Authorization` from the matching `api.ts` call.
  The password-reset code goes to the server log, and is echoed only if `RESET_CODE_IN_RESPONSE=true`.
- **Design tokens:** never hardcode colors/fonts in components. Use the CSS
  variables and classes in `src/index.css` (`--primary`, `.card`, `.btn`,
  `.page-header`, etc.). Follow DESIGN.md anti-patterns (no purple/pink gradients,
  no neon, minimal motion).
- **Local models only:** cloud LLMs (Azure OpenAI / OpenAI) are off unless
  `USE_CLOUD_LLM=true` (`ai_integration.cloud_llm_enabled()`); keys alone don't enable them. Notes use the
  Random Forest models, QnA uses `rag.answer_from_chunks` (local MiniLM), transcription uses Whisper.
  Every AI path must work without any cloud credentials. `chromadb` and `tiktoken` are optional and guarded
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
  utils/__init__.py utils/ai_integration.py utils/audio_processor.py `
  ml/inference.py ml/train_models.py ml/realtime_trainer.py

# ML: retrain + print a sample note
python ml/train_models.py; python ml/inference.py

# Speaker roles: retrain, print test accuracy, and label the sample audio
python ml/speaker_roles.py samples/sample_therapy_anxiety_session.mp3
```

Automated tests (see [docs/PROJECT_GUIDE_AND_QA.md](docs/PROJECT_GUIDE_AND_QA.md)):

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest                 # all; or -m unit / -m ml / -m integration (needs MongoDB)
cd frontend; npm test; npm run lint
```

- Integration tests use real MongoDB/ChromaDB; every record they create is named `pytest_<run>_*`
  and deleted in `tests/conftest.py`. Keep that convention for new tests.
- Never post valid data to `/api/ml/*/feedback` from tests: it writes `data/feedback/` and retrains
  the live models.
- Known bugs are `xfail(strict=True)` tests; when you fix one, remove its marker.
- `tests/__init__.py` must stay (a site-packages package named `tests` otherwise shadows it).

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
