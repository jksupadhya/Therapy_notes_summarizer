# Therapy Notes Summarizer: Project Guide, QA Report and Viva Notes

> Written from the actual source code in this repository (November 2026).
> Every test result below was **executed** on this machine (Windows 11, Python 3.9.12, Node 24.12.0).
> For database field-level details, RAG internals and exact code listings, see
> [TECHNICAL_REPORT.md](TECHNICAL_REPORT.md). This guide is the "explain it simply + prove it works" companion.

---

## Contents

1. [What the project is](#1-what-the-project-is)
2. [Technologies and why each one is used](#2-technologies-and-why-each-one-is-used)
3. [Architecture](#3-architecture)
4. [Folder structure](#4-folder-structure)
5. [File-by-file explanation](#5-file-by-file-explanation)
6. [End-to-end workflow (13 steps)](#6-end-to-end-workflow-13-steps)
7. [Machine learning, explained from the real code](#7-machine-learning-explained-from-the-real-code)
8. [Backend API and database](#8-backend-api-and-database)
9. [QA: what existed, what was added](#9-qa-what-existed-what-was-added)
10. [Test cases](#10-test-cases)
11. [How to run every check](#11-how-to-run-every-check)
12. [Actual execution report](#12-actual-execution-report)
13. [Bugs and gaps found by testing](#13-bugs-and-gaps-found-by-testing)
14. [Changes made for testing](#14-changes-made-for-testing)
15. [Viva questions and answers](#15-viva-questions-and-answers)

---

## 1. What the project is

A web application for therapists. In simple words:

1. The therapist **records or uploads a therapy session** (audio) or pastes a transcript.
2. The app **turns speech into text** (Whisper) and works out **who is speaking** (Therapist or Client).
3. It writes **clinical notes**, SOAP (Subjective, Objective, Assessment, Plan) and BIRP
   (Behavior, Intervention, Response, Plan), using **Random Forest models trained in this project**.
4. It finds **medications, homework and risk words** (for example, suicidal language) in the session.
5. The therapist can **ask questions** about the session ("What did the therapist recommend?") and
   get answers quoted from the transcript (**RAG**: retrieval-augmented generation, here done locally).
6. It also manages **patients, appointments, prescriptions, homework, chat and billing**, and has a
   separate **patient portal**.

**Important design rule:** everything runs on **local models**. Cloud LLMs (Azure OpenAI / OpenAI)
are switched off unless `USE_CLOUD_LLM=true` is set, and API keys alone do not switch them on.

---

## 2. Technologies and why each one is used

| Layer | Technology | Where | Why it was chosen |
|---|---|---|---|
| Frontend | **React 18 + TypeScript** | `frontend/src` | Component-based UI; TypeScript catches type mistakes at build time |
| Frontend build | **Vite 5** | `frontend/vite.config.ts` | Fast dev server; proxies `/api` to the backend so there is one origin (no CORS in dev) |
| Routing | **react-router-dom 6** | `App.tsx` | Separate therapist and patient routes; redirects to `/login` when there is no token |
| Backend | **FastAPI** (Python) | `backend/` | Automatic request validation with **Pydantic**; returns 422 on bad input for free |
| Server | **uvicorn** | `backend/main.py` | ASGI server that runs the FastAPI app |
| Main database | **MongoDB Atlas** (pymongo) | `backend/mongo_db.py` | Flexible JSON-like documents (patients, notes, invoices) with no fixed schema migrations |
| Vector database | **ChromaDB** (persistent, `data/chromadb`) | `backend/rag.py` | Stores transcript chunks and patient profiles as embeddings for semantic search |
| Embeddings | **all-MiniLM-L6-v2** (ONNX, 384-dim, Chroma default) | `rag.py` | Small, runs on CPU, no API key |
| Tokenizer | **tiktoken** `cl100k_base` (optional) | `rag.py` | Counts tokens so chunks are 512 tokens with 64 overlap |
| Speech-to-text | **faster-whisper** (`base`, CPU, int8) | `utils/ai_integration.py` | Accurate offline transcription with word timestamps |
| Audio features | **librosa / pydub** | `ml/speaker_roles.py`, `utils/audio_processor.py` | MFCC voice features for telling two voices apart; audio length/format checks |
| ML | **scikit-learn** (TF-IDF, RandomForest, SGD, LogisticRegression, KMeans) | `ml/` | Classic, explainable models that train in minutes on a laptop |
| Model files | **joblib** | `ml/models/*.joblib` | Saves/loads scikit-learn pipelines |
| Data | **pandas / numpy** | `ml/train_models.py` | Reading the MTS-Dialog CSV files |
| Security | **bcrypt**, **PyJWT** (HS256) | `mongo_db.py`, `security.py` | Password hashing; signed login tokens |
| Config | **python-dotenv** | `backend/__init__.py` | Reads secrets from `.env` (gitignored) |
| Tests (added) | **pytest 8.4.2**, **Vitest 2.1.9** | `tests/`, `frontend/src/__tests__/` | There were no automated tests before; see §9 |

---

## 3. Architecture

```
                 ┌──────────────────────────── Browser ────────────────────────────┐
                 │  React SPA (Vite)                                              │
                 │  Login → Dashboard / Live Voice Chat / Transcript / Summary /   │
                 │  QnA / Appointments / Medications / Billing / Messages          │
                 │  Patient portal: Home / Check-in / Homework / Meds / Chat / Bill│
                 │            all HTTP calls go through src/api.ts                 │
                 └───────────────────────────────┬─────────────────────────────────┘
                                                 │  /api/*  (JSON, multipart for audio)
                                                 ▼
┌──────────────────────────── FastAPI  (backend/__init__.py + apis.py, 67 routes) ─────────────────────────┐
│ security.py (JWT, lockout)     patient_profiles.py (validation, age filters)                            │
│      │                                │                                                                  │
│      ▼                                ▼                                                                  │
│ database.py → mongo_db.py ──► MongoDB Atlas  `therapy_notes` (10 collections)                           │
│ rag.py ─────────────────────► ChromaDB  `therapy_transcripts`, `patient_profiles`  (+ MiniLM embeddings)│
│ utils/ai_integration.py ────► faster-whisper (audio→text), medication / homework / risk extractors      │
│ ml/inference.py ────────────► SOAP / BIRP Random Forest models  (ml/models/*.joblib)                    │
│ ml/speaker_roles.py ────────► Therapist/Client role model (LogReg + Viterbi + MFCC voices)              │
│ ml/realtime_trainer.py ─────► learns clinician corrections, refits RF in seconds                        │
└──────────────────────────────────────────────────────────────────────────────────────────────────────────┘
        Offline:  ml/train_models.py  reads data/MTS-Dialog-main/*.csv  →  writes ml/models/*.joblib
```

The frontend **never** touches the databases directly. Only the backend does.

---

## 4. Folder structure

```
backend/        FastAPI app, routes, DB access, security, RAG, patient profiles
utils/          AI helpers (Whisper, extractors, offline summaries) + audio checks
ml/             training script, inference, real-time trainer, speaker roles, models/
frontend/       React + TypeScript SPA (src/pages, src/components, src/api.ts)
data/           MTS-Dialog dataset (CSV), chromadb/ (generated), feedback/ (generated, private)
samples/        example transcripts (.txt) and recordings (.mp3) used as inputs and in tests
tests/          pytest suite (added)
docs/           TECHNICAL_REPORT.md, this guide
```

---

## 5. File-by-file explanation

Each entry gives: **purpose → main functions → input/output → who calls it → example**.

### 5.1 Backend

**`backend/__init__.py`** (83 lines): builds the app.
- Steps: `load_dotenv()` → create `FastAPI()` → add CORS middleware → `apis.register_routes(app)` →
  if `frontend/dist` exists, serve it and send unknown paths to `index.html` (SPA fallback).
- Called by: `backend/main.py` (uvicorn loads `backend:app`) and the tests (`TestClient(app)`).

**`backend/main.py`** (47 lines): starts the server.
- `ensure_port_free(port)` kills a stale process on the port (Windows), then `main()` runs
  uvicorn on `0.0.0.0:$PORT` (default 8000; `BACKEND_PORT` also works).

**`backend/apis.py`** (~2,000 lines): all HTTP endpoints live in `register_routes(app)`.
- Pydantic models at the top (`LoginRequest`, `RegisterRequest`, `PrescriptionCreate`, `TransactionCreate`…).
- `_check_login(username, password)`: MongoDB user first; otherwise the `.env` admin
  (`APP_USERNAME`/`APP_PASSWORD`, default role therapist).
- `_sync_patient_index()`: re-embeds changed patient profiles into ChromaDB.
- `_profile_answer(question)`: answers patient questions in QnA (named patient, age filters, "which patient…").
- Example: `POST /api/soap {"transcript": "Patient: I can't sleep..."}` → `{"soap": "### SUBJECTIVE\n- I can't sleep..."}`.

**`backend/security.py`** (115 lines)
| Function | Input → Output | Notes |
|---|---|---|
| `create_jwt_token(payload)` | dict → JWT string | HS256, adds `exp` = now + 24 h |
| `decode_jwt_token(token)` | string → dict or `None` | `None` if expired or tampered |
| `get_current_user_from_header(h)` | `"Bearer <jwt>"` → dict or `None` | helper exists but **most endpoints don't call it** (§13) |
| `record_failed_login(u)` / `check_account_lockout(u)` / `reset_failed_login(u)` | username | 5 failures → HTTP 429 for 300 s (in memory) |

**`backend/database.py`** (103 lines): a thin facade. It re-exports the `mongo_db` functions so
`apis.py` can write `db.create_user(...)`, and calls `init_db()`.

**`backend/mongo_db.py`** (1,042 lines): every MongoDB read/write.
- Connection: `get_mongo_uri()`, `init_mongo()`, `get_db()`, `is_connected()`, plus index creation.
- Users: `hash_password` (bcrypt), `verify_password` (bcrypt, or old SHA-256 format), `create_user`
  (raises `ValueError("Username already taken")`), `authenticate_user` (upgrades old hashes to bcrypt).
- Password reset: `store_reset_code`, `verify_and_clear_reset_code`, `reset_user_password` (15 min codes).
- Care data: check-ins, goals (homework), medications, notes, direct messages, appointments
  (`db_check_slot_available` prevents double booking), transactions (invoice numbers), audit log.

**`backend/patient_profiles.py`** (291 lines)
- `normalize_profile(raw, require_core)`: validates age 0–120, DOB `YYYY-MM-DD`, gender list,
  phone characters, and blood group, and computes age from DOB. Raises `ValueError` with a user-facing message.
- `parse_age_filter("patients older than 30")` → `('gt', 30, None)`; `age_matches(age, filter)`.
- `profile_document(user)`: turns a patient into one searchable text for ChromaDB.

**`backend/rag.py`** (534 lines)
| Function | What it does |
|---|---|
| `split_into_chunks(text, 512, 64)` | token-based chunks with overlap |
| `embed_and_store_transcript(text)` | chunks → ChromaDB `therapy_transcripts`, returns `transcript_id` |
| `query_chromadb(q, transcript_id, k)` | vector search inside one transcript |
| `rerank_chunks(q, chunks)` | `0.7 × vector score + 0.3 × word overlap (Jaccard) + 0.03 for short chunks` |
| `apply_guardrails(q, answer)` | warnings for PII questions and "not mentioned" answers |
| `answer_from_chunks(q, chunks)` | **offline answer**: picks the best sentence(s) with MiniLM similarity (0.7) + keywords (0.3), and quotes the speaker |
| `sync_patient_profiles` / `query_patient_profiles` | patient profile collection (content-hash sync) |

### 5.2 Utils

**`utils/ai_integration.py`** (1,468 lines): the AI helpers.
| Function | Input → Output |
|---|---|
| `cloud_llm_enabled()` | env `USE_CLOUD_LLM` → bool (default **False**) |
| `transcribe_audio(path)` | audio file → `"[00:00:38] Therapist: …"` lines (faster-whisper + speaker roles) |
| `generate_summary`, `extract_key_entities`, `summarize_soap/birp/combined` | transcript → text (offline path uses `ml/inference.py`) |
| `extract_medications(text)` | → list of `{name, key, dosage, frequency, route, status, speaker}`; dose read only from that drug's own clause |
| `canonical_med_key(name)` | `"Vomikind-MD 4"` → `"ondansetron"` (for de-duplication) |
| `extract_homework(text)` | therapist directives only → `[{title, category, …}]` |
| `detect_risk_flags(text)` | → `[{category, severity, text, context, recommendation, start_idx, end_idx}]` |

**`utils/audio_processor.py`** (147 lines): `validate_audio_file`, `process_audio_file`,
`get_audio_duration`, `format_duration`.

### 5.3 ML

| File | Purpose | Key functions |
|---|---|---|
| `ml/train_models.py` (472) | Train SOAP and BIRP section classifiers | `prepare_data`, `to_sentences`, `build_model`, `fit_model`, `evaluate`, `save_model`, `set_active`, `train_scheme`, `main` |
| `ml/inference.py` (265) | Build notes from a transcript | `get_summarizer()`, `segment_transcript`, `_soap_rules`, `_birp_rules`, `summarize_to_soap/birp/combined` |
| `ml/realtime_trainer.py` (330) | Learn from clinician corrections | `RealtimeRandomForestTrainer.learn_one`, `get_status` |
| `ml/speaker_roles.py` (579) | Therapist/Client labelling | `RoleLabeler.label_lines`, `label_audio`, `train`, `evaluate`, `get_role_labeler`, `record_feedback`, `retrain_async` |
| `ml/models/` | Saved models | `soap_random_forest.joblib`, `birp_random_forest.joblib` (live), `*_sgd.joblib` (alternative), `speaker_role.joblib`, `active_models.json` |

### 5.4 Frontend

| File | Lines | Purpose |
|---|---|---|
| `main.tsx` | 19 | Mounts `<App/>` inside `AuthProvider`, `SessionProvider`, `BrowserRouter` |
| `App.tsx` | 73 | Routes. No token → only `/login`. Patient role → `/patient/*`; therapist → staff pages |
| `auth.tsx` | 62 | Stores `token, username, name, role` in `localStorage` (`tns_*` keys); `login()` / `logout()` |
| `session.tsx` | 110 | Shared session state (file, transcript, summary, SOAP, BIRP, QnA history); transcript persisted |
| `api.ts` | 705 | Every backend call. `postJSON` + `throwIfFailed` show the server's `detail` message on errors |
| `pages/Login.tsx` | 900 | Staff / patient sign-in, patient registration with profile, forgot password |
| `pages/Dashboard.tsx` | 940 | Patient list, patient chart (profile, homework, meds), audit log |
| `pages/LiveVoiceChat.tsx` | 1,407 | Live recording/upload; chat bubbles per speaker; ⇄ fixes a speaker (feedback); auto-assigns meds & homework |
| `pages/Transcript.tsx` / `Summary.tsx` / `QnA.tsx` | 410 / 851 / 107 | Upload & transcribe, notes (summary, SOAP, BIRP, entities, risk), questions |
| `pages/Appointments`, `MedicationTracker`, `BillingTransactions`, `DoctorMessages`, `LabReport` | | Clinic management screens |
| `pages/patient/*` | | Patient portal: home, check-in, homework, meds, appointments, chat, billing |
| `components/*` | | `Sidebar`, `Layout`, `HomeworkCard`, `PatientProfileCard`, `RiskFlagPanel`, `ReceiptModal`, `ExportToolbar`, `AnswerText` |
| `utils/export.ts` | 241 | PDF print, clipboard, e-mail draft, FHIR JSON export |
| `index.css` | | Design system (CSS variables; see DESIGN.md) |

---

## 6. End-to-end workflow (13 steps)

```
 [1 Login] → [2 Choose patient] → [3 Record/upload audio] → [4 Validate & save file]
     → [5 Whisper transcription] → [6 Speaker roles] → [7 Clean/segment sentences]
     → [8 RF section prediction + rules] → [9 SOAP/BIRP/summary note]
     → [10 Extract meds, homework, risks] → [11 Save to MongoDB]
     → [12 Index in ChromaDB] → [13 Q&A over the session]
```

| # | Step | Implemented? | Where in the code |
|---|---|---|---|
| 1 | Login (JWT issued, lockout after 5 fails) | **Yes** | `POST /api/login`, `security.py` |
| 2 | Pick a patient / patient chart | **Yes** | `GET /api/admin/patients`, `Dashboard.tsx` |
| 3 | Record in browser or upload audio | **Yes** | `LiveVoiceChat.tsx`, `Transcript.tsx` |
| 4 | Validate and store the file | **Yes** | `POST /api/upload` / `/api/transcribe`, `audio_processor.validate_audio_file` → `uploads/` |
| 5 | Speech → text | **Yes** (local faster-whisper `base`) | `ai_integration.transcribe_audio` |
| 6 | Who is speaking | **Yes** | `speaker_roles.RoleLabeler.label_audio` (audio) / `label_lines` (text) |
| 7 | Pre-processing | **Yes** | `inference.segment_transcript`: drops timestamps, small talk, fragments under 3 words |
| 8 | ML prediction | **Yes** | `MLClinicalSummarizer._predict` (RF `predict_proba`) + `_soap_rules` / `_birp_rules` |
| 9 | Note generation | **Yes** | `summarize_to_soap/birp/combined`, `/api/soap`, `/api/birp`, `/api/combined-note`, `/api/summary` |
| 10 | Medications / homework / risk | **Yes** | `extract_medications`, `extract_homework`, `detect_risk_flags`; auto-assign endpoints |
| 11 | Save to the database | **Yes, when the user saves** | `POST /api/patient-notes`, prescriptions, goals |
| 12 | Vector indexing | **Yes** | `/api/transcribe` and `/api/ingest` call `rag.embed_and_store_transcript` |
| 13 | Question answering | **Yes, local**; cloud LLM path exists but is **off** | `POST /api/qna` → `rag.answer_from_chunks` |

**Not implemented** (so don't claim them in a viva): real payment gateway (billing only records
status/method), sending SMS/e-mail (the reset code is returned in the API response instead, see §13 #0, and
`openEmailDraft` only opens a mail draft), per-request token checks on most endpoints, live streaming transcription to the server.

### Trace: one request, step by step (`POST /api/soap`)

```
Summary.tsx → api.soap(transcript) → fetch POST /api/soap
  → FastAPI validates {transcript: str}   (missing → 422)
  → ai_integration.summarize_soap(transcript)
      → cloud_llm_enabled()? no → ml.inference.get_summarizer().summarize_to_soap(transcript)
          → segment_transcript: "Patient: I have not been sleeping well at night." → ('patient', sentence)
          → RF predict_proba → {Subjective: .71, Plan: .12, ...}
          → _soap_rules: speaker is patient → Subjective (conf ≥ 0.85)
          → _section_text: best ≤ 5 sentences per section, in spoken order; empty → "Nothing in this
            transcript was identified for this section."
  ← {"soap": "### SUBJECTIVE\n- I have not been sleeping well at night.\n### OBJECTIVE ..."}
```

---

## 7. Machine learning, explained from the real code

### 7.1 The data

`data/MTS-Dialog-main/Main-Dataset/`: doctor–patient conversations, each labelled with a clinical
**section header** (`CC`, `GENHX`, `EXAM`, `PLAN`, …).

| File | Rows (dialogues) | Used as |
|---|---|---|
| `MTS-Dialog-TrainingSet.csv` | 1,201 | training |
| `MTS-Dialog-ValidationSet.csv` | 100 | validation |
| `MTS-Dialog-TestSet-1-MEDIQA-Chat-2023.csv` | 200 | test 1 |
| `MTS-Dialog-TestSet-2-MEDIQA-Sum-2023.csv` | 200 | test 2 |

Columns: `ID, section_header, section_text, dialogue`.

### 7.2 Training, line by line (`ml/train_models.py`)

1. **Header → section map** (`_SOAP`, `_BIRP`, `LABEL_MAPS`):
   `cc, genhx, ros… → Subjective`, `exam, labs, imaging → Objective`,
   `assessment, diagnosis → Assessment`, `plan, medications, disposition… → Plan`.
   This is the **labelling trick**: every sentence of a dialogue inherits its header's section.
2. **`split_utterances(text)`** splits on speaker labels (`Doctor:`, `Patient:`, `Guest_family:` …),
   squeezes spaces, and **drops pieces shorter than 8 characters** (e.g. "Ok.").
3. **`to_sentences(df, scheme)`** produces `(text, label)` rows, skips unknown headers, and drops duplicates.
4. **`prepare_data(scheme)`** = training sentences **+ clinician corrections** from
   `data/feedback/<scheme>_feedback.jsonl`, plus the official validation and test sets (if a set
   is missing, 20% of training is held out with `train_test_split(..., stratify=label)`).
5. **`build_model("rf")`**, a scikit-learn `Pipeline`:
   - `TfidfVectorizer(ngram_range=(1,2), sublinear_tf=True, min_df=2, max_features=10000)`: turns a
     sentence into numbers; single words and word pairs; a word must appear in ≥2 sentences; `log(tf)`.
   - `RandomForestClassifier(n_estimators=300, class_weight="balanced_subsample", min_samples_leaf=2,
     random_state=42)`: 300 decision trees; each tree sees a bootstrap sample; rare sections are
     up-weighted inside every sample; leaves need ≥2 sentences (less over-fitting); fixed seed means
     the same result every run.
6. **`train_sequence`** grows the forest in stages (10, 25, 50 … 300 trees) with `warm_start`, and
   prints validation accuracy, macro-F1 and the **out-of-bag** score at each stage.
7. **`evaluate(model, df)`** → `accuracy` and **balanced (macro) F1**. Macro-F1 averages over sections,
   so a weak rare section can't hide behind a strong common one.
8. **`explain_model`** prints the classification report, confusion matrix, top words
   (`feature_importances_`) and example predictions.
9. **`save_model`** writes to a `.tmp` file then renames it (a crash can't leave a half-written model);
   **`set_active`** records the live file in `active_models.json` (Random Forest by default, `--live`).

Command: `python ml/train_models.py` (options `--model auto|rf|sgd`, `--live rf|sgd|best`).

### 7.3 Results (Random Forest, the live model)

| Scheme | Validation accuracy | Validation macro-F1 | MEDIQA-Chat accuracy | MEDIQA-Sum accuracy |
|---|---|---|---|---|
| SOAP | 0.795 | 0.295 | 0.832 | 0.834 |
| BIRP | 0.687 | 0.412 | 0.709 | 0.671 |

**Honest reading:** accuracy is high because most sentences are Subjective/Behavior. Macro-F1 is low,
so the rare sections (Assessment, Intervention, Plan) are weak for the model alone. That is why
`inference.py` adds **rules** (§7.4). The test `test_held_out_accuracy` checks accuracy on test set 2
stays ≥ 0.80 (SOAP) / ≥ 0.66 (BIRP).

### 7.4 Inference (`ml/inference.py`)

- `get_summarizer()` loads models **once** and reloads only if the file's modification time changes.
- `segment_transcript`: reads `[time] Speaker: text`, maps the speaker to patient/clinician, splits
  sentences, and keeps a sentence if it has ≥3 words and is clinical (vitals/meds/diagnosis) or not
  small talk.
- `_soap_rules` (applied after the model's guess):
  patient's words → Subjective; clinician's question → dropped; vitals → Objective;
  meds/follow-up → Plan; diagnosis words → Assessment; model unsure (<0.45) → keep only if a keyword fits.
- `_birp_rules`: patient → Behavior/Response; meds/follow-up → Plan; clinician → Intervention.
- **Never invents findings**: an empty section says *"Nothing in this transcript was identified for
  this section."*

### 7.5 Real-time learning (`ml/realtime_trainer.py`)

`POST /api/ml/realtime/feedback {text, label}` → saved to `data/feedback/soap_feedback.jsonl` →
Random Forest refit (about 2–5 s) → hot-swapped.

### 7.6 Speaker roles (`ml/speaker_roles.py`)

- Features: TF-IDF of the turn + hand-made cues (`RoleCueFeatures`: question marks, "I feel", "let's try"…).
- Classifier: `LogisticRegression` gives P(Therapist) per turn.
- **Viterbi decoding** picks the most likely Therapist/Client sequence for the whole session
  (people often speak several turns in a row, so the app never labels by line position).
- For audio: Whisper word timestamps → turns; **MFCC + KMeans(2)** groups the two voices.
- `label_lines(text)`: written labels are kept; unlabelled lines are decided by the model.
- Metrics (3,417 test turns): **95.82%** text + sequence, 94.21% text only, 91.95% "just alternate" baseline.

---

## 8. Backend API and database

### 8.1 Authentication flow

```
POST /api/login {username, password, portal}
  → check_account_lockout (429 if 5 recent failures)
  → _check_login: MongoDB bcrypt check, else .env admin
  → fail: record_failed_login → 401 "Invalid username or password. Attempts remaining: n/5"
  → portal mismatch (patient on staff portal or vice versa) → 403
  → JWT {sub, username, name, role, exp=24h} → {token, username, name, role}
Frontend: auth.tsx saves it in localStorage; App.tsx shows routes for that role.
```

Registration (`POST /api/register`): name, username and password are required (400). Roles therapist/admin/doctor
are refused (**403**, logged as `UNAUTHORIZED_REGISTRATION_ATTEMPT`). Patients need age or DOB,
gender and phone (400 otherwise). A duplicate username → 400. The account is created with role forced to `patient`.

### 8.2 All endpoints (67 in `apis.py` + `/health`)

| Area | Endpoints |
|---|---|
| Health/Auth | `GET /health` · `POST /api/login` · `POST /api/register` · `GET /api/me` · `POST /api/auth/forgot-password` · `POST /api/auth/reset-password` |
| Admin | `GET /api/security/audit-logs` · `GET /api/admin/patients` · `PUT /api/patients/{username}/profile` |
| AI / notes | `POST /api/summary` · `/api/entities` · `/api/soap` · `/api/birp` · `/api/combined-note` · `/api/lab-report` · `/api/note-assist` · `/api/risk-flags` · `/api/medications` |
| Audio / RAG | `POST /api/transcribe` · `/api/upload` · `/api/ingest` · `/api/qna` |
| Appointments | `GET/POST /api/appointments` · `PUT/DELETE /api/appointments/{id}` · `GET /api/appointments/booked-slots` · `GET /api/appointments/match` · `POST /api/appointments/{id}/link` · `GET/POST /api/patient/appointments` |
| Check-ins | `GET/POST /api/patient/checkins` · `GET /api/therapist/checkins` |
| Homework | `GET/POST /api/patient/goals` · `POST /api/patient/goals/{id}/toggle` · `DELETE /api/patient/goals/{id}` · `POST /api/homework/auto-assign` |
| Medications | `GET /api/patient/medications` · `GET/POST /api/prescriptions` · `POST /api/prescriptions/auto-assign` · `PUT/DELETE /api/prescriptions/{id}` |
| Saved notes | `GET/POST /api/patient-notes` · `GET/PUT/DELETE /api/patient-notes/{id}` |
| Chat | `GET /api/chat/threads` · `GET /api/chat/messages` · `POST /api/chat/message` · `POST /api/chat/read` |
| Billing | `GET/POST /api/transactions` · `GET/PUT/DELETE /api/transactions/{id}` |
| ML | `POST /api/ml/speaker-roles/label` · `/feedback` · `GET /status` · `GET /api/ml/realtime/status` · `POST /api/ml/realtime/feedback` · `/start-stream` · `/stop-stream` · `/predict` |

**Error codes used:** 400 bad input · 401 wrong login · 403 forbidden role/portal · 404 not found ·
409 appointment slot taken · 422 Pydantic validation (wrong type or missing field) · 429 locked out ·
500 database not ready / unexpected error.

### 8.3 MongoDB collections (database `therapy_notes`; live counts when tested)

| Collection | Docs | Holds | Main CRUD functions |
|---|---|---|---|
| `users` | 5 | `id, username, password_hash (bcrypt), name, role, email, profile{age, gender, phone…}, created_at` | `create_user`, `authenticate_user`, `update_patient_profile` |
| `patient_medications` | 8 | `id, username, medication_name, dosage, frequency, instructions, prescribed_by, created_at` | `add/update/delete_patient_medication` |
| `patient_goals` | 10 | homework: `id, username, title, category, status, due_date, assigned_by, source` | `add/toggle/delete_patient_goal` |
| `patient_notes` | 3 | saved SOAP/BIRP notes per patient | `save/get/update/delete_patient_note` |
| `patient_checkins` | 2 | mood score, sleep quality, stress level, notes | `add_patient_checkin` |
| `appointments` | 3 | date, time, type, status, session link | `db_create_appointment`, `db_check_slot_available` |
| `direct_messages` | 3 | sender, recipient, patient, message, read flag | `send_direct_message`, `mark_messages_read` |
| `transactions` | 3 | `invoice_number, amount, currency, payment_status, payment_method, paid_at…` | `create_transaction`, `update_transaction_status`, `delete_transaction` |
| `security_audit_logs` | 155 | `event_type, username, role, details, created_at` | `log_security_event` |
| `password_resets` | 0 | short-lived reset codes | `store_reset_code`, `verify_and_clear_reset_code` |

**ChromaDB:** `therapy_transcripts` (62 chunks) and `patient_profiles` (3 documents, cosine).

---

## 9. QA: what existed, what was added

**Before this work:** no test framework, no `tests/` folder, no `npm test`, no lint config. Only
manual scripts. So "use the existing framework" meant picking the **standard** tools for this stack:

| Need | Tool | Reason |
|---|---|---|
| Python unit + API tests | **pytest** + FastAPI `TestClient` | FastAPI's own recommended way; runs the real app in-process with no server needed |
| React/TS tests | **Vitest** | Uses the same Vite config and TypeScript setup, so nothing new to configure |
| Lint | `tsc --noEmit` (frontend), `ruff` (Python, already installed) | No new linters added |

**Test types and where they are:**

| Type | Marker / folder | Needs |
|---|---|---|
| Unit | `-m unit` → `tests/test_unit_*.py` | nothing (pure functions) |
| ML | `-m ml` → `tests/test_ml_models.py` | trained models in `ml/models` |
| Integration (API + DB) | `-m integration` → `tests/test_api_*.py` | MongoDB Atlas (`.env`); skipped automatically if unreachable |
| Frontend unit | `frontend/src/__tests__/*.test.ts` | nothing (`fetch` is mocked) |
| End-to-end | API-level flows inside the integration tests (register → login → note → … → delete) | see "not executed" below |

**Safety of integration tests:** every record uses a username `pytest_<run-id>_…`, and `conftest.py`
deletes all of them from **all 10 collections** and from ChromaDB at the end. Verified after the run:
0 leftover `pytest_` documents, ChromaDB counts unchanged (62/3), model files untouched, speaker
feedback file unchanged (6 rows). Tests never call the feedback endpoints with valid data, so they
never retrain or change the live models.

**Known bugs are written as `xfail(strict=True)` tests.** They document the bug and pass while it
exists. Once someone fixes the code, they turn into a failure ("XPASS"), which reminds you to
remove the marker.

---

## 10. Test cases

| ID | Area | Test case | Expected | Test |
|---|---|---|---|---|
| AUTH-01 | Login | correct patient credentials, patient portal | 200, role `patient`, token | `test_login_success` |
| AUTH-02 | Login | wrong password | 401 + "Invalid username or password" | `test_login_wrong_password` |
| AUTH-03 | Login | patient on therapist portal | 403 | `test_patient_cannot_use_staff_portal` |
| AUTH-04 | Lockout | 6 wrong logins | 5×401 then 429 | `test_lockout_after_five_failed_logins` |
| AUTH-05 | JWT | create → decode; tampered; no "Bearer" | payload / None / None | `test_unit_security.py` |
| AUTH-06 | Passwords | stored as bcrypt; old SHA-256 still verifies | `$2…` hash | `test_password_stored_as_bcrypt`, `test_legacy_sha256_hash_still_verifies` |
| REG-01..06 | Registration | blank fields, staff role, missing profile, age 200 | 400 / 403 | `test_register_validation` (6 cases) |
| REG-07 | Registration | duplicate username | 400 "already taken" | `test_duplicate_username_rejected` |
| PROF-01..10 | Profile | validation, DOB→age, age filters | see file | `test_unit_patient_profiles.py` |
| NOTE-01 | SOAP | short transcript | SUBJECTIVE + vitals in Objective | `test_soap_endpoint` |
| NOTE-02 | BIRP / combined / summary | sample session | sections present | `test_birp_endpoint`, `test_combined_and_summary_endpoints` |
| NOTE-03 | Validation | `/api/soap` with `{}` | 422 | `test_missing_transcript_field_is_422` |
| NOTE-04 | Saved notes | create → get → list → edit → delete → 404 | all succeed | `test_patient_note_crud` |
| ML-01 | Training helpers | split, label map, to_sentences, RF config, evaluate | exact values | `test_ml_models.py` |
| ML-02 | Live model | RF is live; same instance reused | `RandomForestClassifier` | `test_random_forest_is_live` |
| ML-03 | Prediction | probabilities sum to 1; patient complaint → Subjective | ✓ | `test_prediction_probabilities` |
| ML-04 | No invention | no assessment in input → empty-section text | `EMPTY` | `test_soap_note_sections` |
| ML-05 | Accuracy floor | test set 2 accuracy | SOAP ≥ 0.80, BIRP ≥ 0.66 | `test_held_out_accuracy` |
| ML-06 | Speakers | labels kept, unlabelled filled, CRLF, end marker | Therapist/Client/… | `test_speaker_labels_kept_and_filled_in` |
| MED-01 | Meds | two drugs in one sentence keep their own doses | 650 mg / 4 mg | `test_each_drug_gets_its_own_dose` |
| MED-02 | Meds | misheard names, inhaler puffs, stopped drug | corrected / discontinued | `test_unit_extraction.py` |
| MED-03 | Prescriptions API | create → list → update → delete → 404 | ✓ | `test_prescription_crud` |
| MED-04 | Auto-assign | session text → 3 meds, ibuprofen skipped; second call adds 0 | no duplicates | `test_auto_assign_prescriptions` |
| HW-01 | Homework | only therapist directives, no questions/scheduling | 1 item | `test_homework_only_from_therapist_directives` |
| HW-02 | Homework API | assign → toggle → delete; validation; unknown patient 404 | ✓ | `test_api_patient_care.py` |
| HW-03 | Auto-assign | sample session → 3 items, then 0 | ✓ | `test_homework_auto_assign` |
| RISK-01 | Risk | "ending my life" | critical flag | `test_risk_flag_for_suicidal_language` |
| RAG-01 | Chunking | 1,500 words → ≥3 chunks ≤512 tokens with overlap | ✓ | `test_unit_rag.py` |
| RAG-02 | Rerank | formula 0.7/0.3/+0.03 | exact | `test_rerank_formula` |
| QNA-01 | Offline answer | "What did the therapist recommend…" | quotes the therapist | `test_offline_answer_quotes_the_right_sentence` |
| QNA-02 | End-to-end QnA | ingest → ask → unrelated question → "not mentioned" | ✓ (embeddings removed after) | `test_qna_over_ingested_session` |
| QNA-03 | Patient search | "which patient works as a librarian", "older than 40" | test patient named | `test_qna_finds_patient_by_profile`, `test_qna_age_filter` |
| CHAT-01 | Chat | send → list → mark read; empty message 400 | ✓ | `test_chat_send_read_list`, `test_chat_empty_message` |
| BILL-01 | Billing | create invoice → get → mark paid (UPI) → list → delete → 404 | ✓ | `test_invoice_lifecycle` |
| BILL-02 | Billing | amount "lots" | 422 | `test_invoice_amount_must_be_number` |
| APPT-01 | Appointments | book → same slot 409 → booked-slots → delete → 404 | ✓ | `test_appointment_create_conflict_delete` |
| CHK-01 | Check-ins | submit → list; mood "great" → 422 | ✓ | `test_checkin_*` |
| DB-01 | Audit | registration is logged | `REGISTRATION` event | `test_audit_log_records_actions` |
| LLM-01 | Local only | keys present but `USE_CLOUD_LLM` unset | cloud disabled | `test_cloud_llm_is_off_even_with_keys` |
| FE-01 | Transcript parser | CRLF, timestamps, markers, unique ids | ✓ | `transcript.test.ts` |
| FE-02 | Phonetic fixes | drug names, nested PRN, stable when run twice | ✓ | `transcript.test.ts` |
| FE-03 | API client | JSON body, server error text shown, non-JSON error | ✓ | `api_and_profile.test.ts` |
| FE-04 | Ages | birthday passed / not yet; DOB beats stored age | ✓ | `api_and_profile.test.ts` |

---

## 11. How to run every check

```powershell
# one-time
python -m pip install -r requirements-dev.txt
cd frontend; npm install; cd ..

# Python: all tests / by type
python -m pytest
python -m pytest -m unit
python -m pytest -m ml
python -m pytest -m integration        # needs MongoDB Atlas in .env

# Frontend
cd frontend
npm test            # vitest run
npm run lint        # tsc --noEmit
npm run build       # tsc && vite build
cd ..

# Python lint and byte-compile
ruff check backend utils ml tests --select F
python -m py_compile backend/__init__.py backend/apis.py backend/main.py backend/rag.py `
  utils/__init__.py utils/ai_integration.py utils/audio_processor.py `
  ml/inference.py ml/train_models.py ml/realtime_trainer.py ml/speaker_roles.py

# ML (retrains models: takes minutes and changes ml/models)
python ml/train_models.py; python ml/inference.py
python ml/speaker_roles.py samples/sample_therapy_anxiety_session.mp3
```

---

## 12. Actual execution report

Run on 22 Nov 2026. Each command was executed, and the result shown is its real output.

| Check | Command | Result |
|---|---|---|
| Python unit + ML | `pytest -m "unit or ml"` | **77 passed, 3 xfailed** (45.9 s) |
| Python integration | `pytest -m integration` | **52 passed, 6 xfailed** (after two test fixes, see below) |
| **Python full suite** | `pytest` | **129 passed, 9 xfailed, 0 failed** (86.2 s) |
| Frontend unit | `npx vitest run` | **15 passed** (2 files, 1.3 s) |
| TypeScript lint | `npm run lint` | **0 errors** |
| Production build | `npm run build` | **success**, 419 kB JS (116 kB gzip), built in 2.1 s |
| Python byte-compile | `py_compile …` | **OK** |
| Python lint (real errors, `F` rules) | `ruff --select F` | **55 findings**: 52 unused imports, 2 unused variables (`apis.py:1195`, `audio_processor.py:99`), 1 duplicate class (`apis.py:254`). New test files: 0 |
| Python lint (all rules in the user's global ruff config) | `ruff check` | 605 style findings (no project config; mostly style rules). Not changed |
| Side effects | DB/Chroma/model checks | 0 `pytest_` docs left; Chroma 62/3; models untouched |

**A failure during development, reported honestly:** the first integration run gave
**1 failed, 50 passed**. `test_booked_slots_bad_date` expected 400 for `date=tomorrow`, but the
code only rejects an *empty* date. My assumption was wrong, not the code, so the test was corrected
to check the real behaviour (empty → 400, missing → 422), and the missing format check is now
recorded as an xfail gap. Later, `test_forgot_password_unknown_user` failed (422) because I sent `username`; the real request field is `identifier`. Fixed in the test.

**Not executed, and why:**
| Item | Reason |
|---|---|
| Browser end-to-end tests (Playwright/Cypress clicking through the UI) | No browser E2E framework in the project; adding one is a larger decision. API-level flows cover the same backend paths |
| Audio transcription test (`/api/transcribe` with an `.mp3`) | `ffmpeg` is not installed here (pydub warns "Couldn't find ffmpeg"), and Whisper on CPU is slow; `python ml/speaker_roles.py samples/…mp3` remains the manual check |
| Full retraining (`python ml/train_models.py`) | Overwrites the live models; it was run earlier in this project (metrics in §7.3), not repeated here. Tests check the saved models instead |
| Valid speaker/realtime feedback through the API | Would write private feedback and retrain the live models; only the input-validation path is tested |
| Password reset e-mail/SMS | Not implemented in the code |
| Cloud LLM path | Disabled by design (`USE_CLOUD_LLM=false`) |

---

## 13. Bugs and gaps found by testing

| # | Severity | Finding | Evidence |
|---|---|---|---|
| 0 | **Critical (security)** | `POST /api/auth/forgot-password` **returns the 6-digit reset code in the HTTP response** (`'code': code`) and sends no e-mail, although the message says "Verification code sent". Anyone who knows a username can reset that account's password | `backend/apis.py` ~line 1094; `test_forgot_password_does_not_leak_code` (xfail): the live response contained `"code": "339668"` |
| 1 | **High (security)** | Most endpoints don't check the JWT. Anyone who can reach the API can read patient lists, notes and invoices | `test_patient_list_requires_login` (xfail); `get_current_user_from_header` is unused by routes |
| 2 | **High (security)** | `JWT_SECRET` falls back to a hard-coded default if `.env` doesn't set it | `backend/security.py` |
| 3 | Medium | Old fallback password hash uses **one fixed salt** for everyone (`tns_therapy_salt_2026`) and a plain `==` compare. It is upgraded to bcrypt on next login | `mongo_db.verify_password`, `test_legacy_sha256_hash_still_verifies` |
| 4 | Medium | Prescriptions can be created for a username that doesn't exist | `test_prescription_for_unknown_patient` (xfail) |
| 5 | Medium | Negative invoice amounts are accepted | `test_invoice_negative_amount` (xfail) |
| 6 | Low | Check-in `mood_score` has no 1–10 range | `test_checkin_mood_out_of_range` (xfail) |
| 7 | Low | `booked-slots` doesn't validate the date format | `test_booked_slots_bad_date_format` (xfail) |
| 8 | Low | QnA: "under the age of 18" is read as *age = 18*; "30 or older" isn't understood | 2 xfails in `test_unit_patient_profiles.py` |
| 9 | Low | Risk flag `context` can cut off the matched words when the match is near the start | `test_risk_flag_context_contains_the_match` (xfail) |
| 10 | Low (code quality) | `PrescriptionUpdate` is defined twice (`apis.py:242` and `:254`). The second has every field the first has, so behaviour is unaffected; the first is dead code | ruff F811 |
| 11 | Info | Login lockout counters live in memory, so a restart clears them and they aren't shared between workers | `security.py` |

None of these were fixed: the task was to test without changing behaviour. Each xfail test is ready to
confirm a fix.

---

## 14. Changes made for testing

| File | Change | Why |
|---|---|---|
| `tests/` (new: `__init__.py`, `conftest.py`, 7 test files) | pytest suite | No tests existed. `__init__.py` is needed because a third-party package called `tests` in site-packages otherwise shadows this folder |
| `pytest.ini` (new) | test paths + `unit` / `ml` / `integration` markers | Run each test type separately |
| `requirements-dev.txt` (new) | pytest, httpx, ruff | Test tools kept out of the runtime requirements |
| `frontend/src/__tests__/*.test.ts` (new) | Vitest tests | Frontend had no tests |
| `frontend/package.json` | `vitest` devDependency; scripts `test`, `lint` | Standard commands |
| `frontend/src/pages/LiveVoiceChat.tsx` | added `export` to `correctClinicalPhonetics`, `parseTranscriptLines` | So tests can import them. **Only the keyword was added**; logic is unchanged |
| `frontend/src/pages/Login.tsx` | added `export` to `ageFromDob` | Same reason |

No application logic was changed, and no files were deleted.

---

## 15. Viva questions and answers

**Q1. What problem does your project solve?**
Therapists spend a lot of time writing notes after each session. The app transcribes the session and
drafts SOAP/BIRP notes, lists medications and homework, flags risk words, and answers questions about
the session. The therapist reviews and saves the result.

**Q2. Why React and FastAPI?**
React makes reusable UI components; TypeScript catches errors before running. FastAPI checks every
request against a Pydantic model automatically (wrong type → 422) and is fast and easy to test with `TestClient`.

**Q3. Why two databases?**
MongoDB stores normal records (users, notes, invoices). ChromaDB stores **embeddings** (number vectors) of
transcript chunks and patient profiles, so we can search by **meaning**, not just exact words.

**Q4. What is RAG in your project?**
Retrieval-augmented generation: first **retrieve** the most relevant transcript chunks from ChromaDB,
then build the answer from them. Our answer step is local: it picks the best sentence with MiniLM
similarity + keyword overlap and quotes who said it. So answers come from the session, not from imagination.

**Q5. Why chunks of 512 tokens with 64 overlap?**
Small chunks give precise search results; the overlap keeps a sentence that crosses a boundary in both chunks.

**Q6. What is TF-IDF?**
Term Frequency × Inverse Document Frequency. A word gets a high score if it's frequent in this
sentence but rare overall. "the" scores low; "prescribed" scores high. We use single words and pairs ("blood pressure").

**Q7. Explain Random Forest simply.**
Many decision trees, each trained on a random sample of the data and random features. Each tree votes on
the section; the majority wins. Many slightly different trees together make fewer mistakes than one tree (less over-fitting).

**Q8. Why `class_weight="balanced_subsample"`?**
Most sentences are Subjective. Without weighting, the model would predict Subjective nearly always. Balancing
gives rare sections (Assessment, Plan) more weight inside every tree's sample.

**Q9. Your accuracy is 83% but macro-F1 is only 0.30. Explain.**
Accuracy counts all sentences, so the large Subjective class dominates. Macro-F1 averages each section equally,
so it shows the rare sections are weak. That's why we add clinical rules (vitals → Objective, meds → Plan).

**Q10. Where does the training data come from and how are labels made?**
MTS-Dialog (MEDIQA 2023). Each dialogue has a section header; we map headers to SOAP/BIRP sections, and each
sentence of the dialogue inherits that label.

**Q11. How do you know who is speaking?**
For text: a logistic-regression model scores each line as therapist-like or client-like, and the **Viterbi
algorithm** chooses the most likely sequence for the whole conversation. For audio we also group the two voices
with MFCC features and KMeans. Accuracy is 95.8% vs a 92% "just alternate" baseline.

**Q12. Does it use ChatGPT/Azure OpenAI?**
No. The code exists but is off unless `USE_CLOUD_LLM=true`. Whisper, the Random Forest models, MiniLM and the
extractors all run locally. A test checks that keys alone don't switch the cloud path on.

**Q13. How are passwords stored?**
bcrypt hashes (salted, slow on purpose). Old SHA-256 hashes are upgraded to bcrypt when that user logs in.

**Q14. How does login security work?**
JWT tokens (HS256, 24-hour expiry), a lockout after 5 wrong attempts (HTTP 429 for 5 minutes), and portal
separation (a patient can't use the staff portal, 403). Weakness: most endpoints don't verify the token
yet (found by testing, §13).

**Q15. How do you prevent the model from inventing findings?**
Notes only contain sentences from the transcript. A section with nothing becomes *"Nothing in this transcript was
identified for this section."* A test checks that.

**Q16. How is medication extraction accurate when two drugs are in one sentence?**
The dose and frequency are read only from that drug's own clause. In "Take Dolo 650 when fever comes and
Vomikind-MD 4 for vomiting", Dolo gets 650 mg and Vomikind gets 4 mg. Brand names map to one generic key to avoid duplicates.

**Q17. What testing did you do?**
138 Python tests (unit, ML, API integration with a real database) and 15 frontend tests, plus a TypeScript
type-check, a production build and lint. Result: 129 passed, and the 9 expected failures document known bugs.

**Q18. What is an xfail test?**
A test that is **expected to fail** because of a known bug. With `strict=True`, it reports a problem once the bug
is fixed, so the marker gets removed. It documents bugs without hiding them.

**Q19. How do tests avoid damaging real data?**
Test users are named `pytest_<random-id>_…`, and at the end every record with that prefix is deleted from all
collections and from ChromaDB. We checked that 0 such records remain.

**Q20. What's the difference between unit and integration tests here?**
Unit tests call one function with no database (e.g. `parse_age_filter`). Integration tests send real HTTP
requests through FastAPI to MongoDB (e.g. create → pay → delete an invoice).

**Q21. What would you improve next?**
Verify the JWT on every protected endpoint, require a real `JWT_SECRET`, add range checks (amount ≥ 0,
mood 1–10, valid dates), add browser E2E tests, and collect more labelled Assessment/Intervention data to raise macro-F1.

**Q22. What happens when a clinician corrects a note section?**
The correction is saved to a feedback file, the Random Forest is refit in a few seconds, and the new model is
loaded automatically (inference reloads when the file's modification time changes). Corrections are also
included in the next full training.

**Q23. Why save models via a temp file?**
If the program crashes mid-write, the live model file stays complete; the temp file is renamed only after it's fully written.

**Q24. How does double-booking prevention work?**
Before creating an appointment, `db_check_slot_available(date, time)` checks for an active appointment in that
slot; if one exists the API returns **409 Conflict**. Tested in APPT-01.

**Q25. What is Pydantic doing for you?**
It defines the shape of each request (`TransactionCreate.amount: float`). If the client sends `"amount": "lots"`,
FastAPI returns 422 before our code runs (tested in BILL-02).
