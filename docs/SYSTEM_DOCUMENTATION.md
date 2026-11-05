# Therapy Notes Summarizer — System Architecture & Feature Documentation

**Project:** Therapy Notes Summarizer & Clinical EHR Gateway  
**Date:** October 2026  
**Version:** 1.2.0  
**Status:** Production Ready  

---

## Executive Summary

The **Therapy Notes Summarizer** is a full-stack clinical documentation and practice management system. It bridges real-time doctor-patient spoken consultations with automated medical record generation (SOAP & BIRP clinical notes), AI-driven drug extraction, automated prescription assignment, patient portal access, and secure account recovery.

The platform is built on:
* **Frontend:** React 18, TypeScript, Vite, responsive custom clinical design system.
* **Backend:** FastAPI (Python 3.9), Uvicorn asynchronous server.
* **Database:** MongoDB Atlas (Cloud NoSQL) with persistent collections and cryptographic security audit trails.
* **AI & NLP Subsystem:** Local scikit-learn ML models (Random Forest, Ensemble), regex-driven clinical dictionaries, and offline Faster-Whisper speech-to-text.

---

## 1. User Authentication & Account Recovery Subsystem

### 1.1 Dual-Portal Security Architecture
The platform enforces role-based separation:
1. **Clinical & Admin Staff Gateway (`portal: "admin"`):**
   * Reserved for licensed clinicians, therapists, and clinic administrators.
   * Self-registration is strictly blocked to maintain HIPAA compliance.
2. **Client & Patient Portal (`portal: "patient"`):**
   * Accessible by registered clients and patients for viewing homework, appointments, mood check-ins, and active prescriptions.
   * Allows public self-registration with automatic role clamping to `patient`.

### 1.2 Default System Accounts & Verified Credentials

| Portal / Role | Full Name | Username | Registered Email | Password | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Patient Gateway** | **Srujan J K Upadhya** | `j k` | `srujanjk04@gmail.com` | `password123` | **Active in MongoDB** |
| **Patient Gateway** | Alex Johnson | `patient_alex` | `alex.j@example.com` | `password123` | **Active in MongoDB** |
| **Patient Gateway** | Sarah Miller | `sarah_m` | `sarah.m@example.com` | `password123` | **Active in MongoDB** |
| **Staff Gateway** | Dr. Alex Admin | `admin` | `admin@clinic.com` | `admin123` | **Active in MongoDB** |
| **Staff Gateway** | Dr. Emily Smith | `doctor` | `emily.smith@clinic.com` | `doctor123` | **Active in MongoDB** |

> [!TIP]
> **Flexible Sign-In:** Users can log in using either their **Username** (e.g. `j k`) or their **Registered Email Address** (e.g. `srujanjk04@gmail.com`).

---

### 1.3 Forgot Password & Account Recovery Engine

```mermaid
sequenceDiagram
    autonumber
    actor User as Patient / Clinician
    participant UI as Login Page (React)
    participant API as FastAPI Backend (:8000)
    participant DB as MongoDB Atlas

    User->>UI: Clicks "Forgot Password?"
    UI->>User: Displays Recovery Screen (Username or Email input)
    User->>UI: Enters "srujanjk04@gmail.com" or "j k"
    UI->>API: POST /api/auth/forgot-password { identifier }
    API->>DB: Query users collection ($or: [username, email])
    DB-->>API: User Record Found
    API->>API: Generate 6-Digit Code (e.g., 607468)
    API->>DB: Store code in password_resets (15 min TTL)
    API->>DB: Log security event: PASSWORD_RESET_REQUESTED
    API-->>UI: Return masked email (s***4@gmail.com) & demo code
    UI->>User: Display Step 2 (Code input + New Password fields)
    User->>UI: Enters Code + New Password (min 6 chars)
    UI->>API: POST /api/auth/reset-password { identifier, code, new_password }
    API->>DB: Verify code & expiry in password_resets
    API->>API: Hash new password via bcrypt (or SHA-256 fallback)
    API->>DB: Update password_hash in users collection
    API->>API: Clear brute-force lockout records
    API->>DB: Log security event: PASSWORD_RESET_SUCCESS
    API-->>UI: 200 OK (Password updated)
    UI->>User: Redirect to Sign-in with prefilled username & success banner
```

---

## 2. Clinical Voice Consultation & Auto-Prescription Pipeline

### 2.1 The Clinical Extraction Engine
During a live consultation (microphone or audio file upload), the doctor speaks instructions:
> *"Patient has fever and vomiting. Prescribing Dolo 650 when fever comes, and Vomikind-MD for nausea."*

1. **Phonetic Normalization (`correctClinicalPhonetics`):**
   * Normalizes spoken variations (e.g. `dollo 650`, `dolu 650`, `when fevers come`, `vomikind md`) into standardized clinical nomenclature.
   * Automatically deduplicates nested PRN tags (e.g. `PRN (PRN (as needed))` $\rightarrow$ `PRN (as needed)`).
2. **Entity & Medication Recognizer (`ai_integration.extract_medications`):**
   * Detects drugs, dosage, frequency, and administration instructions.
   * Maps common brand names to active pharmaceutical formulations:
     * `Dolo 650` $\rightarrow$ `Dolo 650 (Paracetamol)`, Analgesic / Antipyretic
     * `Vomikind-MD` $\rightarrow$ `Vomikind-MD (Ondansetron)`, Antiemetic

### 2.2 Auto-Assignment Safeguards
When a doctor speaks or generates a note:
* **Selected Patient Binding:** The voice consultation binds directly to the active patient chosen in the top dropdown (e.g. `patient_alex`).
* **Deduplication Safeguard:** Before inserting into MongoDB, the backend endpoint `POST /api/prescriptions/auto-assign` checks the patient’s existing medication list. If a drug is already active on their chart, duplicate entries are prevented.
* **One-Click Manual Assignment:** In **Medication Tracker $\rightarrow$ AI Extracted Meds**, clinicians can click **"➕ Prescribe to Patient"** on any extracted card to pre-fill the prescription modal and assign it to any patient.

---

## 3. Machine Learning Models & Datasets Reference

### 3.1 Datasets Overview

| Dataset Identifier | Storage Location | Record Count | Features | Purpose |
| :--- | :--- | :--- | :--- | :--- |
| **Healthcare Dataset** | `data/healthcare_dataset.csv` | **55,500 records** | 15 columns | Triage risk prediction, billing correlation, medication distributions |
| **MTS-Dialog Main Set** | `data/MTS-Dialog-main/.../TrainingSet.csv` | **1,201 encounters** | 4 columns | Doctor-patient dialogue section classification |
| **MTS-Dialog Augmented** | `data/MTS-Dialog-main/.../3603-Pairs.csv` | **3,603 encounters** | 4 columns | Multilingual back-translated synthetic dialogue enrichment |
| **MTS-Dialog Benchmarks** | `data/MTS-Dialog-main/.../TestSet-1 & 2.csv` | **400 encounters** | 4 columns | Standard NIH MEDIQA clinical summarization benchmarks |

### 3.2 Model Asset Catalog (`ml/models/`)

| Model Asset | File | Architecture | Hyperparameters | Output |
| :--- | :--- | :--- | :--- | :--- |
| **SOAP Classifier** | `soap_random_forest.joblib` | TF-IDF + Random Forest | 200 trees, 8,000 features | SOAP section categorization |
| **Healthcare Risk Model** | `healthcare_predictor.joblib` | Preprocessor + Random Forest | 100 trees, max depth 16 | Emergency vs Urgent vs Elective |
| **Clinical Ensemble** | `clinical_ensemble.joblib` | Soft-Voting Classifier | LR (w=2) + SVC (w=2) + CNB (w=1) | Consensus prediction |
| **Knowledge Base** | `healthcare_knowledge.json` | Statistical Graph | 55,500 distributions | Medication-condition correlations |
| **Speech-to-Text** | `faster-whisper` | CTranslate2 Transformer | Beam size: 5, language: `en-IN`/multilingual | Verbatim transcripts |

---

## 4. MongoDB Atlas Database Schema

All collections reside on the cloud cluster `Cluster0` (`database: therapy_notes`):

```mermaid
erDiagram
    USERS ||--o{ APPOINTMENTS : books
    USERS ||--o{ PATIENT_MEDICATIONS : receives
    USERS ||--o{ PATIENT_CHECKINS : submits
    USERS ||--o{ PATIENT_GOALS : tracks
    USERS ||--o{ TRANSACTIONS : pays
    USERS ||--o{ PASSWORD_RESETS : verifies

    USERS {
        string id PK
        string username UK
        string password_hash
        string name
        string role
        string email
        string created_at
    }

    PATIENT_MEDICATIONS {
        string id PK
        string username FK
        string medication_name
        string dosage
        string frequency
        string instructions
        string prescribed_by
        string created_at
    }

    PASSWORD_RESETS {
        string username FK
        string code
        string expires_at
        string created_at
    }

    SECURITY_AUDIT_LOGS {
        string id PK
        string event_type
        string username
        string role
        string ip_address
        string details
        string created_at
    }
```

---

## 5. API Endpoints Reference Matrix

| Method | Endpoint | Description | Auth / Role |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/login` | Authenticate user, verify portal role, return JWT token | Public |
| `POST` | `/api/register` | Self-register new patient account | Public (Patient only) |
| `POST` | `/api/auth/forgot-password` | Generate 6-digit recovery code for username/email | Public |
| `POST` | `/api/auth/reset-password` | Verify recovery code and update password hash | Public |
| `GET` | `/api/admin/patients` | Retrieve all registered patients with summaries | Clinical Staff |
| `GET` | `/api/prescriptions` | Retrieve all active prescriptions | Clinical Staff |
| `POST` | `/api/prescriptions` | Create new prescription for a patient | Clinical Staff |
| `POST` | `/api/prescriptions/auto-assign` | Extract drugs from spoken dialogue & assign to patient | Clinical Staff |
| `PUT` | `/api/prescriptions/{id}` | Update dosage, frequency, or instructions | Clinical Staff |
| `DELETE` | `/api/prescriptions/{id}` | Discontinue / remove a prescription | Clinical Staff |
| `POST` | `/api/medications` | Extract raw medication mentions from text/report | Authenticated |
| `POST` | `/api/summary` | Generate clinical summary using local NLP models | Authenticated |
| `POST` | `/api/soap` | Segment transcript into SOAP categories | Authenticated |

---

## 6. Verification and Maintenance Guide

### 6.1 Starting the Application
From the workspace root (`d:\react\Therapy_notes_summarizer`):

```powershell
# 1. Start Backend FastAPI Server (Port 8000)
.\.venv\Scripts\python backend/main.py

# 2. Start Frontend Dev Server (Port 5173)
npm --prefix frontend run dev
```

### 6.2 Retraining ML Models
```powershell
# Train Healthcare Risk Predictor & Knowledge Base (55,500 records)
.\.venv\Scripts\python ml/train_healthcare_model.py

# Train SOAP NLP Classifier (MTS-Dialog Benchmark + Augmented)
.\.venv\Scripts\python ml/train_random_forest.py

# Train Soft-Voting Clinical Ensemble
.\.venv\Scripts\python ml/train_best_model.py
```

### 6.3 Building Frontend for Production
```powershell
npm --prefix frontend run build
```
*(Transpiles TypeScript and bundles via Vite with 0 errors).*
