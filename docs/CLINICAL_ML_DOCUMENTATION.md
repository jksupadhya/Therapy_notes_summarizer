# Clinical Machine Learning & Dataset Documentation

**Project:** Therapy Notes Summarizer  
**Date:** October 2026  
**Version:** 1.0.0  
**Status:** Production Ready  

---

## Executive Summary

The **Therapy Notes Summarizer** is an automated clinical documentation system that transforms unstructured doctor-patient audio sessions and dialogue transcripts into standardized clinical documentation (SOAP and BIRP notes), performs clinical entity extraction, and evaluates patient risk. 

The machine learning subsystem operates **completely offline and locally without external API dependencies**, utilizing specialized NLP pipelines and statistical models trained on clinical datasets.

---

## 1. Datasets Specification

The ML pipeline leverages two primary datasets: an enterprise-scale patient encounters dataset and the NIH/MEDIQA clinical dialogue benchmark dataset.

### 1.1 Dataset Summary Table

| Dataset Identifier | Storage Location | Record Count | Feature Count | Target Variable / Primary Application |
| :--- | :--- | :--- | :--- | :--- |
| **Healthcare Dataset** | `data/healthcare_dataset.csv` | **55,500 records** | **15 columns** | Clinical risk classification, patient triage, medication mapping |
| **MTS-Dialog Main Training Set** | `data/MTS-Dialog-main/Main-Dataset/MTS-Dialog-TrainingSet.csv` | **1,201 encounters** | **4 columns** | Core doctor-patient dialogue section classification |
| **MTS-Dialog Augmented Set** | `data/MTS-Dialog-main/Augmented-Data/...-3603-Pairs.csv` | **3,603 encounters** | **4 columns** | Multi-lingual back-translated dialogue enrichment |
| **MTS-Dialog Validation Set** | `data/MTS-Dialog-main/Main-Dataset/MTS-Dialog-ValidationSet.csv` | **100 encounters** | **4 columns** | Out-of-sample validation & hyperparameter optimization |
| **MTS-Dialog Test Set 1 (Chat)** | `data/MTS-Dialog-main/Main-Dataset/MTS-Dialog-TestSet-1-MEDIQA-Chat-2023.csv` | **200 encounters** | **4 columns** | Benchmark evaluation for conversation turn classification |
| **MTS-Dialog Test Set 2 (Sum)** | `data/MTS-Dialog-main/Main-Dataset/MTS-Dialog-TestSet-2-MEDIQA-Sum-2023.csv` | **200 encounters** | **4 columns** | Benchmark evaluation for clinical summarization |

---

### 1.2 Healthcare Dataset Schema (55,500 Records)

The file `data/healthcare_dataset.csv` represents clinical encounters across multiple hospital systems:

```
Total Rows: 55,500
Total Features: 15
File Size: ~8.2 MB
```

#### Detailed Column Inventory:
1. **`Name`** *(string)*: De-identified patient full name.
2. **`Age`** *(integer)*: Age of the patient (range: 18 – 85 years, mean: ~51.5 years).
3. **`Gender`** *(categorical)*: Biological sex (`Male`, `Female`).
4. **`Blood Type`** *(categorical)*: ABO & Rh blood groups (`A+`, `A-`, `B+`, `B-`, `AB+`, `AB-`, `O+`, `O-`).
5. **`Medical Condition`** *(categorical)*: Primary clinical diagnosis (`Asthma`, `Cancer`, `Diabetes`, `Hypertension`, `Arthritis`, `Obesity`).
6. **`Date of Admission`** *(date)*: Date the patient was formally admitted.
7. **`Doctor`** *(string)*: Attending physician name.
8. **`Hospital`** *(string)*: Healthcare facility name.
9. **`Insurance Provider`** *(categorical)*: Payer organization (`Aetna`, `Blue Cross`, `Cigna`, `Medicare`, `UnitedHealthcare`).
10. **`Billing Amount`** *(float)*: Total cost billed for the encounter in USD.
11. **`Room Number`** *(integer)*: Assigned room location.
12. **`Admission Type`** *(categorical - Target)*: Urgency level (`Emergency`, `Urgent`, `Elective`).
13. **`Discharge Date`** *(date)*: Date the patient was discharged.
14. **`Medication`** *(categorical)*: Primary prescribed drug (`Aspirin`, `Ibuprofen`, `Penicillin`, `Paracetamol`, `Lipitor`).
15. **`Test Results`** *(categorical)*: Diagnostic laboratory findings (`Normal`, `Abnormal`, `Inconclusive`).

#### Feature Engineering Applied:
* **`Length_of_Stay`**: Derived integer metric calculated as `(Discharge Date - Date of Admission).days`.

---

### 1.3 MTS-Dialog Benchmark Schema

Published as part of the NIH / National Library of Medicine MEDIQA-Chat & MEDIQA-Sum challenges (ACL / EACL 2023).

#### Column Definitions:
* **`ID`** *(string)*: Unique identifier for dialogue-section pair.
* **`section_header`** *(string)*: Clinical category tag assigned by clinical annotators:
  * `CC` (Chief Complaint)
  * `GENHX` (History of Present Illness / General History)
  * `FAM/SOCHX` (Family & Social History)
  * `ROS` (Review of Systems)
  * `EXAM` (Physical Examination)
  * `LABS` (Laboratory Diagnostics)
  * `IMAGING` (Radiology / Scans)
  * `ASSESSMENT` (Clinical Impression / Evaluation)
  * `DIAGNOSIS` (Formal Diagnosis)
  * `PLAN` (Therapeutic Plan)
  * `MEDICATIONS` (Prescription Details)
  * `DISPOSITION` (Discharge / Follow-up Arrangement)
* **`section_text`** *(string)*: Reference summary note written by a physician.
* **`dialogue`** *(string)*: Natural language doctor-patient conversational turn.

---

## 2. Clinical Category Mapping Framework

The application supports both **SOAP** (Subjective, Objective, Assessment, Plan) and **BIRP** (Behavior, Intervention, Response, Plan) formats through categorical mappings:

### 2.1 Canonical SOAP Mapping
```mermaid
flowchart LR
    subgraph RawHeaders[MTS Section Headers]
        CC["CC, GENHX, ROS, ALLERGY, FAM/SOCHX"]
        EXAM["EXAM, LABS, IMAGING"]
        ASSESS["ASSESSMENT, DIAGNOSIS"]
        PLAN["PLAN, MEDICATIONS, DISPOSITION, EDCOURSE"]
    end

    subgraph SOAPCategories[SOAP Framework]
        S["S - Subjective\n(Patient's narrative & symptoms)"]
        O["O - Objective\n(Vitals, labs, physical observations)"]
        A["A - Assessment\n(Clinical evaluation & diagnosis)"]
        P["P - Plan\n(Medications, actions, next steps)"]
    end

    CC --> S
    EXAM --> O
    ASSESS --> A
    PLAN --> P
```

---

## 3. Model Architectures & Artifacts

All models are serialized using `joblib` inside the `ml/models/` directory.

### 3.1 Model Architecture Matrix

| Model Asset Name | File Path | Base Architecture | Key Hyperparameters | Primary Purpose |
| :--- | :--- | :--- | :--- | :--- |
| **SOAP Random Forest** | `ml/models/soap_random_forest.joblib` | `TfidfVectorizer` + `RandomForestClassifier` | `n_estimators=200`, `max_features=8000`, `class_weight='balanced_subsample'` | Classifies dialogue sentences into SOAP note sections |
| **Healthcare Predictor** | `ml/models/healthcare_predictor.joblib` | `ColumnTransformer` + `RandomForestClassifier` | `n_estimators=100`, `max_depth=16`, `min_samples_split=10` | Predicts admission urgency (Emergency vs. Urgent vs. Elective) |
| **Clinical Soft-Voting Ensemble** | `ml/models/clinical_ensemble.joblib` | `VotingClassifier` (soft) | Logistic Regression (w=2) + Calibrated LinearSVC (w=2) + ComplementNB (w=1) | High-confidence multi-model consensus predictions |
| **Healthcare Knowledge Base** | `ml/models/healthcare_knowledge.json` | Statistical Frequency Graph | 55,500 patient distributions | Entity verification & condition-medication correlation |
| **Speech-to-Text Engine** | `faster-whisper` (`base` model) | CTranslate2 Transformer | Beam size: 5, language: `en-IN`/multilingual | Converts audio recordings to verbatim transcripts |

---

## 4. Model Training Instructions

All training scripts are executed using the project's virtual environment from the root directory `d:\react\Therapy_notes_summarizer`.

### Step 1: Activate Virtual Environment
```powershell
.\.venv\Scripts\activate
```

### Step 2: Train Healthcare Risk Classifier & Knowledge Base
Trains the random forest model on all 55,500 records in `data/healthcare_dataset.csv`.
```powershell
python ml/train_healthcare_model.py
```
* **Inputs:** `data/healthcare_dataset.csv`
* **Outputs:** 
  * `ml/models/healthcare_predictor.joblib`
  * `ml/models/healthcare_knowledge.json`

### Step 3: Train SOAP Note NLP Classifier
Trains the primary Random Forest classifier on combined MTS-Dialog and augmented French/Spanish back-translated datasets.
```powershell
python ml/train_random_forest.py
```
* **Inputs:** `data/MTS-Dialog-main/Main-Dataset/MTS-Dialog-TrainingSet.csv`, `data/MTS-Dialog-main/Augmented-Data/...`
* **Outputs:** `ml/models/soap_random_forest.joblib`

### Step 4: Run Full Model Benchmark & Ensemble Trainer
Evaluates Random Forest, LinearSVC, Logistic Regression, and Complement Naive Bayes against official MEDIQA test sets, and outputs the calibrated soft-voting ensemble.
```powershell
python ml/train_best_model.py
```
* **Outputs:** 
  * `ml/models/best_clinical_model.joblib`
  * `ml/models/clinical_ensemble.joblib`

---

## 5. End-to-End Runtime Inference Flow

```mermaid
sequenceDiagram
    autonumber
    actor Clinician as Therapist / User
    participant UI as React Frontend (Vite)
    participant API as FastAPI Backend (:8000)
    participant STT as Faster-Whisper
    participant NLP as SOAP Random Forest
    participant Risk as Healthcare Predictor (55k)
    participant DB as MongoDB Atlas

    Clinician->>UI: Upload Session Audio (MP3/WAV/M4A)
    UI->>API: POST /api/sessions/upload
    API->>STT: Transcribe Audio File
    STT-->>API: Verbatim Timestamps & Transcript
    API->>NLP: Segment Dialogue & Categorize (TF-IDF + RF)
    NLP-->>API: Section Mappings (Subjective, Objective, Assessment, Plan)
    API->>Risk: Extract Entities & Profile Risk Score
    Risk-->>API: Condition/Medication Matches & Urgency Class
    API->>DB: Store Session & Generated Notes
    DB-->>API: Confirmation (Document ID)
    API-->>UI: Return Structured Clinical Notes & Dashboard Updates
    UI-->>Clinician: Render Interactive SOAP Notes & Risk Metrics
```

---

## 6. Verification and Maintenance Checklist

1. **Model Files Verification:** Ensure all `.joblib` and `.json` files exist in `ml/models/` before starting the server.
2. **Environment Variables:**
   * `USE_LOCAL_ML=true` enables local scikit-learn models without external API tokens.
   * `PREFERRED_ML_MODEL=random_forest` selects the 200-tree single model (or `ensemble` for the 3-model voter).
   * `MONGODB_URI` points to your active MongoDB Atlas cluster.
3. **Database Health Check:** The system verifies connection state upon startup and falls back safely if cloud connectivity is interrupted.
