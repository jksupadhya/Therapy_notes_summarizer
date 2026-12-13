# Therapy Notes Summarizer — Technical Report

> System architecture, databases (MongoDB Atlas + ChromaDB vector store), RAG pipeline,
> ML models, APIs and code. Figures marked **(live)** were read from the running system on
> 2026-11-22 (code excerpts are copied from the current source).

---

## 1. Overview

Therapy Notes Summarizer helps clinicians document therapy sessions. It:

1. **Transcribes** session audio (offline faster-whisper) and labels every turn as
   **Therapist** or **Client** with a start timestamp — `[00:00:38] Therapist: ...`.
2. **Generates clinical notes** — summary, SOAP, BIRP, key entities, risk flags — with
   **locally trained ML models** (Random Forest). No cloud LLM is used.
3. **Answers questions (QnA)** over session transcripts and patient records using
   **Retrieval-Augmented Generation (RAG)** on **ChromaDB**.
4. **Manages the practice** — patient profiles, appointments, prescriptions (auto-extracted
   from sessions), therapy homework, check-ins, secure messaging, billing and an audit log —
   stored in **MongoDB Atlas**.

There are two portals:

* **Therapist:** Dashboard, Live Voice Chat, Transcript, Summary, QnA, Prescriptions, Notes, Billing.
* **Patient:** Home, Appointments, Medications, Homework, Check-ins, Chat, Billing.

---

## 2. Technology stack

| Layer | Technology |
|---|---|
| Frontend | React 18, TypeScript 5, Vite 5, React Router 6 (SPA) |
| Backend | Python, FastAPI, Uvicorn, Pydantic |
| Operational DB | **MongoDB Atlas** (cloud) via `pymongo` — database `therapy_notes` |
| Vector DB | **ChromaDB 1.5.9** `PersistentClient` at `data/chromadb/` (in-memory fallback) |
| Embeddings | Chroma `DefaultEmbeddingFunction` — **all-MiniLM-L6-v2** (ONNX, 384-dim, local) |
| Tokenizer | `tiktoken` `cl100k_base` (optional; falls back to word split) |
| Cloud LLM | **Not used.** Azure OpenAI / OpenAI are switched off (`USE_CLOUD_LLM=false`, the default); keys in `.env` are ignored |
| Speech-to-text | `faster-whisper` (`base`, CPU, int8, word timestamps), runs locally |
| ML | scikit-learn (TF-IDF, Logistic Regression, SGD, Random Forest), numpy/scipy, joblib |
| Security | bcrypt password hashing, PyJWT (HS256), account lockout, audit log |
| Deployment | Docker / docker-compose (port 8000, `./data` volume persisted) |

---

## 3. Architecture

```mermaid
flowchart LR
  subgraph Browser
    UI[React SPA<br/>Vite :5173]
  end
  subgraph Backend[FastAPI :8000]
    API[apis.py<br/>REST endpoints]
    AI[utils/ai_integration.py<br/>transcribe · notes · meds · homework]
    RAG[backend/rag.py<br/>chunk · embed · retrieve · rerank]
    ML[ml/<br/>speaker roles · SOAP/BIRP models]
    PP[patient_profiles.py]
  end
  UI -- "/api/* (Vite proxy)" --> API
  API --> AI --> ML
  API --> RAG
  API --> PP
  API <--> MDB[(MongoDB Atlas<br/>therapy_notes)]
  RAG <--> CH[(ChromaDB<br/>data/chromadb)]
  AI -. disabled .-> AZ[Cloud LLM<br/>USE_CLOUD_LLM=false]
```

* The frontend talks to the backend **only over HTTP** (`frontend/src/api.ts`). In development
  Vite proxies `/api` and `/health` to `http://127.0.0.1:8000`, so no CORS is needed.
* **Fully local:** every AI path runs on local models — Whisper, the speaker-role model, the Random Forest
  note models, MiniLM embeddings and the offline extractors. Cloud LLMs are off by default (`cloud_llm_enabled()`). `chromadb`
  and `tiktoken` are optional imports.

### Source layout

```
backend/   __init__.py (app, CORS, dotenv) · main.py (uvicorn) · apis.py (routes)
           mongo_db.py / database.py (MongoDB) · rag.py (ChromaDB) · security.py (JWT)
           patient_profiles.py (profile validation + RAG documents)
utils/     ai_integration.py (AI helpers) · audio_processor.py
ml/        speaker_roles.py · train_models.py · inference.py · realtime_trainer.py · models/
frontend/  src/api.ts · App.tsx · auth.tsx · session.tsx · pages/ · components/ · index.css
data/      chromadb/ (vector store) · feedback/ (clinician corrections, gitignored)
```

---

## 4. MongoDB Atlas (operational database)

### 4.1 Connection

`MONGODB_URI` and `MONGODB_DB_NAME` (default `therapy_notes`) come from `.env`. On startup the
backend pings the cluster, creates indexes and seeds demo data into empty collections. If the
connection fails, it retries later instead of crashing.

```python
# backend/mongo_db.py
def init_mongo() -> bool:
    """Initialize connection to MongoDB Atlas, create indexes and seed default clinical data."""
    global _client, _db, _is_connected, _last_failed_at
    uri = get_mongo_uri()
    if not uri:
        _is_connected = False
        return False

    try:
        from pymongo import MongoClient

        log.info("[MongoDB Atlas] Connecting to cluster...")
        _client = MongoClient(uri, serverSelectionTimeoutMS=10000, connectTimeoutMS=10000)

        # Verify connection
        _client.admin.command("ping")
        db_name = get_db_name()
        _db = _client[db_name]
        _is_connected = True
        log.info(f"[MongoDB Atlas] Connected successfully to database: '{db_name}'")

        _ensure_indexes()
        _seed_defaults_if_empty()
        return True
    except Exception as e:
        log.warning(f"[MongoDB Atlas] Connection failed ({e}). Retrying in {RETRY_AFTER_SECONDS}s.")
        _last_failed_at = time.monotonic()
        _is_connected = False
        _client = None
        _db = None
        return False
```

### 4.2 Collections **(live)**

| Collection | Docs | Indexes | Purpose |
|---|---:|---|---|
| `users` | 5 (3 patients, 2 therapists) | `username` (unique) | Accounts, roles, bcrypt hash, patient `profile` |
| `appointments` | 3 | `id` (unique), `patient_username`, `appointment_date` | Scheduling, link to session |
| `patient_notes` | 3 | `id` (unique), `patient_username`, `created_at` | Saved SOAP/BIRP/summary + transcript |
| `patient_medications` | 8 | `id` (unique), `username` | Prescriptions (manual + auto-extracted) |
| `patient_goals` | 10 | `username` | Therapy homework / care-plan items |
| `patient_checkins` | 2 | `username` | Mood (1–10), sleep, stress, notes |
| `direct_messages` | 3 | `patient_username`, `created_at` | Patient ↔ therapist chat |
| `transactions` | 3 | `id` (unique), `invoice_number` (unique), `patient_username` | Billing / invoices |
| `security_audit_logs` | 155 | `created_at` | Security & clinical audit trail |
| `password_resets` | 0 | — | One-time reset codes (15-minute expiry) |

```python
# backend/mongo_db.py
def _ensure_indexes():
    if _db is None:
        return
    try:
        _db.users.create_index("username", unique=True)
        _db.appointments.create_index("id", unique=True)
        _db.appointments.create_index("patient_username")
        _db.appointments.create_index("appointment_date")
        _db.patient_goals.create_index("username")
        _db.patient_checkins.create_index("username")
        _db.patient_medications.create_index("id", unique=True)
        _db.patient_medications.create_index("username")
        _db.direct_messages.create_index("patient_username")
        _db.direct_messages.create_index("created_at")
        _db.transactions.create_index("id", unique=True)
        _db.transactions.create_index("invoice_number", unique=True)
        _db.transactions.create_index("patient_username")
        _db.security_audit_logs.create_index("created_at")
        _db.patient_notes.create_index("patient_username")
        _db.patient_notes.create_index("id", unique=True)
        _db.patient_notes.create_index("created_at")
    except Exception as e:
        log.warning(f"[MongoDB Atlas] Index creation error: {e}")
```

### 4.3 Document schemas

**`users`**
```json
{
  "id": "uuid", "username": "patient_alex", "name": "Alex Johnson",
  "role": "patient | therapist", "email": "…", "password_hash": "$2b$…",
  "created_at": "ISO-8601",
  "profile": {
    "age": 34, "date_of_birth": "YYYY-MM-DD", "gender": "Male|Female|Non-binary|Other|Prefer not to say",
    "phone": "+1 …", "address": "…", "occupation": "…", "blood_group": "A+ … O-",
    "allergies": "…", "conditions": "…",
    "emergency_contact_name": "…", "emergency_contact_phone": "…", "profile_note": "…"
  }
}
```
Patient sign-up requires age (or DOB), gender and phone. When a DOB is given, age is computed
from it (`normalize_profile`).

**`patient_medications`**
```json
{ "id": "med-xxxxxxxx", "username": "…", "medication_name": "Benzonatate",
  "dosage": "100 mg | Not stated in session - confirm", "frequency": "Three times a day",
  "instructions": "…", "prescribed_by": "Dr. …", "created_at": "ISO-8601" }
```

**`patient_goals`** (homework)
```json
{ "id": "goal-xxxxxxxx", "username": "…", "title": "Daily journaling",
  "description": "…", "category": "Mindfulness|Sleep|CBT Exercise|Social|Behavioral|General",
  "due_date": "YYYY-MM-DD | ''", "status": "pending | completed",
  "assigned_by": "Dr. …", "source": "manual | session | sample", "created_at": "ISO-8601" }
```

**`patient_notes`**
```json
{ "id": "…", "note_id": "…", "patient_username": "…", "patient_name": "…",
  "therapist_username": "…", "title": "…", "note_type": "SOAP | BIRP",
  "soap": "…", "birp": "…", "summary": "…", "transcript": "…",
  "created_at": "…", "updated_at": "…" }
```

**`appointments`**, **`patient_checkins`**, **`direct_messages`**, **`transactions`**,
**`security_audit_logs`**: see the fields in section 4.2.

* Check-ins hold `mood_score:int`, `sleep_quality`, `stress_level`.
* Messages hold `sender_*`, `recipient_*` and `is_read`.
* Transactions hold `amount:float`, `currency`, `payment_status`, `payment_method`,
  `transaction_reference` and `paid_at`.
* Audit logs hold `event_type`, `username`, `role`, `ip_address` and `details`.

### 4.4 Audit event types **(live)**

`REGISTRATION`, `LOGIN_SUCCESS`, `LOGIN_FAILED`, `PASSWORD_RESET_REQUESTED`,
`PASSWORD_RESET_SUCCESS`, `PATIENT_PROFILE_UPDATED`, `PATIENT_NOTE_SAVED`,
`PRESCRIPTION_ASSIGNED`, `AUTO_PRESCRIPTION_ASSIGNED`, `PRESCRIPTION_UPDATED`,
`PRESCRIPTION_DELETED`, `HOMEWORK_ASSIGNED`.

```python
# backend/mongo_db.py
def log_security_event(event_type: str, username: Optional[str] = None, role: Optional[str] = None, ip_address: Optional[str] = None, details: Optional[str] = None) -> None:
    if _db is None:
        return
    try:
        _db.security_audit_logs.insert_one({
            "id": str(uuid.uuid4()),
            "event_type": event_type,
            "username": username or "anonymous",
            "role": role or "unknown",
            "ip_address": ip_address or "127.0.0.1",
            "details": details or "",
            "created_at": datetime.utcnow().isoformat()
        })
    except Exception:
        pass
```

---

## 5. ChromaDB vector database & RAG

### 5.1 Setup

* **Client:** `chromadb.PersistentClient(path="data/chromadb")`. If that fails, the backend
  uses `chromadb.Client()`, and failing that a pure-Python `InMemoryCollection` with the same
  API (`add/upsert/query/get/delete/count`). QnA therefore keeps working without the package.
* **Embedding model:** Chroma's default, **all-MiniLM-L6-v2** (sentence-transformers, ONNX
  runtime, 384-dimensional). It runs locally, needs no API key, and no text leaves the server.
* **Distance:** cosine (`hnsw:space = cosine`). A converter also handles older collections
  built with squared-L2, so scores are always similarity in the range 0..1.
* **On-disk size (live):** about 2.1 MB.

```python
# backend/rag.py
CHROMADB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "chromadb")
os.makedirs(CHROMADB_PATH, exist_ok=True)

# Configuration constants
COLLECTION_NAME = "therapy_transcripts"
CHUNK_SIZE_TOKENS = int(os.getenv("CHUNK_SIZE_TOKENS", "512"))
CHUNK_OVERLAP_TOKENS = int(os.getenv("CHUNK_OVERLAP_TOKENS", "64"))
CONFIDENCE_THRESHOLD = float(os.getenv("CONFIDENCE_THRESHOLD", "0.2"))  # on-topic questions score ~0.3, unrelated ~0.0-0.1

chroma_client = None
if chromadb is not None:
    try:
        chroma_client = chromadb.PersistentClient(path=CHROMADB_PATH)
    except Exception:
        try:
            chroma_client = chromadb.Client()
        except Exception:
            chroma_client = None

# (if the client is still None, an in-memory collection with the same API is used)

def get_collection():
    """Get or create the therapy transcripts collection."""
    if chroma_client is None:
        raise RuntimeError("ChromaDB client is not initialized.")
    return chroma_client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"}
    )
```

### 5.2 Collections **(live)**

| Collection | Vectors | Document unit | Metadata |
|---|---:|---|---|
| `therapy_transcripts` | 62 | 512-token chunk of a session transcript (64-token overlap) | `transcript_id`, `chunk_index`, `total_chunks`, `created_at` |
| `patient_profiles` | 3 | One plain-text record per patient | `username`, `hash` (SHA-1 of the text), `kind`, `updated_at` |

### 5.3 Ingestion — transcripts

```mermaid
flowchart LR
  A[Transcript text] --> B[tiktoken cl100k_base<br/>tokenise]
  B --> C[Sliding window<br/>512 tokens, stride 448]
  C --> D[all-MiniLM-L6-v2<br/>384-d embedding]
  D --> E[(therapy_transcripts)]
```

```python
# backend/rag.py
def split_into_chunks(text: str, chunk_size: int = CHUNK_SIZE_TOKENS, overlap: int = CHUNK_OVERLAP_TOKENS) -> List[str]:
    """Split text into overlapping chunks based on token count."""
    try:
        tokens = encoding.encode(text)
    except Exception:
        tokens = text.split()

    chunks = []
    stride = max(1, chunk_size - overlap)

    for i in range(0, len(tokens), stride):
        chunk_tokens = tokens[i : i + chunk_size]
        try:
            chunk_text = encoding.decode(chunk_tokens)
        except Exception:
            chunk_text = " ".join(chunk_tokens)

        if chunk_text.strip():
            chunks.append(chunk_text.strip())

    return chunks

def embed_and_store_transcript(transcript_text: str, transcript_id: Optional[str] = None) -> Optional[str]:
    """Split transcript into chunks and store into ChromaDB vector database."""
    if chroma_client is None:
        log.warning("ChromaDB client not available.")
        return None

    if not transcript_id:
        transcript_id = str(uuid.uuid4())

    collection = get_collection()
    chunks = split_into_chunks(transcript_text)
    if not chunks:
        return transcript_id

    chunk_ids = [f"{transcript_id}_chunk_{i}" for i in range(len(chunks))]
    chunk_metadatas = [
        {
            "transcript_id": transcript_id,
            "chunk_index": i,
            "created_at": datetime.utcnow().isoformat(),
            "total_chunks": len(chunks),
        }
        for i in range(len(chunks))
    ]

    collection.add(
        ids=chunk_ids,
        documents=chunks,
        metadatas=chunk_metadatas,
    )
    log.info(f"Stored {len(chunks)} chunks for transcript {transcript_id}")
    return transcript_id
```

Endpoint: `POST /api/ingest` returns a `transcript_id`. The frontend keeps it in `localStorage`
and sends it with every QnA call, so retrieval is filtered to that session.

### 5.4 Ingestion — patient profiles (incremental sync)

Each patient becomes one document (`profile_document`): age, gender, occupation, allergies,
conditions, contacts, medications and next appointment. `sync_patient_profiles` **re-embeds
only changed profiles** by comparing a content hash, and removes deleted patients.

```python
# backend/patient_profiles.py
def profile_document(p: Dict[str, Any]) -> str:
    """Plain-text patient record used as the RAG document (one per patient)."""
    prof = p.get("profile") or {}
    age = current_age(prof)
    parts = [f"Patient profile for {p.get('name')} (username {p.get('username')})."]
    if age is not None:
        parts.append(f"Age: {age} years old.")
    for k in PROFILE_FIELDS:
        if k != "age" and prof.get(k):
            parts.append(f"{_LABELS[k]}: {prof[k]}.")
    if p.get("email"):
        parts.append(f"Email: {p['email']}.")
    meds = p.get("medications") or []
    if meds:
        parts.append("Medications: " + "; ".join(
            f"{m.get('medication_name')} {m.get('dosage', '')} {m.get('frequency', '')}".strip() for m in meds) + ".")
    appt = p.get("next_appointment")
    if appt:
        parts.append(f"Next appointment: {appt.get('appointment_type')} on {appt.get('appointment_date')} "
                     f"at {appt.get('appointment_time')}.")
    if p.get("registered_at"):
        parts.append(f"Registered on {str(p['registered_at'])[:10]}.")
    return " ".join(parts)


# backend/rag.py
def sync_patient_profiles(docs: Dict[str, str]) -> Dict[str, int]:
    """Make the patient index match {username: profile_text}. Only changed profiles are
    re-embedded (content hash in metadata); patients no longer registered are removed."""
    import hashlib
    if chroma_client is None:
        return {"upserted": 0, "removed": 0}
    col = get_patient_collection()
    existing = col.get(include=["metadatas"]) or {}
    have = {i: (m or {}).get("hash") for i, m in zip(existing.get("ids") or [], existing.get("metadatas") or [])}
    want = {f"patient::{u}": (u, t, hashlib.sha1(t.encode("utf-8")).hexdigest()) for u, t in docs.items()}

    changed = [(pid, u, t, h) for pid, (u, t, h) in want.items() if have.get(pid) != h]
    if changed:
        col.upsert(ids=[c[0] for c in changed], documents=[c[2] for c in changed],
                   metadatas=[{"username": c[1], "hash": c[3], "kind": "patient_profile",
                               "updated_at": datetime.utcnow().isoformat()} for c in changed])
    stale = [pid for pid in have if pid not in want]
    if stale:
        col.delete(ids=stale)
    if changed or stale:
        log.info(f"Patient index synced: {len(changed)} upserted, {len(stale)} removed")
    return {"upserted": len(changed), "removed": len(stale)}
```

The sync runs on registration, on profile edits and before profile questions.

### 5.5 Retrieval, re-ranking and answer generation

```mermaid
flowchart TD
  Q[Question] --> C{Cache hit?<br/>md5 question+transcript_id}
  C -- yes --> R[Cached answer]
  C -- no --> I[Intent + patient-name detection]
  I -->|medications / appointments /<br/>check-ins / goals + named patient| M[(MongoDB lookup)]
  I -->|demographics, age filter,<br/>'which patient…'| P[Patient-profile RAG<br/>patient_profiles]
  I -->|session content| T[query therapy_transcripts<br/>top_k=3, where transcript_id]
  T --> RR[Hybrid rerank<br/>0.7·vector + 0.3·keyword]
  RR --> TH{chunk score ≥ 0.20?}
  TH -- yes --> SA["Sentence answer<br/>MiniLM cosine + keywords"]
  TH -- no --> S2{best sentence ≥ 0.35?}
  S2 -- yes --> SA
  S2 -- no --> N["'Not mentioned in the session'"]
  SA --> GR[Guardrails]
  GR --> A[Answer + who said it + sources + confidence + warnings]
```

```python
# backend/rag.py
def query_chromadb(question: str, transcript_id: str, top_k: int = 5) -> List[Tuple[str, float]]:
    """Retrieve top-K relevant chunks for a question from ChromaDB."""
    if chroma_client is None:
        return []

    try:
        collection = get_collection()
        results = collection.query(
            query_texts=[question],
            n_results=top_k,
            where={"transcript_id": transcript_id},
            include=["documents", "distances", "metadatas"]
        )

        if not results or not results["documents"] or not results["documents"][0]:
            return []

        to_similarity = _distance_converter(collection)
        retrieved_chunks = []
        for doc, distance in zip(results["documents"][0], results["distances"][0]):
            retrieved_chunks.append((doc, max(0.0, min(1.0, to_similarity(float(distance))))))

        return retrieved_chunks
    except Exception as e:
        log.error(f"Error querying ChromaDB: {e}")
        return []

def rerank_chunks(question: str, chunks_with_scores: List[Tuple[str, float]]) -> List[Tuple[str, float]]:
    """
    Hybrid re-ranker: blends vector similarity (70%) with lexical keyword overlap (30%)
    and applies a small conciseness boost.
    """
    if not chunks_with_scores:
        return []

    q_words = set(w for w in (question or "").lower().split() if len(w) > 2)
    reranked = []

    for chunk, orig_conf in chunks_with_scores:
        chunk_words = set(w for w in chunk.lower().split() if len(w) > 2)
        overlap = 0.0
        if q_words:
            overlap = len(q_words.intersection(chunk_words)) / max(1, len(q_words.union(chunk_words)))

        # 70% vector confidence + 30% keyword overlap
        adjusted = float(orig_conf) * 0.7 + float(overlap) * 0.3

        # Minor boost for concise snippets
        if count_tokens(chunk) < 60:
            adjusted += 0.03

        adjusted = max(0.0, min(1.0, adjusted))
        reranked.append((chunk, adjusted))

    reranked.sort(key=lambda x: x[1], reverse=True)
    return reranked
```

**Offline answer (no LLM).** `answer_from_chunks` splits the retrieved chunks into sentences
(keeping who said each one), scores every sentence against the question with the same local
MiniLM model, adds keyword overlap and clinical synonyms ("homework" → "action items"), prefers
therapist sentences for plan/recommendation questions, and returns the best 1–3 sentences in
the order they were said. A short question scores low against a whole 512-token chunk, so when
the chunk score is below 0.20 a single sentence can still answer if it scores ≥ 0.35.

```python
# backend/rag.py
_QA_SYNONYMS = [
    (r"\bhomework|assignment|tasks?\b", "action items this week practice focus on journaling"),
    (r"\bmedic|meds?\b|drug|pill", "prescribe prescription mg tablet dose take"),
    (r"\bplan\b|next steps?|follow[- ]?up", "next week next session focus on recommend continue"),

def answer_from_chunks(question: str, chunks_with_scores: List[Tuple[str, float]], max_sentences: int = 3,
                       min_score: float = 0.2) -> str:
    """Pick the sentences that best answer the question and say who said them.
    Returns "" when nothing in the chunks is a good match."""
    units = []  # (order, speaker, sentence)
    for chunk, _ in chunks_with_scores or []:
        speaker = ""
        for line in chunk.splitlines():
            m = _SPEAKER_RE.match(line)
            if m:
                who = m.group(1).lower()
                speaker = "therapist" if who in ("therapist", "doctor", "dr", "dr.") else "client"
                line = line[m.end():]
            for sent in re.split(r"(?<=[.!?])\s+", line.strip()):
                sent = sent.strip()
                if len(sent.split()) >= 4 and not any(sent == u[2] for u in units):
                    units.append((len(units), speaker, sent))
    if not units:
        return ""

    # so "homework" also matches "action items", "meds" matches "prescribe", etc.
    expanded = question
    for pat, extra in _QA_SYNONYMS:
        if re.search(pat, question, re.I):
            expanded += " " + extra
    q_terms = _qa_terms(expanded)
    lex = [len(q_terms & _qa_terms(s)) / max(1, len(q_terms)) for _, _, s in units]
    ef = _sentence_embedder()
    if ef is not None:
        import numpy as np
        vecs = np.array(ef([expanded] + [s for _, _, s in units]), dtype=float)
        vecs /= np.linalg.norm(vecs, axis=1, keepdims=True) + 1e-9
        sem = list(vecs[1:] @ vecs[0])
    else:
        sem = [0.0] * len(units)
    asks_therapist = bool(re.search(r"\b(therapist|doctor|recommend|suggest|advise|plan|prescrib|homework|assign|give|gave|given)", question, re.I))
    asks_client = bool(re.search(r"\b(client|patient|feel|felt|report|said she|said he|complain)", question, re.I))
    scored = []
    for (i, spk, s), se, lx in zip(units, sem, lex):
        score = 0.7 * float(se) + 0.3 * lx
        if s.endswith("?"):
            score -= 0.15  # questions don't usually answer questions
        if asks_therapist and not asks_client:
            score += 0.05 if spk == "therapist" else -0.1  # plan/advice questions
        elif asks_client and not asks_therapist:
            score += 0.05 if spk == "client" else 0.0
        scored.append((score, i, spk, s))
    scored.sort(reverse=True)
    best = scored[0][0]
    if best < min_score:
        return ""
    chosen = sorted([x for x in scored[:max_sentences] if x[0] >= best * 0.8], key=lambda x: x[1])

    parts, last = [], None
    for _, _, spk, s in chosen:
        who = {"therapist": "The therapist", "client": "The client"}.get(spk, "")
        if who and spk != last:
            parts.append(f'{who} said: "{s}"')
        else:
            parts.append(f'"{s}"' if who else s)
        last = spk
    return " ".join(parts)
```

| Question (sample anxiety session) | Answer |
|---|---|
| What did the therapist recommend for the mornings? | The therapist said: "I recommend adding ten minutes of mindfulness meditation every morning." |
| Why is the client not sleeping well? | The client said: "Work has been very hectic, and I have not been sleeping well at night." |
| What homework was given? | The therapist said: "For this week, let us focus on three action items: daily journaling, ten minutes of morning meditation, and speaking openly with James…" |
| What medication was prescribed? | This information is not mentioned in the session transcript. |
| What is the capital of Australia? | This information is not mentioned in the session transcript. |

**Patient-profile semantic search.** This answers questions like *"which patient is allergic to
penicillin?"* or *"who works as a teacher?"*. A vector hit is accepted **only if the profile
literally contains one of the question's distinctive words** (word-boundary match), so a vague
question never returns the wrong patient. Age questions (*"patients older than 30"*) are
answered by exact numeric filtering, not by vector search.

```python
# backend/apis.py  (_profile_answer, step 3)
# 3. Semantic search over profiles ("which patient is allergic to penicillin",
#    "who works as a teacher") - only when the question has a distinctive term to find.
terms = [w for w in re.findall(r"[a-z0-9+\-]{3,}", q.lower()) if w not in _PROFILE_STOP]
if rag is not None and terms and (patient_search or re.search(r"\b(which|who|any|someone|anyone)\b", q, re.I)):
    scored = []
    for doc, sim, user in rag.query_patient_profiles(q, top_k=8):
        low = doc.lower()
        matched = sum(1 for t in terms if re.search(r"(?<![a-z0-9])" + re.escape(t) + r"(?![a-z0-9])", low))
        if matched and sim >= _PROFILE_MIN_SIM and user in by_user:
            scored.append((matched, sim, by_user[user]))
    if scored:
        best = max(m for m, _, _ in scored)
        hits = sorted([(s, p) for m, s, p in scored if m == best], key=lambda x: -x[0])[:5]
        answer = "\n\n---\n\n".join(pp.details_card(p) for _, p in hits)
        return result(answer, [profile_source(i, p, round(s, 2)) for i, (s, p) in enumerate(hits, 1)])
    if wants_profile:  # clearly a record search ("allergic to peanuts") with no match
        return result(f"No registered patient's record mentions **{', '.join(terms)}**.", [],
                      ["Searched all patient profiles; patients without details on file can't match."])
    return None  # e.g. "which patient said they feel anxious" -> transcript RAG
```

### 5.6 Guardrails

```python
# backend/rag.py
def apply_guardrails(question: str, answer: str) -> Tuple[str, List[str]]:
    """Check LLM answer against clinical guardrails (PII, hallucinations, medical advice)."""
    warnings: List[str] = []
    q_lower = (question or "").lower()
    a_lower = (answer or "").lower()

    # Guardrail 1: PII Protection
    pii_keywords = ["phone", "address", "ssn", "social security", "credit card", "bank account", "password"]
    if any(k in q_lower for k in pii_keywords):
        warnings.append("⚠️ Question may request PII. Sensitive personal information is restricted.")

    # Guardrail 2: Hallucination / Missing Info Indicator
    low_info = ["i don't have information", "not mentioned", "i could not find", "no relevant"]
    if any(k in a_lower for k in low_info):
        warnings.append("ℹ️ Answer indicates limited session information.")

    # Guardrail 3: Clinical Disclaimer
    med_keywords = ["diagnose", "prescribe", "treatment", "medication"]
    if any(k in q_lower for k in med_keywords):
        warnings.append("⚠️ Medical advice: This is AI-assisted clinical analysis. Consult a licensed provider.")

    return answer, warnings
```

Other safeguards:
* Answers below the confidence threshold (0.20) return *"not mentioned in the session"*
  instead of unrelated text.
* Every answer returns its **sources with confidence scores** for citation.
* Profile answers are never cached, because profiles can change between questions.

---

## 6. Speech-to-text and speaker roles

```python
# utils/ai_integration.py
def _whisper_model():
    global _whisper
    if _whisper is None:
        from faster_whisper import WhisperModel
        _whisper = WhisperModel(
            os.getenv("WHISPER_MODEL_SIZE", "base"), device="cpu", compute_type="int8",
            local_files_only=os.getenv("WHISPER_DOWNLOAD_ONLINE", "false").lower() != "true",
        )
    return _whisper
```

Pipeline (`ml/speaker_roles.py`):

1. **Turns:** Whisper word timestamps are split into turns at pauses (≥ 0.3 s; always at ≥ 1.4 s).
2. **Voices:** MFCC features per turn are clustered into 2 voices with KMeans.
3. **Text role classifier:** a FeatureUnion of word TF-IDF, char TF-IDF and hand-crafted role
   cues (prescribing, plans, directives, dosing, "how does that make you feel" → Therapist;
   "I feel", "my…", "should I…" → Client), fed to Logistic Regression (C=4, balanced classes).
4. **Viterbi decoding** combines text likelihoods, voice cluster evidence and the turn-switch
   probability. Speakers are never assigned by line position.
5. **Text transcripts** (pasted or `.txt`, including Windows line endings): `POST /api/ml/speaker-roles/label`
   keeps any written `Therapist:` / `Client:` label and lets the model decide every unlabelled line
   (Viterbi over the whole conversation, labelled lines pinned). On the sample session with every
   label removed it identifies the speaker on 15/15 lines.
6. **Clinician feedback:** the ⇄ button posts to `/api/ml/speaker-roles/feedback`, which saves
   the correction and retrains in the background.

```python
# ml/speaker_roles.py
def _viterbi(self, emis: np.ndarray, p_switch: float) -> List[int]:
    n = len(emis)
    if n == 0:
        return []
    trans = np.log(np.array([[1 - p_switch, p_switch], [p_switch, 1 - p_switch]]))
    start = np.log(np.array([self.p_start, 1 - self.p_start]))
    score = start + emis[0]
    back = np.zeros((n, 2), dtype=int)
    for i in range(1, n):
        cand = score[:, None] + trans
        back[i] = cand.argmax(0)
        score = cand.max(0) + emis[i]
    path = [int(score.argmax())]
    for i in range(n - 1, 0, -1):
        path.append(int(back[i, path[-1]]))
    return path[::-1]
```

**Text transcripts.** Lines that already have a speaker label keep it; the model fills in the rest:

```python
# ml/speaker_roles.py
def label_lines(self, text: str) -> List[Dict[str, Optional[str]]]:
    """Label each line of a text transcript. Lines that already say who's speaking keep
    that label; the rest are filled in by the model."""
    items = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or re.fullmatch(r"[\s\-—–=*_#.]*(?:(?:start|end|beginning)\s+of\s+(?:the\s+)?"
                                    r"(?:transcript|session|recording|conversation)[\s\-—–=*_#.]*)?", line, re.I):
            continue
        ts = re.match(r"^\[(\d{1,2}:\d{2}(?::\d{2})?)\]\s*", line)
        offset = ts.group(1) if ts else None
        body = line[ts.end():] if ts else line
        m = _LABEL_RE.match(body)
        role = normalize_role(m.group(1)) if m else None
        items.append({"offset": offset, "role": role, "text": (m.group(2) if role else body).strip(),
                      "source": "label" if role else "model"})
    if not items or all(i["role"] for i in items):
        return items
    emis = self._text_loglik([i["text"] for i in items])
    for k, it in enumerate(items):
        if it["role"]:  # trust labels that are already there
            emis[k] = [0.0, -50.0] if it["role"] == THERAPIST else [-50.0, 0.0]
    for it, s in zip(items, self._viterbi(emis, self.p_switch)):
        if not it["role"]:
            it["role"] = ROLES[s]
    return items
```

**Metrics (live, MTS-Dialog held-out test set, 3,417 turns; trained on ≈11,700 turns incl. clinician corrections):**

| Method | Accuracy |
|---|---:|
| Alternating baseline | 91.95 % |
| Text classifier only | 94.21 % |
| **Text + sequence (Viterbi)** | **95.82 %** |
| Sample session audio (voice + text) | 100 % of turns |

---

## 7. Clinical note models (SOAP / BIRP) — Random Forest

### 7.1 Models used in the system

| # | Model | Task | Algorithm | Training data | File | Size | Status |
|---|---|---|---|---|---|---:|---|
| 1 | **SOAP section classifier** | Sort each sentence into Subjective / Objective / Assessment / Plan | TF-IDF (1–2-grams, 10k features) + **Random Forest, 300 trees** | MTS-Dialog, 9,560 sentences | `ml/models/soap_random_forest.joblib` | 11.5 MB | **Live** |
| 2 | **BIRP section classifier** | Sort each sentence into Behavior / Intervention / Response / Plan | TF-IDF (1–2-grams, 10k features) + **Random Forest, 300 trees** | MTS-Dialog, 9,627 sentences | `ml/models/birp_random_forest.joblib` | 15.1 MB | **Live** |
| 3 | SOAP / BIRP linear models | Same tasks (comparison and standby) | TF-IDF word + char n-grams + SGD logistic regression | Same as above | `ml/models/{soap,birp}_sgd.joblib` | 1.2 MB each | Trained, not live |
| 4 | Speaker-role classifier | Label turns Therapist / Client | Word + char TF-IDF + role cues → Logistic Regression, plus Viterbi and voice clustering | MTS-Dialog (≈11,700 turns) + samples + clinician corrections | `ml/models/speaker_role.joblib` | 1.1 MB | Live |
| 5 | Speech-to-text | Audio → text with word timestamps | faster-whisper `base` (int8, CPU) | Pre-trained (OpenAI Whisper) | Whisper cache | — | Live |
| 6 | Embedding model | Text → 384-d vectors for RAG | all-MiniLM-L6-v2 (ONNX) | Pre-trained (sentence-transformers) | ChromaDB default | — | Live |
| 7 | Offline QnA answerer | Pick the session sentences that answer a question | MiniLM sentence similarity (0.7) + keyword overlap (0.3) + speaker preference | Uses model 6 (no training) | `backend/rag.py` `answer_from_chunks` | — | Live |
| — | Cloud LLM (Azure OpenAI / OpenAI) | — | — | — | — | — | **Disabled** (`USE_CLOUD_LLM=false`) |

The live note model is set in `ml/models/active_models.json`:

```json
{ "soap": "soap_random_forest.joblib", "birp": "birp_random_forest.joblib" }
```

### 7.2 What the Random Forest model does

The Random Forest models do **not** write new text. They **sort the sentences of a session into
the sections of a clinical note**. The note is extractive: it uses the patient's and
therapist's own sentences under the right headings, so nothing is invented.

```mermaid
flowchart TD
  T[Session transcript] --> S["1. Segment<br/>split into sentences, tag speaker,<br/>drop small talk ('okay', 'hi')"]
  S --> V["2. TF-IDF<br/>sentence → 10,000 word / phrase scores"]
  V --> RF["3. Random Forest (300 trees)<br/>each tree votes for a section"]
  RF --> P["Probabilities<br/>e.g. Subjective 0.81 · Plan 0.08 · …"]
  P --> R["4. Clinical rules<br/>speaker, vitals, meds, questions, low confidence"]
  R --> N["5. Build note<br/>top 5 most-confident sentences per section,<br/>in the order they were said"]
```

**Example**

| Sentence | Speaker | Section |
|---|---|---|
| "I have not been sleeping well at night." | Patient | Subjective |
| "BP is 122/80." | Therapist | Objective |
| "I recommend ten minutes of mindfulness meditation every morning." | Therapist | Plan |

```
### SUBJECTIVE
- I have not been sleeping well at night.
### OBJECTIVE
- BP is 122/80.
### ASSESSMENT
Nothing in this transcript was identified for this section.
### PLAN
- I recommend ten minutes of mindfulness meditation every morning.
```

### 7.3 How the model works

```python
# ml/train_models.py
def build_model(kind="sgd"):
    """A text pipeline: TF-IDF features -> classifier. Both kinds expose predict_proba."""
    if kind == "rf":
        features = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=2, max_features=10000)
        classifier = RandomForestClassifier(
            n_estimators=300, class_weight="balanced_subsample", min_samples_leaf=2,
            n_jobs=-1, random_state=SEED,
        )
    else:
        features = FeatureUnion([
            ("words", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=2, max_features=20000)),
            ("chars", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True, min_df=3, max_features=30000)),
        ])
        classifier = SGDClassifier(loss="log_loss", alpha=1e-4, max_iter=50, tol=1e-4, random_state=SEED)
    return Pipeline([("features", features), ("clf", classifier)])
```

| Component / setting | What it does |
|---|---|
| **TF-IDF** (1–2-grams, `sublinear_tf`, `min_df=2`, 10,000 features) | Turns a sentence into numbers: one score per word and two-word phrase. Words that are rare overall but used here ("blood pressure", "prescribe") weigh most; common words ("the", "I") weigh almost nothing. |
| **300 decision trees** (`n_estimators=300`) | Each tree learns a chain of questions (*contains "mg"? → contains "feel"? → …*) that ends in a section. Each tree trains on a different random sample of sentences and features (bagging), so their errors differ. |
| **Voting** (`predict_proba`) | All 300 trees vote. The share of votes is the probability (243/300 trees say Plan → 0.81). |
| `class_weight="balanced_subsample"` | Gives extra weight to rare sections (Objective, Intervention), so the model doesn't always predict the most common section. |
| `min_samples_leaf=2` | Stops trees from memorising single sentences, which reduces overfitting. |
| `n_jobs=-1`, `random_state` | Uses all CPU cores; results are reproducible. |

### 7.4 Clinical rules applied after the model

The model's vote is adjusted by `_soap_rules` / `_birp_rules` in `ml/inference.py`:

```python
# ml/inference.py
@staticmethod
def _soap_rules(speaker, text, section, conf):
    if speaker == "patient":  # anything the patient reports is subjective, meds included
        return "Subjective", max(conf, 0.85)
    if text.endswith("?"):  # a clinician's question is not a finding
        return None, conf
    if VITALS.search(text):
        return "Objective", max(conf, 0.95)
    if MEDS_OR_FOLLOWUP.search(text):
        return "Plan", max(conf, 0.95)
    if DIAGNOSIS.search(text):
        return "Assessment", max(conf, 0.9)
    if conf < 0.45 or (section == "Subjective" and speaker == "clinician"):
        section, conf = None, 0.0  # model is guessing: only keep it if a keyword below gives it a home
    if conf < 0.6:
        lower = text.lower()
        for name, words in KEYWORDS.items():
            if any(w in lower for w in words):
                return name, max(conf, 0.5)
    return section, conf
```

| Rule | SOAP | BIRP |
|---|---|---|
| Patient's own words | Subjective | Behavior / Response |
| Therapist's question | Dropped (not a finding) | Intervention |
| Vitals | Objective | — |
| Medications / follow-up | Plan | Plan |
| Diagnosis wording | Assessment | — |
| Model unsure (< 0.45) | Kept only if a section keyword fits | — |
| Empty section | "Nothing in this transcript was identified for this section." | same |

### 7.5 Results

Both models are trained and compared on every run (`python ml/train_models.py`). **Random
Forest is live by default** (`--live rf`); `--live best` picks by validation balanced-F1 instead.

| Scheme | Model | Val accuracy | Val bal-F1 | MEDIQA-Chat acc | MEDIQA-Chat F1 | MEDIQA-Sum acc | MEDIQA-Sum F1 |
|---|---|---:|---:|---:|---:|---:|---:|
| SOAP | **Random Forest (live)** | **0.795** | 0.295 | **0.832** | 0.348 | **0.834** | 0.343 |
| SOAP | Linear SGD | 0.751 | **0.388** | 0.763 | 0.393 | 0.774 | 0.376 |
| BIRP | **Random Forest (live)** | **0.687** | 0.412 | **0.709** | 0.406 | **0.671** | 0.418 |
| BIRP | Linear SGD | 0.637 | **0.429** | 0.660 | 0.431 | 0.650 | 0.440 |

* Random Forest gives the **highest overall accuracy** on validation and on both external test sets.
* SGD scores slightly higher balanced-F1 (rare sections) and updates faster, which is why it's
  kept as a standby.
* Balanced-F1 is modest for both. Minority sections (Random Forest, BIRP *Intervention* 0.15, *Plan* 0.26) have
  few labelled examples; more labelled sessions would help most.

### 7.6 Real-time learning and where it is used

* **Clinician corrections:** `ml/realtime_trainer.py` adds a corrected sentence and refits the
  forest in about **2–5 s** (SGD: milliseconds). Corrections are saved in `data/feedback/`. The
  inference module notices the new file and goes live without a restart.
* **Loaded once:** models load through `get_summarizer()` and stay in memory; they're never
  loaded per request.
* **Used by:** Summary → SOAP / BIRP / Combined note, and Live Voice Chat's generated note.
  No cloud LLM is used: Random Forest always writes these notes.

---

## 8. Automatic extraction from sessions

### 8.1 Prescriptions (`extract_medications` → `/api/prescriptions/auto-assign`)

* **Clause-scoped:** the dose and frequency come only from the drug's own clause, never from a
  neighbouring drug, which fixed "Vomikind 650 mg".
* A dose needs a unit (mg / ml / puffs) or a brand strength ("Dolo 650", "Vomikind-MD 4").
  Bare numbers are never doses.
* **Name normalisation and dedupe:** mis-heard and brand names map to canonical generic keys
  (Benzana-tate → Benzonatate, Albutarol → Albuterol, Dolo → Paracetamol,
  Vomikind → Ondansetron). Duplicates are detected by generic key.
* **Speaker-aware:** only drugs the **therapist prescribes** are assigned. Drugs the client
  reports, stopped drugs and questions are skipped.
* A missing dose is saved as **"Not stated in session - confirm"** and never guessed.

```python
# backend/apis.py
@app.post('/api/prescriptions/auto-assign')
def api_auto_assign_prescriptions(req: AutoAssignPrescriptionsRequest):
    """Automatically extracts all prescribed medications (e.g. Dolo 650, Vomikind-MD, etc.)
    from the spoken session dialogue and assigns them as active prescriptions to the patient in MongoDB.
    Avoids duplicate entries.
    """
    if not db:
        raise HTTPException(status_code=500, detail="Database not ready")
    if not req.patient_username:
        raise HTTPException(status_code=400, detail="patient_username is required")
    if not req.transcript.strip():
        return {'assigned': [], 'count': 0, 'all_detected': []}

    try:
        medications = ai_integration.extract_medications(req.transcript, source='transcript')
        assigned = []

        existing_meds = db.get_patient_medications(req.patient_username)
        # De-duplicate by generic drug, not by name text: "Vomikind-MD" and
        # "Vomikind-MD 4 (Ondansetron)" are the same prescription.
        existing_keys = {ai_integration.canonical_med_key(m.get('medication_name', '')) for m in existing_meds}

        for med in medications:
            med_name = med.get('name', '').strip()
            if not med_name:
                continue
            # Only what the clinician prescribed: not a drug the client says they took,
            # one that was stopped, or a passing mention.
            if med.get('status') != 'new' or med.get('speaker') == 'client':
                continue
            key = med.get('key') or ai_integration.canonical_med_key(med_name)
            if key in existing_keys:
                continue

            # Never invent a dose/frequency the clinician didn't say.
            dosage = med.get('dosage') or "Not stated in session - confirm"
            frequency = med.get('frequency') or "Not stated in session - confirm"
            instructions = med.get('context') or "Spoken by doctor during voice consultation session."
            if len(instructions) > 300:
                instructions = instructions[:instructions.rfind(' ', 0, 297)] + "..."
            doctor = req.doctor_name or "Dr. Alex Admin"

            created = db.add_patient_medication(
                username=req.patient_username,
                medication_name=med_name,
                dosage=dosage,
                frequency=frequency,
                instructions=instructions,
                prescribed_by=doctor
            )
            assigned.append(created)
            existing_keys.add(key)

            db.log_security_event(
                "AUTO_PRESCRIPTION_ASSIGNED",
                username=req.patient_username,
                role="therapist",
                details=f"Auto-prescribed {med_name} ({dosage}, {frequency}) from voice dialogue."
            )

        return {
            'assigned': assigned,
            'count': len(assigned),
            'all_detected': medications
        }
    except Exception as e:
        log.exception("Error in /api/prescriptions/auto-assign")
        raise HTTPException(status_code=500, detail=str(e))
```

### 8.2 Therapy homework (`extract_homework` → `/api/homework/auto-assign`)

* Reads **therapist lines only**. Skips questions, medication instructions, scheduling
  ("follow up next week") and vague lines ("let's build on that").
* Splits lists ("three action items: journaling, meditation, and speaking with James") into
  separate items. Rewrites gerunds as instructions ("adding…" → "Add…").
* Assigns a category: Mindfulness, Sleep, CBT Exercise, Social, Behavioral or General.
* Skips an item when its title overlaps an existing one by ≥ 60 % of tokens.

```python
# backend/apis.py
@app.post('/api/homework/auto-assign')
def api_auto_assign_homework(req: HomeworkAutoAssignRequest):
    """Add the homework given in a session to the patient's list, skipping ones they already have."""
    if not db or not db.is_connected():
        raise HTTPException(status_code=503, detail="Database not ready")
    if not req.patient_username or not _patient_exists(req.patient_username):
        raise HTTPException(status_code=404, detail="Patient not found")
    detected = ai_integration.extract_homework(req.transcript or "")
    existing = [ai_integration._hw_norm_tokens(g.get('title', '')) for g in db.get_patient_goals(req.patient_username)]
    assigned = []
    for hw in detected:
        tk = ai_integration._hw_norm_tokens(hw['title'])
        if any(tk and ek and len(tk & ek) / min(len(tk), len(ek)) >= 0.6 for ek in existing):
            continue
        goal = db.add_patient_goal(req.patient_username, hw['title'], hw.get('description') or "",
                                   hw['category'], "", req.therapist_name or "", source="session")
        assigned.append(goal)
        existing.append(tk)
        db.log_security_event("HOMEWORK_ASSIGNED", username=req.patient_username, role="therapist",
                              details=f"From session: {hw['title'][:120]}")
    return {'assigned': assigned, 'count': len(assigned), 'detected': detected}
```

---

## 9. REST API (FastAPI)

| Area | Endpoints |
|---|---|
| Health/Auth | `GET /health`, `POST /api/login`, `POST /api/register`, `GET /api/me`, `POST /api/auth/forgot-password`, `POST /api/auth/reset-password` |
| AI notes | `POST /api/summary`, `/api/entities`, `/api/soap`, `/api/birp`, `/api/combined-note`, `/api/lab-report`, `/api/note-assist`, `/api/risk-flags`, `/api/medications` |
| Audio & RAG | `POST /api/transcribe`, `/api/upload`, `/api/ingest`, `/api/qna` |
| Patients | `GET /api/admin/patients`, `PUT /api/patients/{username}/profile` |
| Appointments | `GET/POST /api/appointments`, `PUT/DELETE /api/appointments/{id}`, `GET /api/appointments/booked-slots`, `GET /api/appointments/match`, `POST /api/appointments/{id}/link`, `GET/POST /api/patient/appointments` |
| Homework | `GET/POST /api/patient/goals`, `POST /api/patient/goals/{id}/toggle`, `DELETE /api/patient/goals/{id}`, `POST /api/homework/auto-assign` |
| Prescriptions | `GET /api/patient/medications`, `GET/POST /api/prescriptions`, `POST /api/prescriptions/auto-assign`, `PUT/DELETE /api/prescriptions/{id}` |
| Notes | `GET/POST /api/patient-notes`, `GET/PUT/DELETE /api/patient-notes/{id}` |
| Check-ins & chat | `GET/POST /api/patient/checkins`, `GET /api/therapist/checkins`, `GET /api/chat/threads`, `GET /api/chat/messages`, `POST /api/chat/message`, `POST /api/chat/read` |
| Billing | `GET/POST /api/transactions`, `GET/PUT/DELETE /api/transactions/{id}` |
| Security | `GET /api/security/audit-logs` |
| ML | `POST /api/ml/speaker-roles/label`, `POST /api/ml/speaker-roles/feedback`, `GET /api/ml/speaker-roles/status`, `GET /api/ml/realtime/status`, `POST /api/ml/realtime/{feedback,start-stream,stop-stream,predict}` |

**Example — QnA**
```http
POST /api/qna
{ "question": "Which patient is allergic to penicillin?", "transcript_id": "…", "use_cache": true }

200 OK
{ "answer": "…", "sources": [{ "index": 1, "chunk": "…", "confidence": 0.71 }],
  "warnings": [], "cache_hit": false }
```

**Adding an endpoint:** add a Pydantic model and a handler inside `register_routes` in
`apis.py`, then a matching method in `frontend/src/api.ts`:

```python
# backend/apis.py
class GoalCreateRequest(BaseModel):
    username: str
    title: str
    description: Optional[str] = ""
    category: Optional[str] = None
    due_date: Optional[str] = ""
    assigned_by: Optional[str] = ""

@app.post('/api/patient/goals')
def api_create_patient_goal(req: GoalCreateRequest):
    """Therapist assigns a homework item; it appears in the patient's 'My Therapy Homework'."""
    if not db or not db.is_connected():
        raise HTTPException(status_code=503, detail="Database not ready")
    title = (req.title or "").strip()
    if len(title) < 3:
        raise HTTPException(status_code=400, detail="Homework title is required")
    if req.due_date and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", req.due_date):
        raise HTTPException(status_code=400, detail="Due date must be YYYY-MM-DD")
    if not _patient_exists(req.username):
        raise HTTPException(status_code=404, detail="Patient not found")
    goal = db.add_patient_goal(req.username, title[:200], req.description or "",
                               req.category or ai_integration._hw_category(title), req.due_date or "",
                               req.assigned_by or "", source="manual")
    db.log_security_event("HOMEWORK_ASSIGNED", username=req.username, role="therapist", details=f"Assigned: {title[:120]}")
    return goal
```
```ts
// frontend/src/api.ts
addPatientGoal(data: { username: string; title: string; description?: string; due_date?: string; assigned_by?: string }) {
  return postJSON<PatientGoal>("/api/patient/goals", data);
},
```

---

## 10. Security

* **Passwords:** bcrypt (`gensalt`), with a salted SHA-256 fallback if bcrypt is missing. Any
  legacy SHA-256 hash is upgraded to bcrypt automatically on the user's next successful login.
* **Tokens:** JWT HS256 signed with `JWT_SECRET`; an HMAC fallback is used without PyJWT.
* **Brute-force protection:** account lockout after repeated failed logins.
* **Password reset:** single-use codes with a 15-minute expiry.
* **Audit trail:** every login, registration, profile edit, prescription and homework change is
  written to `security_audit_logs`.
* **Data locality:** embeddings are computed locally (MiniLM), and cloud LLMs are disabled, so
  session text never leaves the server. `data/feedback/` holds session text and is
  gitignored.
* **Secrets:** stored in `.env`, which is gitignored. `.env.example` holds placeholders only.


**Cloud LLMs are switched off.** Every LLM path checks this first, so API keys in `.env` are
ignored unless `USE_CLOUD_LLM=true`:

```python
# utils/ai_integration.py
def cloud_llm_enabled() -> bool:
    """Cloud LLMs stay off unless USE_CLOUD_LLM=true. When off, API keys in .env are ignored
    and everything runs on the local models."""
    return os.getenv('USE_CLOUD_LLM', 'false').strip().lower() in ('1', 'true', 'yes')


def _has_azure_config() -> bool:
    return cloud_llm_enabled() and bool(
        os.getenv('AZURE_OPENAI_ENDPOINT') and os.getenv('AZURE_OPENAI_KEY')
    )
```

---

## 11. Configuration (`.env`)

| Variable | Purpose |
|---|---|
| `MONGODB_URI`, `MONGODB_DB_NAME` | MongoDB Atlas connection (default DB `therapy_notes`) |
| `JWT_SECRET` | Token signing key |
| `APP_USERNAME`, `APP_PASSWORD` | Fallback admin login |
| `USE_CLOUD_LLM` (default `false`) | Master switch: cloud LLMs stay off and Azure/OpenAI keys are ignored unless this is `true` |
| `AZURE_SPEECH_KEY`, `AZURE_SPEECH_REGION` | Not needed — Whisper transcribes locally (only an optional last-resort fallback if Whisper can't run) |
| `WHISPER_MODEL_SIZE`, `WHISPER_DOWNLOAD_ONLINE` | Offline STT model |
| `CHUNK_SIZE_TOKENS` (512), `CHUNK_OVERLAP_TOKENS` (64), `CONFIDENCE_THRESHOLD` (0.2) | RAG tuning |
| `BACKEND_PORT` (8000), `VITE_API_TARGET` | Ports / dev proxy |

---

## 12. Running

```powershell
# backend
pip install -r requirements.txt
python backend/main.py                 # http://127.0.0.1:8000
# frontend
cd frontend; npm install; npm run dev  # http://localhost:5173
# docker
docker compose up --build              # port 8000, ./data persisted
# retrain models
python ml/train_models.py
python ml/speaker_roles.py samples/sample_therapy_anxiety_session.mp3
```

---

## 13. Testing & validation

There is no automated test suite. The features were validated with scripted end-to-end checks
against a running backend, using throwaway `e2e_test_*` users that are deleted afterwards:

| Area | Checks | Result |
|---|---|---|
| Transcription + speaker roles + notes + QnA | 34 | pass |
| Patient profiles + profile RAG QnA | 30 | pass |
| Medication extraction (offline) | 21 | pass |
| Prescription auto-assign (API) | 8 | pass |
| Homework extraction | 17 | pass |
| Homework API (assign / toggle / delete / QnA) | 15 | pass |
| Live-transcript phonetic correction idempotency | 16 | pass |
| **This report's claims vs. the running system** (DB, ChromaDB, RAG, models, endpoints, security, no cloud LLM, offline QnA) | 61 | pass |

---

## 14. Limitations & future work

* **Endpoint authorisation:** JWTs are issued but most endpoints don't verify the
  `Authorization` header yet. This needs to be added before production use with real PHI.
* **Default secrets:** `JWT_SECRET` has a hard-coded default and demo accounts are seeded with
  default passwords. Both must be changed in deployment.
* **SOAP/BIRP minority sections** have low F1 and need more labelled data.
* **Offline transcript QnA** is extractive: it quotes the best-matching session sentences
  (with who said them) and doesn't paraphrase or combine facts across many turns.
* **Embedding consistency:** the older `therapy_transcripts` collection predates the explicit
  cosine setting and is handled by a distance converter. Rebuilding it would make this uniform.
* **Next steps:** move to a stronger clinical embedding model, add HIPAA-grade encryption at
  rest, add per-role authorisation, and add an automated test suite in CI.
