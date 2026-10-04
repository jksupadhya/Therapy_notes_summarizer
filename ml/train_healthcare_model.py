"""
Healthcare Dataset ML Trainer & Knowledge Base Builder
Trained on 55,500 patient records from data/healthcare_dataset.csv
Powers Clinical Risk Profiling, Medical Entity Extraction, and Treatment Verification.
"""

import os
import json
import joblib
import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.metrics import classification_report, accuracy_score

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_PATH = os.path.join(BASE_DIR, "data", "healthcare_dataset.csv")
MODELS_DIR = os.path.join(BASE_DIR, "ml", "models")
os.makedirs(MODELS_DIR, exist_ok=True)

def train_healthcare_model():
    print("=" * 65)
    print(" TRAINING HEALTHCARE MODEL ON 55,500 PATIENT RECORDS")
    print("=" * 65)

    if not os.path.exists(DATA_PATH):
        raise FileNotFoundError(f"Healthcare dataset not found at: {DATA_PATH}")

    df = pd.read_csv(DATA_PATH)
    print(f"Loaded dataset: {df.shape[0]} rows, {df.shape[1]} columns")

    # 1. Feature Engineering
    # Calculate Length of Stay (in days)
    df['Date of Admission'] = pd.to_datetime(df['Date of Admission'], errors='coerce')
    df['Discharge Date'] = pd.to_datetime(df['Discharge Date'], errors='coerce')
    df['Length_of_Stay'] = (df['Discharge Date'] - df['Date of Admission']).dt.days.fillna(0).clip(lower=0)

    # Clean text columns
    for col in ['Medical Condition', 'Medication', 'Admission Type', 'Test Results', 'Gender', 'Blood Type']:
        df[col] = df[col].astype(str).str.strip()

    # 2. Extract Comprehensive Clinical Knowledge Base
    kb = {
        "dataset_summary": {
            "total_records": len(df),
            "medical_conditions": sorted(df['Medical Condition'].unique().tolist()),
            "medications": sorted(df['Medication'].unique().tolist()),
            "admission_types": sorted(df['Admission Type'].unique().tolist()),
            "test_results": sorted(df['Test Results'].unique().tolist()),
            "blood_types": sorted(df['Blood Type'].unique().tolist()),
            "average_age": float(df['Age'].mean()),
            "average_billing": float(df['Billing Amount'].mean()),
            "average_stay_days": float(df['Length_of_Stay'].mean())
        },
        "condition_medication_map": {},
        "condition_admission_map": {},
        "condition_test_map": {}
    }

    # Populate statistical linkages
    for cond in kb["dataset_summary"]["medical_conditions"]:
        cond_df = df[df['Medical Condition'] == cond]
        kb["condition_medication_map"][cond] = cond_df['Medication'].value_counts().to_dict()
        kb["condition_admission_map"][cond] = cond_df['Admission Type'].value_counts().to_dict()
        kb["condition_test_map"][cond] = cond_df['Test Results'].value_counts().to_dict()

    kb_path = os.path.join(MODELS_DIR, "healthcare_knowledge.json")
    with open(kb_path, "w", encoding="utf-8") as f:
        json.dump(kb, f, indent=2)
    print(f"[SUCCESS] Clinical Knowledge Base saved to: {kb_path}")

    # 3. Train Clinical Risk & Severity Classifier (Predicting Admission Urgency / Risk)
    print("\n[Training] Clinical Risk & Urgency Model (Admission Type: Emergency / Urgent / Elective)...")
    
    features = ['Age', 'Gender', 'Medical Condition', 'Medication', 'Test Results', 'Length_of_Stay', 'Billing Amount']
    X = df[features]
    y = df['Admission Type']

    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.15, random_state=42, stratify=y)

    cat_cols = ['Gender', 'Medical Condition', 'Medication', 'Test Results']
    num_cols = ['Age', 'Length_of_Stay', 'Billing Amount']

    preprocessor = ColumnTransformer(
        transformers=[
            ('cat', OneHotEncoder(handle_unknown='ignore', sparse_output=False), cat_cols),
            ('num', StandardScaler(), num_cols)
        ]
    )

    risk_pipeline = Pipeline([
        ('preprocessor', preprocessor),
        ('classifier', RandomForestClassifier(
            n_estimators=100,
            max_depth=16,
            min_samples_split=10,
            random_state=42,
            n_jobs=-1
        ))
    ])

    risk_pipeline.fit(X_train, y_train)
    test_acc = accuracy_score(y_test, risk_pipeline.predict(X_test))
    print(f"Risk Classifier Test Accuracy: {test_acc*100:.2f}%")

    model_path = os.path.join(MODELS_DIR, "healthcare_predictor.joblib")
    joblib.dump({
        "pipeline": risk_pipeline,
        "features": features,
        "knowledge_base": kb
    }, model_path)
    print(f"[SUCCESS] Healthcare Predictor saved to: {model_path}")

    print("=" * 65)
    print(" HEALTHCARE DATASET TRAINING COMPLETED")
    print("=" * 65)

if __name__ == "__main__":
    train_healthcare_model()
