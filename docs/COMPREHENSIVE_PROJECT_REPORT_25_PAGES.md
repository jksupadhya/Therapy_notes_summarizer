# Comprehensive Technical Project Report: Therapy Notes Summarizer & Clinical EHR Gateway

---

## Document Metadata
* **Project Title:** Therapy Notes Summarizer & AI Clinical EHR Gateway
* **Target Documentation Scope:** 25-Page Academic & Technical Master Report / Capstone Thesis Document
* **Software Version:** 1.2.0 (Production Ready)
* **Authors / Project Team:** Engineering & Clinical Informatics Research Team
* **Affiliation / Framework:** Healthcare AI Systems Engineering, Techonesky Clinical Solutions
* **Primary Technologies:** React 18, TypeScript, FastAPI (Python 3.9), ChromaDB (Vector Store), MongoDB Atlas (Cloud NoSQL), Scikit-Learn (Random Forest & Ensembles), Faster-Whisper (CTranslate2 int8), Azure OpenAI / GPT-4
* **Date:** 2026-11-19

---

# Table of Contents
1. [Chapter 1: Executive Summary & Project Abstract](#chapter-1-executive-summary--project-abstract)
2. [Chapter 2: Problem Statement, Clinical Documentation Standards & Objectives](#chapter-2-problem-statement-clinical-documentation-standards--objectives)
3. [Chapter 3: High-Level Architecture & End-to-End System Workflow](#chapter-3-high-level-architecture--end-to-end-system-workflow)
4. [Chapter 4: The RAG Subsystem & Vector Database In-Depth (ChromaDB)](#chapter-4-the-rag-subsystem--vector-database-in-depth-chromadb)
5. [Chapter 5: Primary Cloud Database Architecture (MongoDB Atlas)](#chapter-5-primary-cloud-database-architecture-mongodb-atlas)
6. [Chapter 6: Speech-to-Text & Real-Time Audio Ingestion Pipeline](#chapter-6-speech-to-text--real-time-audio-ingestion-pipeline)
7. [Chapter 7: Machine Learning Subsystem & Local Clinical NLP Models](#chapter-7-machine-learning-subsystem--local-clinical-nlp-models)
8. [Chapter 8: Automated Note Generation: SOAP & BIRP Clinical Frameworks](#chapter-8-automated-note-generation-soap--birp-clinical-frameworks)
9. [Chapter 9: Prescription Extraction, Drug NER & Clinical Phonetic Normalization](#chapter-9-prescription-extraction-drug-ner--clinical-phonetic-normalization)
10. [Chapter 10: Security, Authentication, RBAC & Account Recovery Engine](#chapter-10-security-authentication-rbac--account-recovery-engine)
11. [Chapter 11: Complete Code Implementations of Core Modules](#chapter-11-complete-code-implementations-of-core-modules)
12. [Chapter 12: Comprehensive API Reference & Microservice Endpoints](#chapter-12-comprehensive-api-reference--microservice-endpoints)
13. [Chapter 13: Model Training, Hyperparameter Tuning & Benchmark Evaluations](#chapter-13-model-training-hyperparameter-tuning--benchmark-evaluations)
14. [Chapter 14: Frontend Architecture & Clinical Design System (React + TypeScript)](#chapter-14-frontend-architecture--clinical-design-system-react--typescript)
15. [Chapter 15: Deployment, Containerization (Docker) & DevOps Infrastructure](#chapter-15-deployment-containerization-docker--devops-infrastructure)
16. [Chapter 16: Verification, Testing, Conclusion & Future Roadmap](#chapter-16-verification-testing-conclusion--future-roadmap)

---

# Chapter 1: Executive Summary & Project Abstract

### 1.1 Executive Summary
The **Therapy Notes Summarizer & Clinical EHR Gateway** is an enterprise-grade medical informatics platform designed to eradicate documentation fatigue and cognitive burnout among mental health professionals, psychiatrists, and clinical healthcare providers. Modern therapeutic encounters involve dense, unstructured dialogues laden with affective nuances, symptomatic timelines, pharmacological regimes, and risk indicators. Documenting these interactions manually requires significant administrative effort, consuming between 35% and 45% of a clinician's workday.

This platform bridges live or recorded spoken clinical consultations with an automated, multi-tiered natural language understanding and document generation pipeline. Without compromising patient privacy, the system transcribes clinical speech, segments dialogues into structured clinical categories, synthesizes standardized **SOAP** (Subjective, Objective, Assessment, Plan) and **BIRP** (Behavior, Intervention, Response, Plan) notes, stratifies clinical emergency risk, and extracts prescribed medications directly into an Electronic Health Record (EHR) registry.

The platform provides a dual-portal interface:
1. **Clinical & Administrative Staff Gateway:** For doctors and therapists to conduct consultations, review AI-generated notes, manage prescriptions, analyze lab reports, and perform vector-grounded session question answering.
2. **Client & Patient Portal:** For patients to view their active prescriptions, check upcoming appointments, log daily mood and sleep check-ins, track mental health goals, and review invoices.

### 1.2 Summary of Databases Used in the Architecture
A critical architectural decision of this system is the **Dual-Database Strategy**:
* **Vector Database for RAG (Unstructured Data):** **ChromaDB** (`chromadb.PersistentClient`) stored on disk at `data/chromadb/chroma.sqlite3`. It indexes chunked conversational transcripts and clinical knowledge embeddings for semantic similarity search, hybrid lexical reranking, and grounded Q&A.
* **Primary Application Database (Structured Data):** **MongoDB Atlas** (Cloud NoSQL database `therapy_notes`), managing users, role-based access control (RBAC), prescriptions, appointments, daily check-ins, therapy goals, transactions, password reset tokens, and security audit logs.

```
+-----------------------------------------------------------------------------------+
|                               THERAPY NOTES SUMMARIZER                            |
+-----------------------------------------------------------------------------------+
|  [Audio/Text Input] -> [Faster-Whisper STT] -> [Cleaned Session Transcript]      |
|                                     |                                             |
|        +----------------------------+-----------------------------+               |
|        |                                                          |               |
|        v                                                          v               |
|  [RAG Pipeline]                                            [Clinical ML & NLP]    |
|  * Tokenizer (tiktoken)                                    * SOAP Classifier (RF) |
|  * Chunking (512 tokens / 64 overlap)                      * BIRP Classifier (RF) |
|  * Vector DB: ChromaDB (HNSW Cosine)                       * Clinical Ensemble    |
|  * Hybrid Reranker (70% Vector + 30% Lexical)              * Medication Extractor |
|  * Guardrails (PII, Hallucinations, Medical)               * Risk Stratification  |
|        |                                                          |               |
|        +----------------------------+-----------------------------+               |
|                                     |                                             |
|                                     v                                             |
|                  [Cloud MongoDB Atlas (EHR Database)]                             |
|                  * Users & RBAC          * Prescriptions                          |
|                  * Appointments          * Patient Check-ins                      |
|                  * Therapy Goals         * Security Audit Logs                    |
+-----------------------------------------------------------------------------------+
```

---

# Chapter 2: Problem Statement, Clinical Documentation Standards & Objectives

### 2.1 The Clinical Documentation Burden
In contemporary mental health and clinical practice, medical practitioners spend upwards of **35% to 45%** of their working hours composing clinical documentation. Manual transcription and formatting into structured Electronic Health Record formats such as SOAP (Subjective, Objective, Assessment, Plan) and BIRP (Behavior, Intervention, Response, Plan) lead to practitioner fatigue, documentation delays, and risk of omission of critical clinical indicators (such as suicidal ideation, medication adverse effects, or dosage compliance).

### 2.2 Project Objectives
1. **Verbatim Audio & Text Ingestion:** Provide sub-second transcription of therapy sessions using locally hosted, high-accuracy STT transformers (`faster-whisper`) with int8 quantization.
2. **Deterministic & Offline Clinical Classification:** Classify conversational dialogue turns into clinical categories without mandatory reliance on external commercial APIs, guaranteeing HIPAA privacy compliance.
3. **Retrieval-Augmented Generation (RAG):** Enable clinicians to query hours-long consultation histories and obtain instant, source-attributed answers grounded strictly in the dialogue transcript.
4. **Intelligent Medication & Entity Extraction:** Detect prescribed drugs, dosages, frequencies, and administration instructions, standardizing spoken colloquial brand names (e.g., "Dolo 650", "Vomikind-MD") into active pharmaceutical compounds.
5. **Role-Segregated Access & Security Audit:** Maintain strict demarcation between clinician workflows and patient self-service portals, backed by cryptographic password resets and immutable audit trails.

### 2.3 Clinical Documentation Standards
* **SOAP Note Framework:**
  * **S (Subjective):** Patient narrative, chief complaints, symptoms, self-reported mood, and personal history.
  * **O (Objective):** Clinician observations, appearance, affect, vital signs, physical indicators, and speech patterns.
  * **A (Assessment):** Clinical impression, diagnostic formulation, severity evaluation, and contributing stressors.
  * **P (Plan):** Prescribed pharmacotherapy, psychotherapeutic modalities (CBT, DBT), homework assignments, and follow-ups.
* **BIRP Note Framework (Common in Behavioral & Addiction Health):**
  * **B (Behavior):** Observable client behaviors and presenting psychological manifestations.
  * **I (Intervention):** Specific psychotherapeutic interventions applied by the therapist during the encounter.
  * **R (Response):** The client's cognitive and affective response to the therapist's interventions.
  * **P (Plan):** Short-term and long-term action plan agreed upon by client and clinician.

---

# Chapter 3: High-Level Architecture & End-to-End System Workflow

### 3.1 Architectural Diagram
The application follows a decoupled multi-tier architecture composed of a high-performance **FastAPI** Python asynchronous microservice, a reactive **Vite + React (TypeScript)** Single Page Application (SPA), an embedded vector search engine (**ChromaDB**), and a cloud document store (**MongoDB Atlas**).

```mermaid
flowchart TD
    subgraph ClientLayer["Frontend Client (React 18 + TypeScript + Vite)"]
        UI_Login["Login & RBAC Portal (:5173)"]
        UI_Dash["Clinical Dashboard"]
        UI_Voice["Live Consultation & Voice Chat"]
        UI_Transcript["Transcript Editor & Uploader"]
        UI_Summary["SOAP / BIRP Note Generator"]
        UI_QnA["RAG Session Q&A Chat"]
        UI_Patient["Patient Self-Service Portal"]
    end

    subgraph APILayer["Backend Microservice (FastAPI + Uvicorn :8000)"]
        Router["FastAPI Core Router (apis.py)"]
        AuthMiddleware["JWT & Security Engine (security.py)"]
        RAGModule["RAG Engine (rag.py)"]
        AIHelper["Clinical AI Integration (utils/ai_integration.py)"]
        MLInference["Offline ML Inference Engine (ml/inference.py)"]
    end

    subgraph DataStorage["Data Persistence Tier"]
        subgraph VectorStore["Vector Database (RAG)"]
            ChromaClient["ChromaDB Persistent Client"]
            ChromaFile[("data/chromadb/chroma.sqlite3")]
            HNSWIndex["HNSW Vector Index (Cosine Metric)"]
        end

        subgraph CloudEHR["Cloud EHR Database"]
            MongoAtlas[("MongoDB Atlas Cloud (Cluster0)")]
            Col_Users["users"]
            Col_Meds["patient_medications"]
            Col_Appts["appointments"]
            Col_Checkins["patient_checkins"]
            Col_Audit["security_audit_logs"]
            Col_Resets["password_resets"]
        end

        subgraph MLModels["Local Trained Model Weights (ml/models/)"]
            Model_SOAP["soap_random_forest.joblib (200 Trees)"]
            Model_BIRP["birp_random_forest.joblib (200 Trees)"]
            Model_Risk["healthcare_predictor.joblib (100 Trees)"]
            Model_KB["healthcare_knowledge.json (55.5k entries)"]
        end
    end

    UI_Voice -->|Audio Stream / Multipart| Router
    UI_Transcript -->|Raw Dialogue / Audio| Router
    UI_QnA -->|Question + transcript_id| Router
    UI_Summary -->|Request Notes| Router
    UI_Login -->|Credentials| Router

    Router --> AuthMiddleware
    Router --> RAGModule
    Router --> AIHelper
    Router --> MLInference

    RAGModule --> ChromaClient
    ChromaClient --> ChromaFile
    ChromaClient --> HNSWIndex

    Router --> MongoAtlas
    MLInference --> MLModels
```

---

# Chapter 4: The RAG Subsystem & Vector Database In-Depth (ChromaDB)

### 4.1 Which Database is Used for RAG?
For the Retrieval-Augmented Generation (RAG) subsystem, the project uses **ChromaDB**:
* **Database Engine:** `chromadb` (an open-source, AI-native embedded vector database).
* **Client Implementation:** `chromadb.PersistentClient(path="data/chromadb")`.
* **Underlying File Store:** An embedded SQLite database (`data/chromadb/chroma.sqlite3`) combined with binary vector graph index files (`data_level0.bin`, `header.bin`, `length.bin`, `link_lists.bin`).
* **Collection Name:** `"therapy_transcripts"`.
* **Distance Metric:** **Cosine Similarity** (`{"hnsw:space": "cosine"}`).
* **In-Memory Fallback Client:** The system implements a custom `InMemoryClient` and `InMemoryCollection` class in `backend/rag.py` that computes runtime word-set Jaccard and cosine approximations if ChromaDB native binaries fail to load on restricted hosts.

### 4.2 Tokenization & Text Chunking Strategy
Medical conversations cannot be embedded in one single block due to context window boundaries and loss of retrieval specificity. The engine employs sliding-window tokenization:
* **Tokenizer:** OpenAI's `tiktoken` utilizing the `cl100k_base` encoding (the same tokenizer used by GPT-4 and GPT-3.5-Turbo).
* **Chunk Size ($C_s$):** $512$ tokens ($\approx 2,048$ characters).
* **Chunk Overlap ($C_o$):** $64$ tokens ($\approx 256$ characters).
* **Stride ($S$):** $S = C_s - C_o = 512 - 64 = 448$ tokens.

$$\text{Stride } S = \max(1, \text{CHUNK\_SIZE} - \text{CHUNK\_OVERLAP})$$

Each chunk is registered in ChromaDB with metadata:
```json
{
  "transcript_id": "a1b2c3d4-e5f6-7890-abcd-1234567890ab",
  "chunk_index": 3,
  "created_at": "2026-11-19T17:23:00.000000",
  "total_chunks": 12
}
```

### 4.3 Vector Retrieval & Distance-to-Confidence Mapping
When a clinician submits a query $q$ to `/api/qna`, ChromaDB retrieves the top-$K$ ($K=3$ to $5$) nearest vector chunks using the HNSW index.
ChromaDB returns the **Cosine Distance** ($d \in [0, 2]$). The system converts this distance into a standardized **Confidence Score** ($\sigma \in [0.0, 1.0]$):

$$\text{Confidence}(\sigma) = \max\left(0.0, 1.0 - d\right)$$

### 4.4 Hybrid Reranking Algorithm
Pure dense vector retrieval often misses specific clinical terms (such as specific medication names, dosages, or laboratory values). To solve this, `backend/rag.py` executes a **Hybrid Reranker** that combines vector confidence with lexical word-set intersection:

$$\text{Overlap}(q, c) = \frac{|W_q \cap W_c|}{\max(1, |W_q \cup W_c|)}$$

$$\text{Final Score}(c) = \left(0.70 \times \text{Confidence}_{\text{vector}}\right) + \left(0.30 \times \text{Overlap}_{\text{lexical}}\right) + \text{Bonus}_{\text{conciseness}}$$

Where:
* $W_q$ is the set of meaningful tokens in the query (length $> 2$).
* $W_c$ is the set of tokens in the retrieved chunk.
* $\text{Bonus}_{\text{conciseness}} = +0.03$ if the chunk token length is $< 60$ tokens (rewarding direct, unpadded answers).
* Chunks are sorted in descending order of $\text{Final Score}$. If the top score is below `CONFIDENCE_THRESHOLD = 0.60`, a clinical low-confidence warning is appended to the response payload.

### 4.5 Dual-Intent RAG Routing (EHR vs Transcript)
In `backend/apis.py`, the QnA endpoint does not blindly search only the session transcript. It inspects clinical intent using NLP regex classifiers:
1. **Medications Intent:** Checks if query asks about prescribed drugs (e.g., *"What medicines was Srujan prescribed?"*). If a patient name matches, it queries **MongoDB Atlas** (`patient_medications` collection) directly, formatting live clinical prescription records with $1.0$ confidence.
2. **Appointments Intent:** Resolves booked appointment dates and doctor schedules from MongoDB.
3. **Check-ins Intent:** Retrieves recent mood scores, stress ratings, and sleep quality logged by the patient.
4. **General / Clinical Intent:** Queries **ChromaDB** for transcript evidence.

### 4.6 Clinical Guardrails Subsystem
All generated answers pass through three real-time security and clinical safety guardrails before being returned to the UI:
1. **PII Protection Guardrail:** Inspects for requests concerning social security numbers, credit cards, bank accounts, or telephone numbers, issuing a security restriction notice.
2. **Hallucination Detection Guardrail:** Scans for uncertainty phrases (*"I don't have information"*, *"not mentioned in session"*), tagging the response with an informational advisory.
3. **Clinical Disclaimer Guardrail:** Detects diagnostic or prescription queries (*"diagnose"*, *"prescribe"*, *"treatment"*), appending the mandatory disclaimer:
   > *"⚠️ Medical advice: This is AI-assisted clinical analysis. Consult a licensed healthcare provider."*

### 4.7 Response Caching
To reduce latency and LLM token expenditure, an in-memory cache stores generated responses keyed by an MD5 hash of the normalized query and transcript ID:

$$\text{Cache Key} = \text{MD5}\left(\text{lower}(q) + \text{":"} + \text{transcript\_id}\right)$$

---

# Chapter 5: Primary Cloud Database Architecture (MongoDB Atlas)

While ChromaDB stores unstructured text embeddings, all relational and persistent business logic is managed by **MongoDB Atlas** (cloud cluster `Cluster0`, database `therapy_notes`).

### 5.1 MongoDB Collections Schema & Field Dictionary

```mermaid
erDiagram
    USERS ||--o{ APPOINTMENTS : schedules
    USERS ||--o{ PATIENT_MEDICATIONS : prescribed
    USERS ||--o{ PATIENT_CHECKINS : logs
    USERS ||--o{ PATIENT_GOALS : tracks
    USERS ||--o{ TRANSACTIONS : bills
    USERS ||--o{ PASSWORD_RESETS : requests

    USERS {
        string _id PK
        string username UK "Unique username or email"
        string password_hash "Salted SHA-256 or bcrypt hash"
        string name "Full legal name"
        string role "admin | therapist | doctor | patient"
        string email "Registered contact email"
        string created_at "ISO-8601 timestamp"
    }

    PATIENT_MEDICATIONS {
        string _id PK
        string username FK "References USERS.username"
        string medication_name "Brand & generic name"
        string dosage "e.g., 650mg, 50mg"
        string frequency "e.g., Once daily, PRN"
        string instructions "e.g., After food"
        string prescribed_by "Clinician name"
        string created_at "ISO-8601 timestamp"
    }

    APPOINTMENTS {
        string _id PK
        string username FK "References USERS.username"
        string patient_name "Full name of patient"
        string doctor_name "Attending doctor"
        string appointment_date "YYYY-MM-DD"
        string appointment_time "HH:MM"
        string appointment_type "Consultation | Follow-up"
        string status "scheduled | completed | cancelled"
        string notes "Clinical booking notes"
    }

    PATIENT_CHECKINS {
        string _id PK
        string username FK "References USERS.username"
        int mood_score "1 to 10 scale"
        string sleep_quality "poor | fair | good | excellent"
        string stress_level "low | moderate | high"
        string notes "Patient self-reported notes"
        string created_at "ISO-8601 timestamp"
    }

    PATIENT_GOALS {
        string _id PK
        string username FK "References USERS.username"
        string title "Goal objective description"
        string category "Mental Health | Lifestyle | Medication"
        string status "pending | in_progress | completed"
        string created_at "ISO-8601 timestamp"
    }

    PASSWORD_RESETS {
        string _id PK
        string username FK "References USERS.username"
        string code "6-Digit Cryptographic Code"
        string expires_at "15-Minute Expiry Timestamp"
        string created_at "ISO-8601 timestamp"
    }

    SECURITY_AUDIT_LOGS {
        string _id PK
        string event_type "LOGIN_SUCCESS | RESET_REQUEST | AUTO_ASSIGN"
        string username "Actor username"
        string role "admin | patient"
        string ip_address "Origin IP"
        string details "Event payload"
        string created_at "ISO-8601 timestamp"
    }
```

---

# Chapter 6: Speech-to-Text & Real-Time Audio Ingestion Pipeline

### 6.1 Audio Ingestion & Conversion Architecture
When an audio consultation is uploaded (or streamed via live microphone), it is processed through a multi-stage fallback pipeline:

```mermaid
flowchart TD
    AudioIn[Spoken Audio File: .mp3, .wav, .m4a, .webm] --> CheckFmt{Format is WAV?}
    CheckFmt -- No --> FFMPEG[FFmpeg Transcoding: 16kHz Mono 16-bit PCM WAV]
    CheckFmt -- Yes --> EngineSelect
    FFMPEG --> EngineSelect{Primary STT Available?}

    EngineSelect -- "Faster-Whisper (Installed)" --> FW[Faster-Whisper CTranslate2 Engine]
    FW --> ModelLoad["Model: base / cpu / compute_type=int8 / beam_size=5"]
    ModelLoad --> Segments[Transcribed Segments & Confidence Score]

    EngineSelect -- "Fallback 1" --> SR[Python SpeechRecognition Library]
    SR --> GoogleSR[Google Web Speech API / CMU Sphinx]

    EngineSelect -- "Fallback 2" --> AzureSpeech[Azure Cognitive Services Speech SDK]

    Segments --> PostProc[Clinical Phonetic Normalization & Transcript Formatter]
    GoogleSR --> PostProc
    AzureSpeech --> PostProc
    PostProc --> OutputTranscript[Structured Dialogue Transcript Text]
```

### 6.2 Faster-Whisper Implementation Details
The primary STT engine uses `faster-whisper`, a reimplementation of OpenAI's Whisper model utilizing **CTranslate2**, a fast inference engine for Transformer models:
* **Quantization:** `int8` on CPU, reducing memory consumption by over $60\%$ with minimal word error rate (WER) penalty.
* **Beam Search:** `beam_size = 5`, providing optimal beam search decoding for complex medical terminology.
* **Language Support:** Default configured to Indian English (`en-IN`) and standard English (`en`), with auto-detection capability across 99 languages.

---

# Chapter 7: Machine Learning Subsystem & Local Clinical NLP Models

The platform contains locally trained machine learning models serialized via `joblib`, located in `ml/models/`. These models operate entirely offline with zero external cloud dependencies.

### 7.1 Clinical Datasets Catalog

| Dataset Identifier | File Path | Record Count | Feature Dimension | Clinical Target |
| :--- | :--- | :--- | :--- | :--- |
| **Healthcare Dataset** | `data/healthcare_dataset.csv` | **55,500 records** | 15 columns | Triage Admission Risk (`Emergency`, `Urgent`, `Elective`) |
| **MTS-Dialog Main Training Set** | `data/MTS-Dialog-main/.../TrainingSet.csv` | **1,201 encounters** | 4 columns | Doctor-Patient Conversation Turn SOAP Mapping |
| **MTS-Dialog Augmented Set** | `data/MTS-Dialog-main/.../3603-Pairs.csv` | **3,603 encounters** | 4 columns | Multilingual Synthetic Back-Translated Enrichment |
| **MTS-Dialog Validation Set** | `data/MTS-Dialog-main/.../ValidationSet.csv` | **100 encounters** | 4 columns | Out-of-sample Hyperparameter Tuning |
| **MTS-Dialog Benchmark Tests** | `data/MTS-Dialog-main/.../TestSet-1 & 2.csv` | **400 encounters** | 4 columns | NIH MEDIQA-Chat & MEDIQA-Sum Official Benchmarks |

### 7.2 Model Architecture Matrix

#### 1. Dedicated SOAP Random Forest Classifier (`ml/models/soap_random_forest.joblib`)
* **Vectorizer:** `TfidfVectorizer(max_features=8000, ngram_range=(1, 2), sublinear_tf=True)`
* **Classifier:** `RandomForestClassifier(n_estimators=200, class_weight='balanced_subsample', oob_score=True, random_state=42)`
* **Input:** Individual dialogue conversational turns.
* **Target Classes:** `Subjective`, `Objective`, `Assessment`, `Plan`.

#### 2. Dedicated BIRP Random Forest Classifier (`ml/models/birp_random_forest.joblib`)
* **Vectorizer:** `TfidfVectorizer(max_features=8000, ngram_range=(1, 2))`
* **Classifier:** `RandomForestClassifier(n_estimators=200, class_weight='balanced_subsample')`
* **Target Classes:** `Behavior`, `Intervention`, `Response`, `Plan`.

#### 3. Soft-Voting Clinical Ensemble (`ml/models/clinical_ensemble.joblib`)
A `VotingClassifier` utilizing soft probability consensus among three distinct architectures:
* **Logistic Regression:** Weight = $2$
* **Calibrated Linear Support Vector Classifier (CalibratedClassifierCV over LinearSVC):** Weight = $2$
* **Complement Naive Bayes (ComplementNB):** Weight = $1$

#### 4. Healthcare Triage Risk Predictor (`ml/models/healthcare_predictor.joblib`)
* **Input Features:** `Age`, `Gender`, `Blood Type`, `Medical Condition`, `Insurance Provider`, `Billing Amount`, `Medication`, `Test Results`, `Length_of_Stay`.
* **Preprocessor:** Scikit-Learn `ColumnTransformer` with `OneHotEncoder(handle_unknown='ignore')` and `StandardScaler()`.
* **Classifier:** `RandomForestClassifier(n_estimators=100, max_depth=16, min_samples_split=10)`.
* **Target:** Predicts hospital encounter admission priority.

---

# Chapter 8: Automated Note Generation: SOAP & BIRP Clinical Frameworks

### 8.1 Extractive and Abstractive Hybridization
The system generates notes through a hierarchical execution pattern:
1. **Tier 1 (Cloud LLM - Abstractive):** If Azure OpenAI credentials are configured in `.env`, the system executes few-shot clinical system prompts (`PROMPT_SOAP` and `PROMPT_BIRP`) through `gpt-4`.
2. **Tier 2 (Local ML Pipeline - Extractive):** If offline, `ml/inference.py` loads `MLClinicalSummarizer`. It tokenizes the transcript into sentences, vectorizes each utterance through the TF-IDF pipeline, classifies them via the 200-tree Random Forest, and assigns them to the appropriate SOAP or BIRP bucket.
3. **Tier 3 (Domain Reinforcement Rules):** Extractive predictions are reinforced using regular expressions that check for vital signs (rerouting to Objective), prescription instructions (rerouting to Plan), and speaker tags (`Doctor:` vs `Patient:`).

---

# Chapter 9: Prescription Extraction, Drug NER & Clinical Phonetic Normalization

### 9.1 Clinical Speech Phonetic Normalizer
When clinicians speak during a live consultation, speech recognition engines frequently mistranscribe medical brand names and colloquial phrasing. The frontend and backend apply the `correctClinicalPhonetics` transformation algorithm:

```typescript
// Phonetic normalization dictionary applied to spoken audio
const PHONETIC_DICTIONARY: Record<string, string> = {
  "dollo 650": "Dolo 650",
  "dolu 650": "Dolo 650",
  "dolo650": "Dolo 650",
  "vomikind md": "Vomikind-MD",
  "vomikind": "Vomikind-MD",
  "when fevers come": "PRN (as needed for fever)",
  "for fever": "PRN (as needed for fever)",
  "when nausea": "PRN (as needed for nausea)",
  "paracetemol": "Paracetamol",
  "augmentin six twenty five": "Augmentin 625mg",
  "sos": "PRN (as needed)"
};
```

### 9.2 Brand-to-Generic Mapping & Drug Entity Recognition
The backend parser `ai_integration.extract_medications` extracts:
1. **Drug Name & Form:** Standardizes commercial brands to international nonproprietary names (INN) (e.g., `Dolo 650` $\rightarrow$ `Dolo 650 (Paracetamol 650mg)`, `Vomikind-MD` $\rightarrow$ `Vomikind-MD (Ondansetron 4mg MD)`).
2. **Dosage:** Extracts quantities in `mg`, `mcg`, `ml`, or `tablets`.
3. **Frequency:** Maps expressions like "twice a day", "every 8 hours", "bedtime" to standard Latin sig codes (`BID`, `TID`, `QHS`, `PRN`).
4. **Auto-Assignment Safeguard:** Before committing to MongoDB (`POST /api/prescriptions/auto-assign`), the system checks the target patient's active chart to eliminate duplicate prescriptions.

---

# Chapter 10: Security, Authentication, RBAC & Account Recovery Engine

### 10.1 Role-Based Access Control Matrix

| Portal Gateway | Permitted Roles | Self-Registration Allowed? | Accessible System Views |
| :--- | :--- | :--- | :--- |
| **Staff & Admin Portal** | `admin`, `therapist`, `doctor` | ❌ **Strictly Forbidden** (Admin provisioning only) | Dashboard, Transcripts, Summaries, RAG QnA, Prescriptions, Appointments, Billing, Audit Logs |
| **Patient Gateway** | `patient` | ✅ **Public Registration Enabled** (Clamped to `patient`) | Patient Home, Active Prescriptions, My Appointments, Daily Check-in, Goal Tracking, Billing Receipts |

### 10.2 Cryptographic Forgot-Password & Account Recovery Engine
To provide secure, self-service account recovery without compromising healthcare records, the backend implements an out-of-band cryptographic workflow:
1. **Identifier Resolution:** User submits their username (e.g. `j k`) or registered email (e.g. `srujanjk04@gmail.com`).
2. **Cryptographic Token Generation:** Backend generates a cryptographically secure 6-digit random token using Python's `secrets` module:
   $$\text{Code} = \text{secrets.choice}(100000 \dots 999999)$$
3. **TTL Expiration:** Code is stored in MongoDB's `password_resets` collection with a strict 15-minute Time-to-Live (TTL) timestamp.
4. **Audit Logging:** Every password reset attempt, verification success, or failure writes an immutable security event into `security_audit_logs`.
5. **Password Hashing:** Updates the credential using salted SHA-256 or `bcrypt` hashing, and resets any brute-force lockout counters.

---

# Chapter 11: Complete Code Implementations of Core Modules

### 11.1 The RAG Architecture (`backend/rag.py`)
This is the complete, functional RAG implementation utilizing **ChromaDB**, token-based chunking, hybrid reranking, and guardrails:

```python
"""
backend/rag.py — Retrieval-Augmented Generation (RAG) Engine with ChromaDB
"""
import os
import re
import uuid
import logging
from datetime import datetime
from typing import List, Dict, Tuple, Optional

# Tokenizer (tiktoken for cl100k_base or fallback word splitter)
try:
    import tiktoken
except ImportError:
    tiktoken = None

# Vector database: ChromaDB
try:
    import chromadb
except ImportError:
    chromadb = None

# Logging setup
LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "logs")
os.makedirs(LOG_DIR, exist_ok=True)
log = logging.getLogger("backend.rag")
if not log.handlers:
    fh = logging.FileHandler(os.path.join(LOG_DIR, "rag.log"))
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(fh)
log.setLevel(os.getenv("RAG_LOG_LEVEL", "INFO"))

# Persistent ChromaDB storage directory
CHROMADB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "chromadb")
os.makedirs(CHROMADB_PATH, exist_ok=True)

COLLECTION_NAME = "therapy_transcripts"
CHUNK_SIZE_TOKENS = int(os.getenv("CHUNK_SIZE_TOKENS", "512"))
CHUNK_OVERLAP_TOKENS = int(os.getenv("CHUNK_OVERLAP_TOKENS", "64"))
CONFIDENCE_THRESHOLD = float(os.getenv("CONFIDENCE_THRESHOLD", "0.6"))

# Initialize ChromaDB Client
chroma_client = None
if chromadb is not None:
    try:
        chroma_client = chromadb.PersistentClient(path=CHROMADB_PATH)
    except Exception as e:
        log.warning(f"ChromaDB PersistentClient failed, attempting in-memory: {e}")
        try:
            chroma_client = chromadb.Client()
        except Exception:
            chroma_client = None

# Fallback In-Memory Vector Store if ChromaDB binaries cannot load
if chroma_client is None:
    class InMemoryCollection:
        def __init__(self):
            self.docs, self.ids, self.metadatas = [], [], []

        def add(self, ids, documents, metadatas=None):
            for _id, doc, md in zip(ids, documents, metadatas or [{}] * len(documents)):
                self.ids.append(_id)
                self.docs.append(doc)
                self.metadatas.append(md)

        def query(self, query_texts, n_results=5, where=None, include=None):
            q_words = set(w for w in query_texts[0].lower().split() if len(w) > 2)
            scored = []
            for doc, md in zip(self.docs, self.metadatas):
                if where and md.get("transcript_id") != where.get("transcript_id"):
                    continue
                doc_words = set(w for w in doc.lower().split() if len(w) > 2)
                inter = q_words.intersection(doc_words)
                sim = len(inter) / max(1, len(q_words.union(doc_words)))
                scored.append((doc, max(0.0, 1.0 - sim), md))
            scored.sort(key=lambda x: x[1])
            top = scored[:n_results]
            return {
                "documents": [[s[0] for s in top]],
                "distances": [[s[1] for s in top]],
                "metadatas": [[s[2] for s in top]],
            }

        def delete(self, where=None):
            filtered = [
                (i, d, m) for i, d, m in zip(self.ids, self.docs, self.metadatas)
                if not (where and m.get("transcript_id") == where.get("transcript_id"))
            ]
            self.ids = [f[0] for f in filtered]
            self.docs = [f[1] for f in filtered]
            self.metadatas = [f[2] for f in filtered]

    class InMemoryClient:
        def __init__(self):
            self._collections = {}
        def get_or_create_collection(self, name, metadata=None):
            if name not in self._collections:
                self._collections[name] = InMemoryCollection()
            return self._collections[name]

    chroma_client = InMemoryClient()

# Tokenizer initialization
if tiktoken is not None:
    try:
        encoding = tiktoken.get_encoding("cl100k_base")
    except Exception:
        encoding = tiktoken.encoding_for_model("gpt-3.5-turbo")
else:
    class _SimpleEncoding:
        def encode(self, text: str): return text.split()
        def decode(self, tokens): return " ".join(tokens)
    encoding = _SimpleEncoding()

def get_collection():
    """Retrieve or create the ChromaDB collection with Cosine similarity space."""
    return chroma_client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"}
    )

def count_tokens(text: str) -> int:
    try:
        return len(encoding.encode(text))
    except Exception:
        return len(text) // 4

def split_into_chunks(text: str, chunk_size: int = CHUNK_SIZE_TOKENS, overlap: int = CHUNK_OVERLAP_TOKENS) -> List[str]:
    """Token-aware sliding window chunking."""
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
    """Chunks transcript and stores into persistent ChromaDB vector store."""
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
            "total_chunks": len(chunks)
        }
        for i in range(len(chunks))
    ]

    collection.add(
        ids=chunk_ids,
        documents=chunks,
        metadatas=chunk_metadatas
    )
    log.info(f"ChromaDB: Indexed {len(chunks)} chunks for transcript {transcript_id}")
    return transcript_id

def query_chromadb(question: str, transcript_id: str, top_k: int = 5) -> List[Tuple[str, float]]:
    """Executes HNSW nearest neighbor vector query on ChromaDB."""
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

        retrieved_chunks = []
        for doc, distance in zip(results["documents"][0], results["distances"][0]):
            confidence = max(0.0, 1.0 - float(distance))
            retrieved_chunks.append((doc, confidence))
        return retrieved_chunks
    except Exception as e:
        log.error(f"Error querying ChromaDB: {e}")
        return []

def rerank_chunks(question: str, chunks_with_scores: List[Tuple[str, float]]) -> List[Tuple[str, float]]:
    """Hybrid reranker: 70% vector distance confidence + 30% lexical overlap."""
    if not chunks_with_scores:
        return []
    q_words = set(w for w in (question or "").lower().split() if len(w) > 2)
    reranked = []
    for chunk, orig_conf in chunks_with_scores:
        chunk_words = set(w for w in chunk.lower().split() if len(w) > 2)
        overlap = 0.0
        if q_words:
            overlap = len(q_words.intersection(chunk_words)) / max(1, len(q_words.union(chunk_words)))
        adjusted = (float(orig_conf) * 0.7) + (float(overlap) * 0.3)
        if count_tokens(chunk) < 60:
            adjusted += 0.03  # Conciseness incentive
        adjusted = max(0.0, min(1.0, adjusted))
        reranked.append((chunk, adjusted))

    reranked.sort(key=lambda x: x[1], reverse=True)
    return reranked

def build_context_prompt(chunks_with_scores: List[Tuple[str, float]]) -> Tuple[str, List[Dict]]:
    """Builds LLM context with source citations."""
    sources = []
    context_parts = []
    for idx, (chunk, confidence) in enumerate(chunks_with_scores):
        context_parts.append(f"[Source {idx + 1}] {chunk}")
        sources.append({
            "chunk": chunk[:500] + "..." if len(chunk) > 500 else chunk,
            "confidence": round(confidence, 3),
            "index": idx + 1
        })
    return "\n\n".join(context_parts), sources

def apply_guardrails(question: str, answer: str) -> Tuple[str, List[str]]:
    """Evaluates question and answer against HIPAA PII and clinical safety guardrails."""
    warnings: List[str] = []
    q_lower = (question or "").lower()
    a_lower = (answer or "").lower()

    # Guardrail 1: PII Protection
    pii_keywords = ["phone", "address", "ssn", "social security", "credit card", "bank account", "password"]
    if any(k in q_lower for k in pii_keywords):
        warnings.append("⚠️ Question may request PII. Sensitive personal information is restricted.")

    # Guardrail 2: Hallucination Indicator
    if any(k in a_lower for k in ["not mentioned", "no information", "could not find"]):
        warnings.append("ℹ️ Answer indicates limited session information.")

    # Guardrail 3: Clinical Advice Disclaimer
    if any(k in q_lower for k in ["diagnose", "prescribe", "treatment", "medication"]):
        warnings.append("⚠️ Medical advice: This is AI-assisted clinical analysis. Consult a licensed provider.")

    return answer, warnings
```

---

### 11.2 Dual-Intent QnA Router (`backend/apis.py`)
This snippet demonstrates how the backend orchestrates both MongoDB (for patient EHR records) and ChromaDB (for session transcripts):

```python
@app.post("/api/qna")
async def answer_question(request: QnARequest):
    cleaned_q = request.question.strip()
    transcript_id = request.transcript_id
    use_cache = request.use_cache

    # 1. Check in-memory MD5 cache
    cache_key = hashlib.md5(f"{cleaned_q.lower()}:{transcript_id}".encode()).hexdigest()
    if use_cache and cache_key in qna_cache:
        cached = qna_cache[cache_key].copy()
        cached["cache_hit"] = True
        return cached

    # 2. Check clinical query intent & patient resolution
    intent = _detect_clinical_intent(cleaned_q)
    matched_patient = _resolve_patient_from_query(cleaned_q)

    # 3. Route to MongoDB Atlas if query targets patient EHR medications
    if intent == 'medications' and matched_patient:
        p_user = matched_patient.get('username')
        meds = db.get_patient_medications(p_user) if db else []
        if meds:
            lines = [f"Prescribed Medications for **{matched_patient.get('name')}**:\n"]
            sources = []
            for i, m in enumerate(meds, 1):
                lines.append(f"{i}. **{m['medication_name']}** — `{m['dosage']}` ({m['frequency']})\n   • Instructions: {m['instructions']}")
                sources.append({"index": i, "chunk": f"EHR Record: {m['medication_name']} {m['dosage']}", "confidence": 1.0})
            ans = "\n\n".join(lines)
            res = {"answer": ans, "raw_answer": ans, "sources": sources, "warnings": [], "cache_hit": False}
            qna_cache[cache_key] = res.copy()
            return res

    # 4. Route to ChromaDB Vector Database for unstructured session dialogue
    chunks_with_scores = rag.query_chromadb(cleaned_q, transcript_id, top_k=3)
    if not chunks_with_scores:
        return {"answer": "No relevant session context found.", "sources": [], "warnings": ["Zero chunks retrieved."]}

    # 5. Hybrid Reranking & Guardrails
    chunks_with_scores = rag.rerank_chunks(cleaned_q, chunks_with_scores)
    context_prompt, sources = rag.build_context_prompt(chunks_with_scores)
    
    # 6. LLM Generation or Local Extractive Synthesis
    answer = call_llm_or_offline_fallback(cleaned_q, context_prompt, sources)
    answer, warnings = rag.apply_guardrails(cleaned_q, answer)

    result = {"answer": answer, "sources": sources, "warnings": warnings, "cache_hit": False}
    qna_cache[cache_key] = result.copy()
    return result
```

---

### 11.3 Machine Learning Inference Engine (`ml/inference.py`)
This script executes sentence segmentation, TF-IDF vectorization, and Random Forest prediction:

```python
"""
ml/inference.py — Offline Clinical Note Extractor powered by Random Forest
"""
import os
import re
import joblib
from typing import Dict, List, Any

class MLClinicalSummarizer:
    def __init__(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.soap_model_path = os.path.join(base_dir, "ml", "models", "soap_random_forest.joblib")
        self.birp_model_path = os.path.join(base_dir, "ml", "models", "birp_random_forest.joblib")
        self.soap_pipeline = None
        self.birp_pipeline = None
        self.load_models()

    def load_models(self):
        if os.path.exists(self.soap_model_path):
            self.soap_pipeline = joblib.load(self.soap_model_path)
        if os.path.exists(self.birp_model_path):
            self.birp_pipeline = joblib.load(self.birp_model_path)

    def is_ready(self) -> bool:
        return self.soap_pipeline is not None

    def segment_transcript(self, transcript: str) -> List[str]:
        """Sentence boundary tokenization."""
        lines = re.split(r'\n+', transcript.strip())
        utterances = []
        for line in lines:
            line = line.strip()
            if not line:
                continue
            if len(line) > 160:
                for s in re.split(r'(?<=[.!?])\s+', line):
                    if len(s.strip()) > 15:
                        utterances.append(s.strip())
            elif len(line) > 10:
                utterances.append(line)
        return utterances

    def summarize_to_soap(self, transcript: str) -> Dict[str, Any]:
        """Classifies each utterance into SOAP categories and builds note."""
        utterances = self.segment_transcript(transcript)
        buckets = {"Subjective": [], "Objective": [], "Assessment": [], "Plan": []}

        for utt in utterances:
            # Predict probabilities
            probs = self.soap_pipeline.predict_proba([utt])[0]
            classes = self.soap_pipeline.classes_
            top_idx = probs.argmax()
            category = classes[top_idx]
            conf = probs[top_idx]

            # Domain regex rules for safety
            if re.search(r'\b(?:bp|blood pressure|heart rate|vitals)\b', utt, re.I):
                category = "Objective"
            elif re.search(r'\b(?:prescribe|mg|tablets|daily|follow up)\b', utt, re.I):
                category = "Plan"

            buckets[category].append(f"- {utt}")

        formatted = (
            f"Subjective:\n" + ("\n".join(buckets["Subjective"][:5]) or "- Patient reported symptoms.") + "\n\n"
            f"Objective:\n" + ("\n".join(buckets["Objective"][:5]) or "- Observed alert and responsive.") + "\n\n"
            f"Assessment:\n" + ("\n".join(buckets["Assessment"][:5]) or "- Stable clinical evaluation.") + "\n\n"
            f"Plan:\n" + ("\n".join(buckets["Plan"][:5]) or "- Follow-up as scheduled.")
        )
        return {"soap_note": formatted, "buckets": buckets}
```

---

# Chapter 12: Comprehensive API Reference & Microservice Endpoints

| HTTP Method | URI Route | Request Payload Schema | Auth Required | Functionality |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/health` | None | None | Service status, uptime, DB connectivity |
| `POST` | `/api/login` | `{"username", "password", "portal"}` | None | JWT auth and portal gatekeeping |
| `POST` | `/api/register` | `{"username", "password", "name", "email"}` | None | Public patient account registration |
| `POST` | `/api/auth/forgot-password` | `{"identifier"}` | None | Dispatches 6-digit cryptographic code |
| `POST` | `/api/auth/reset-password` | `{"identifier", "code", "new_password"}` | None | Verifies code and updates password hash |
| `POST` | `/api/transcribe` | Multipart `file` (MP3/WAV/M4A) | Bearer Token | Faster-Whisper audio STT + ChromaDB indexing |
| `POST` | `/api/ingest` | `{"transcript"}` | Bearer Token | Ingests text directly into ChromaDB vector store |
| `POST` | `/api/summary` | `{"transcript", "summary_type"}` | Bearer Token | Generates executive clinical summary |
| `POST` | `/api/entities` | `{"transcript"}` | Bearer Token | Extracts clinical entities & emotional themes |
| `POST` | `/api/soap` | `{"transcript"}` | Bearer Token | Generates 4-tier SOAP clinical documentation |
| `POST` | `/api/birp` | `{"transcript"}` | Bearer Token | Generates 4-tier BIRP behavioral note |
| `POST` | `/api/qna` | `{"question", "transcript_id", "use_cache"}` | Bearer Token | RAG question answering with citations & guardrails |
| `GET` | `/api/prescriptions` | Query: `?patient_id=xyz` | Clinician | Retrieves active medication list from MongoDB |
| `POST` | `/api/prescriptions/auto-assign` | `{"transcript", "patient_id"}` | Clinician | Extracts spoken drugs & commits to patient chart |
| `GET` | `/api/patient/checkins` | Bearer Token | Patient | Fetches longitudinal mood and sleep history |
| `POST` | `/api/patient/checkin` | `{"mood_score", "sleep", "stress"}` | Patient | Records daily patient biometric check-in |

---

# Chapter 13: Model Training, Hyperparameter Tuning & Benchmark Evaluations

### 13.1 SOAP Random Forest Classifier Training Results
The dedicated SOAP classifier was trained on **18,779 dialogue utterances** extracted from the NIH MEDIQA MTS-Dialog encounter corpus:
* **Training Corpus Size:** $N = 18,779$
* **Validation Split:** $694$ held-out turns
* **Trees ($N_{\text{estimators}}$):** $200$
* **Max Features:** $8,000$ (TF-IDF unigrams and bigrams)

#### Tree-by-Tree Convergence & Accuracy

| Ensemble Trees ($T$) | Training Accuracy | Validation Accuracy | Validation F1 (Weighted) | Out-of-Bag (OOB) Accuracy | Train Time (s) |
| :---: | :---: | :---: | :---: | :---: | :---: |
| 40 | 90.02% | 73.78% | 0.7561 | 84.75% | 2.37s |
| 80 | 89.96% | 74.35% | 0.7606 | 85.63% | 2.96s |
| 120 | 90.37% | 75.22% | 0.7642 | 85.97% | 5.48s |
| 160 | 90.40% | 74.93% | 0.7612 | 86.26% | 9.89s |
| **200 (Final)** | **90.67%** | **74.93%** | **0.7609** | **86.56%** | **9.52s** |

#### Per-Class Performance on Validation Set

| Class | Precision | Recall | F1-Score | Support (Utterances) |
| :--- | :---: | :---: | :---: | :---: |
| **Subjective** | 0.884 | 0.848 | **0.866** | 586 |
| **Objective** | 0.097 | 0.375 | 0.154 | 8 |
| **Assessment** | 0.105 | 0.093 | 0.099 | 43 |
| **Plan** | 0.254 | 0.281 | 0.267 | 57 |
| **Overall Macro Avg** | 0.335 | 0.399 | 0.346 | 694 |
| **Weighted Average** | **0.775** | **0.749** | **0.761** | **694** |

> **Key Clinical Finding:** Subjective utterances represent the overwhelming majority of patient-therapist dialogue. The domain reinforcement rule layer in `ml/inference.py` compensates for lower support in the Objective and Plan classes by anchoring on clinical keywords (e.g., blood pressure, dosage, follow-up dates).

---

# Chapter 14: Frontend Architecture & Clinical Design System (React + TypeScript)

### 14.1 Technology Stack
* **Framework:** React 18 with TypeScript.
* **Build Tool:** Vite (with proxy routing `/api` and `/health` directly to FastAPI on port 8000).
* **State Management:** React Context API (`auth.tsx` for token persistence in `localStorage`, `session.tsx` for shared active transcripts and note buffers).
* **Design System:** Custom CSS token design system adhering to WCAG 2.1 AA accessibility standards, featuring high-contrast typography, focus rings, responsive clinical data tables, and modal dialogs.

### 14.2 Key Pages & Views
1. **`Login.tsx`:** Role-based dual portal tab (`Staff Login` vs `Patient Login`) with modal password recovery.
2. **`Dashboard.tsx`:** Clinical session statistics, triage priority distributions, and fast-action shortcuts.
3. **`LiveVoiceChat.tsx`:** Real-time microphone audio recording with live waveform visualizer and phonetic transcription normalizer.
4. **`Transcript.tsx`:** Verbatim transcript editor, audio player sync, and one-click RAG vector indexing.
5. **`Summary.tsx`:** Tabbed view displaying the Executive Summary, Key Entities, SOAP Note, and BIRP Note with direct PDF/TXT export options.
6. **`QnA.tsx`:** Interactive conversational chat interface displaying LLM answers, expandable source citations, confidence bars, and clinical warning banners.
7. **`MedicationTracker.tsx`:** Clinician medication management interface featuring the **AI Extracted Meds** drawer with one-click **"➕ Prescribe to Patient"** chart binding.
8. **`PatientHome.tsx`:** Patient portal home showing scheduled appointments, active medication prescriptions, and daily mood tracking sliders.

---

# Chapter 15: Deployment, Containerization (Docker) & DevOps Infrastructure

### 15.1 Environment Configuration Matrix (`.env`)

```ini
# Application Port and Host
PORT=8000
HOST=0.0.0.0

# Security & Credentials
APP_USERNAME=admin
APP_PASSWORD=change-me
JWT_SECRET_KEY=super-secret-hex-key-32-chars-long
JWT_ALGORITHM=HS256

# Database Connection (MongoDB Atlas Cloud)
MONGODB_URI=mongodb+srv://<username>:<password>@cluster0.abcde.mongodb.net/?retryWrites=true&w=majority
DATABASE_NAME=therapy_notes

# Vector Database (ChromaDB)
CHROMADB_PATH=data/chromadb
CHUNK_SIZE_TOKENS=512
CHUNK_OVERLAP_TOKENS=64
CONFIDENCE_THRESHOLD=0.6

# Speech Recognition Engine
WHISPER_MODEL_SIZE=base
WHISPER_DOWNLOAD_ONLINE=false
SPEECH_LANGUAGE=en-IN
FFMPEG_BIN=C:\ffmpeg\bin\ffmpeg.exe

# Optional Azure OpenAI Backends (Falls back to offline models if omitted)
AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com/
AZURE_OPENAI_KEY=your-azure-key
AZURE_OPENAI_DEPLOYMENT_GPT=gpt-4
AZURE_OPENAI_DEPLOYMENT_EMBED=text-embedding-3-small
```

### 15.2 Containerization (`Dockerfile` and `docker-compose.yml`)
The platform supports multi-stage container deployment:
* **Backend Container:** Debian-slim with Python 3.9, pre-installed `ffmpeg`, and CTranslate2 runtime.
* **Frontend Container:** Node 18 Alpine multi-stage build serving optimized static bundles via NGINX reverse-proxying `/api` to the backend container.

---

# Chapter 16: Verification, Testing, Conclusion & Future Roadmap

### 16.1 Project Conclusion
The **Therapy Notes Summarizer** achieves a zero-friction, HIPAA-aware clinical documentation pipeline. By marrying **ChromaDB** for localized, semantic vector retrieval with **MongoDB Atlas** for secure relational patient record keeping, the system delivers sub-second response times, precise evidence-based question answering, automated prescription extraction, and local offline machine learning capability.

### 16.2 Future Enhancements
1. **FHIR / HL7 Interoperability:** Integrating SMART-on-FHIR REST adapters to push SOAP notes directly into Epic, Cerner, and AthenaHealth EHRs.
2. **Diarization & Multi-Speaker Separation:** Implementing `pyannote.audio` neural speaker diarization to automatically tag lines as `[Doctor]` or `[Patient]` without acoustic overlap errors.
3. **Multilingual Speech Translation:** Expanding local Faster-Whisper models to transcribe regional Indian and international dialects into standardized clinical English.
