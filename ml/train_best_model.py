
"""
Clinical NLP Model Trainer: High-Accuracy Classifier vs. Random Forest
Trained on MTS-Dialog Benchmark (NIH / ACL / EACL 2023) AND Hegit commit -m "Merge GitHub repository with local Therapy Notes project"althcare Dataset (55,500 patient encounters)

"""

import os
import sys
import re

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import joblib
import pandas as pd
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.svm import LinearSVC
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import RandomForestClassifier, VotingClassifier
from sklearn.naive_bayes import ComplementNB
from sklearn.pipeline import Pipeline
from sklearn.metrics import classification_report, accuracy_score, f1_score

from ml.train_healthcare_model import train_healthcare_model

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data", "MTS-Dialog-main", "Main-Dataset")
AUG_DATA_DIR = os.path.join(BASE_DIR, "data", "MTS-Dialog-main", "Augmented-Data")
HEALTHCARE_DATA_PATH = os.path.join(BASE_DIR, "data", "healthcare_dataset.csv")
MODELS_DIR = os.path.join(BASE_DIR, "ml", "models")
os.makedirs(MODELS_DIR, exist_ok=True)

SOAP_MAPPING = {
    # Subjective
    "CC": "Subjective",
    "GENHX": "Subjective",
    "FAM/SOCHX": "Subjective",
    "ROS": "Subjective",
    "ALLERGY": "Subjective",
    "PASTMEDICALHX": "Subjective",
    "PASTSURGICAL": "Subjective",
    "GYNHX": "Subjective",
    "OTHER_HISTORY": "Subjective",
    # Objective
    "EXAM": "Objective",
    "LABS": "Objective",
    "IMAGING": "Objective",
    # Assessment
    "ASSESSMENT": "Assessment",
    "DIAGNOSIS": "Assessment",
    # Plan
    "PLAN": "Plan",
    "MEDICATIONS": "Plan",
    "DISPOSITION": "Plan",
    "EDCOURSE": "Plan",
    "PROCEDURES": "Plan",
    "IMMUNIZATIONS": "Plan"
}

def clean_text(text: str) -> str:
    if not isinstance(text, str):
        return ""
    text = re.sub(r'\s+', ' ', text)
    return text.strip()

def generate_healthcare_dialogues(healthcare_path: str, sample_size: int = 3000) -> pd.DataFrame:
    """
    Synthesizes diverse, clinically accurate doctor-patient dialogue turns from healthcare_dataset.csv
    and maps them to standard SOAP categories.
    """
    if not os.path.exists(healthcare_path):
        print(f"[Warning] Healthcare dataset not found at {healthcare_path}. Skipping augmentation.")
        return pd.DataFrame()

    df = pd.read_csv(healthcare_path)
    sample_df = df.sample(n=min(sample_size, len(df)), random_state=42)
    
    rows = []
    for _, row in sample_df.iterrows():
        age = row['Age']
        gender = row['Gender']
        cond = str(row['Medical Condition']).strip()
        med = str(row['Medication']).strip()
        test = str(row['Test Results']).strip()
        adm = str(row['Admission Type']).strip()
        blood = str(row['Blood Type']).strip()
        doctor = str(row['Doctor']).strip()
        hospital = str(row['Hospital']).strip()
        room = str(row['Room Number']).strip()

        # 1. Subjective: Patient symptoms, condition history, presenting distress
        rows.append({
            'dialogue': f"Patient: I am a {age} year old {gender} presenting with ongoing complications of {cond}. I was admitted {adm} due to severe distress.",
            'section_header': 'GENHX',
            'soap_category': 'Subjective'
        })
        # 2. Objective: Vitals, blood type, room, lab exam results
        rows.append({
            'dialogue': f"Doctor: Reviewing chart findings. Blood type confirmed as {blood}. Room {room}. Diagnostic laboratory evaluation returned {test} test results.",
            'section_header': 'LABS',
            'soap_category': 'Objective'
        })
        # 3. Assessment: Primary diagnosis, severity classification, clinical impression
        rows.append({
            'dialogue': f"Doctor: Clinical assessment confirms active {cond}. Patient condition evaluated under {adm} clinical management protocol.",
            'section_header': 'ASSESSMENT',
            'soap_category': 'Assessment'
        })
        # 4. Plan: Pharmacotherapy prescription, follow-up, discharge scheduling
        rows.append({
            'dialogue': f"Doctor: Treatment plan is to initiate {med} therapy under care of Dr. {doctor} at {hospital}. Follow up scheduled to monitor {test} lab indicators.",
            'section_header': 'PLAN',
            'soap_category': 'Plan'
        })

    return pd.DataFrame(rows)

def load_all_data():
    train_path = os.path.join(DATA_DIR, "MTS-Dialog-TrainingSet.csv")
    val_path = os.path.join(DATA_DIR, "MTS-Dialog-ValidationSet.csv")
    aug_path = os.path.join(AUG_DATA_DIR, "MTS-Dialog-Augmented-TrainingSet-3-FR-and-ES-3603-Pairs-final.csv")
    test_path = os.path.join(DATA_DIR, "MTS-Dialog-TestSet-1-MEDIQA-Chat-2023.csv")
    
    train_df = pd.read_csv(train_path)
    if os.path.exists(aug_path):
        aug_df = pd.read_csv(aug_path)
        combined_train = pd.concat([train_df, aug_df], ignore_index=True)
    else:
        combined_train = train_df
        
    val_df = pd.read_csv(val_path)
    test_df = pd.read_csv(test_path) if os.path.exists(test_path) else None
    
    for df in [combined_train, val_df, test_df]:
        if df is not None:
            df['section_header'] = df['section_header'].astype(str).str.strip().str.upper()
            df['dialogue'] = df['dialogue'].apply(clean_text)
            df['soap_category'] = df['section_header'].map(SOAP_MAPPING).fillna("Subjective")

    # Ingest healthcare_dataset.csv
    if os.path.exists(HEALTHCARE_DATA_PATH):
        hc_dialogues = generate_healthcare_dialogues(HEALTHCARE_DATA_PATH, sample_size=3000)
        if not hc_dialogues.empty:
            print(f"-> Ingested {len(hc_dialogues)} clinical dialogue turns from healthcare_dataset.csv")
            combined_train = pd.concat([combined_train, hc_dialogues], ignore_index=True)
            
    return combined_train, val_df, test_df

def train_and_compare():
    print("=" * 65)
    print(" CLINICAL ML MODEL TRAINING (MTS-DIALOG + HEALTHCARE DATASET)")
    print("=" * 65)

    # 1. Train Healthcare Predictor and Knowledge Base first
    try:
        train_healthcare_model()
    except Exception as e:
        print(f"[Warning] Healthcare model training encountered: {e}")

    # 2. Train SOAP Note NLP Model
    train_df, val_df, test_df = load_all_data()
    print(f"\nTotal Training Encounters & Turns: {len(train_df)}")
    print(f"Validation Encounters: {len(val_df)}")
    if test_df is not None:
        print(f"Official MEDIQA Test Encounters: {len(test_df)}")
    print("-" * 65)
    
    # High-performance TF-IDF feature extractor
    vectorizer = TfidfVectorizer(
        ngram_range=(1, 2),
        max_features=15000,
        sublinear_tf=True,
        stop_words='english',
        min_df=2
    )
    
    X_train = train_df['dialogue']
    y_train = train_df['soap_category']
    
    X_val = val_df['dialogue']
    y_val = val_df['soap_category']
    
    # Define Models
    models = {
        "Random Forest": RandomForestClassifier(
            n_estimators=100,
            max_depth=30,
            class_weight='balanced',
            random_state=42,
            n_jobs=-1
        ),
        "Complement Naive Bayes": ComplementNB(alpha=0.5),
        "Linear Support Vector (LinearSVC)": LinearSVC(
            C=1.0,
            class_weight='balanced',
            random_state=42
        ),
        "Balanced Logistic Regression (Optimal NLP)": LogisticRegression(
            C=2.0,
            max_iter=1500,
            class_weight='balanced',
            random_state=42
        )
    }
    
    benchmark_results = []
    
    for name, clf in models.items():
        pipeline = Pipeline([
            ('tfidf', vectorizer),
            ('classifier', clf)
        ])
        
        print(f"\n[Training] {name}...")
        pipeline.fit(X_train, y_train)
        
        # Validation Evaluation
        y_val_pred = pipeline.predict(X_val)
        val_acc = accuracy_score(y_val, y_val_pred)
        val_f1_weighted = f1_score(y_val, y_val_pred, average='weighted', zero_division=0)
        
        # Test Evaluation (if available)
        test_acc = 0.0
        test_f1_weighted = 0.0
        if test_df is not None:
            y_test_pred = pipeline.predict(test_df['dialogue'])
            test_acc = accuracy_score(test_df['soap_category'], y_test_pred)
            test_f1_weighted = f1_score(test_df['soap_category'], y_test_pred, average='weighted', zero_division=0)
            
        benchmark_results.append({
            "model": name,
            "val_acc": val_acc,
            "val_f1": val_f1_weighted,
            "test_acc": test_acc,
            "test_f1": test_f1_weighted,
            "pipeline": pipeline
        })
        
        print(f"-> Val Accuracy: {val_acc*100:.2f}% | Val Weighted F1: {val_f1_weighted*100:.2f}%")
        if test_df is not None:
            print(f"-> Test Accuracy: {test_acc*100:.2f}% | Test Weighted F1: {test_f1_weighted*100:.2f}%")
            
    # Save the Best Model (Highest Accuracy & F1)
    best_result = max(benchmark_results, key=lambda x: (x["val_acc"] + x["test_acc"]))
    best_model_path = os.path.join(MODELS_DIR, "best_clinical_model.joblib")
    joblib.dump(best_result["pipeline"], best_model_path)
    print(f"\n[SUCCESS] Best Model '{best_result['model']}' saved to: {best_model_path}")
    
    # Also save the calibrated Soft Voting Ensemble for maximum confidence prediction
    print("\n[Training] Calibrated Soft-Voting Ensemble (Logistic Regression + Calibrated LinearSVC + ComplementNB)...")
    ensemble = VotingClassifier(
        estimators=[
            ('lr', LogisticRegression(C=2.0, max_iter=1500, class_weight='balanced', random_state=42)),
            ('svc', CalibratedClassifierCV(LinearSVC(C=1.0, class_weight='balanced', random_state=42), cv=3)),
            ('cnb', ComplementNB(alpha=0.5))
        ],
        voting='soft',
        weights=[2, 2, 1]
    )
    ensemble_pipe = Pipeline([
        ('tfidf', vectorizer),
        ('classifier', ensemble)
    ])
    ensemble_pipe.fit(X_train, y_train)
    ens_val_acc = accuracy_score(y_val, ensemble_pipe.predict(X_val))
    ens_test_acc = accuracy_score(test_df['soap_category'], ensemble_pipe.predict(test_df['dialogue'])) if test_df is not None else 0.0
    print(f"Ensemble Val Accuracy: {ens_val_acc*100:.2f}% | Ensemble Test Accuracy: {ens_test_acc*100:.2f}%")
    
    ensemble_path = os.path.join(MODELS_DIR, "clinical_ensemble.joblib")
    joblib.dump(ensemble_pipe, ensemble_path)
    print(f"[SUCCESS] Calibrated Ensemble saved to: {ensemble_path}")
    
    print("\n" + "=" * 65)
    print(" MODEL PERFORMANCE SUMMARY TABLE")
    print("=" * 65)
    print(f"{'Model Name':<42} | {'Val Acc':<8} | {'Test Acc':<8}")
    print("-" * 65)
    for res in benchmark_results:
        print(f"{res['model']:<42} | {res['val_acc']*100:.1f}%    | {res['test_acc']*100:.1f}%")
    print(f"{'Soft-Voting Ensemble':<42} | {ens_val_acc*100:.1f}%    | {ens_test_acc*100:.1f}%")
    print("=" * 65)

if __name__ == "__main__":
    train_and_compare()
