"""
Clinical Note Summarizer & SOAP/BIRP Classifier using Random Forest
Trained on MTS-Dialog Benchmark Dataset (ACL / NIH / EACL 2023)
"""

import os
import re
import joblib
import pandas as pd
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.ensemble import RandomForestClassifier
from sklearn.pipeline import Pipeline
from sklearn.metrics import classification_report, accuracy_score, confusion_matrix

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data", "MTS-Dialog-main", "Main-Dataset")
AUG_DATA_DIR = os.path.join(BASE_DIR, "data", "MTS-Dialog-main", "Augmented-Data")
MODELS_DIR = os.path.join(BASE_DIR, "ml", "models")
os.makedirs(MODELS_DIR, exist_ok=True)

# Define Canonical Mappings
SOAP_MAPPING = {
    # Subjective: Patient symptoms, complaints, background, social/family history
    "CC": "Subjective",
    "GENHX": "Subjective",
    "FAM/SOCHX": "Subjective",
    "ROS": "Subjective",
    "ALLERGY": "Subjective",
    "PASTMEDICALHX": "Subjective",
    "PASTSURGICAL": "Subjective",
    "GYNHX": "Subjective",
    "OTHER_HISTORY": "Subjective",
    # Objective: Physical exams, measurements, diagnostics, labs
    "EXAM": "Objective",
    "LABS": "Objective",
    "IMAGING": "Objective",
    # Assessment: Clinical impressions, diagnosis, evaluation
    "ASSESSMENT": "Assessment",
    "DIAGNOSIS": "Assessment",
    # Plan: Interventions, medications, prescriptions, follow-ups
    "PLAN": "Plan",
    "MEDICATIONS": "Plan",
    "DISPOSITION": "Plan",
    "EDCOURSE": "Plan",
    "PROCEDURES": "Plan",
    "IMMUNIZATIONS": "Plan"
}

BIRP_MAPPING = {
    "CC": "Behavior",
    "GENHX": "Behavior",
    "FAM/SOCHX": "Behavior",
    "ROS": "Behavior",
    "ASSESSMENT": "Intervention",
    "EXAM": "Intervention",
    "PROCEDURES": "Intervention",
    "EDCOURSE": "Intervention",
    "PASTMEDICALHX": "Response",
    "ALLERGY": "Response",
    "LABS": "Response",
    "IMAGING": "Response",
    "DIAGNOSIS": "Response",
    "PLAN": "Plan",
    "MEDICATIONS": "Plan",
    "DISPOSITION": "Plan",
    "IMMUNIZATIONS": "Plan",
    "GYNHX": "Response",
    "PASTSURGICAL": "Response",
    "OTHER_HISTORY": "Response"
}

def clean_text(text: str) -> str:
    if not isinstance(text, str):
        return ""
    # Normalize whitespace and strip
    text = re.sub(r'\s+', ' ', text)
    return text.strip()

def load_data():
    train_path = os.path.join(DATA_DIR, "MTS-Dialog-TrainingSet.csv")
    val_path = os.path.join(DATA_DIR, "MTS-Dialog-ValidationSet.csv")
    aug_path = os.path.join(AUG_DATA_DIR, "MTS-Dialog-Augmented-TrainingSet-3-FR-and-ES-3603-Pairs-final.csv")
    
    print(f"Loading training data from: {train_path}")
    train_df = pd.read_csv(train_path)
    
    # Load augmented data if available for even better statistical coverage
    if os.path.exists(aug_path):
        print(f"Loading augmented training data from: {aug_path}")
        aug_df = pd.read_csv(aug_path)
        combined_train = pd.concat([train_df, aug_df], ignore_index=True)
    else:
        combined_train = train_df
        
    print(f"Loading validation data from: {val_path}")
    val_df = pd.read_csv(val_path)
    
    # Clean section header names
    for df in [combined_train, val_df]:
        df['section_header'] = df['section_header'].astype(str).str.strip().str.upper()
        df['dialogue'] = df['dialogue'].apply(clean_text)
        df['section_text'] = df['section_text'].apply(clean_text)
        df['soap_category'] = df['section_header'].map(SOAP_MAPPING).fillna("Subjective")
        df['birp_category'] = df['section_header'].map(BIRP_MAPPING).fillna("Behavior")
    
    # Drop empty or invalid dialogues
    combined_train = combined_train[combined_train['dialogue'].str.len() > 10].drop_duplicates(subset=['dialogue', 'section_header'])
    val_df = val_df[val_df['dialogue'].str.len() > 10]
    
    print(f"Train samples: {len(combined_train)} | Validation samples: {len(val_df)}")
    return combined_train, val_df

def train_soap_random_forest(train_df, val_df):
    print("\n" + "="*50)
    print("TRAINING SOAP RANDOM FOREST CLASSIFIER")
    print("="*50)
    
    # Text input: dialogue conversation
    X_train = train_df['dialogue']
    y_train = train_df['soap_category']
    
    X_val = val_df['dialogue']
    y_val = val_df['soap_category']
    
    print("Training distribution:")
    print(y_train.value_counts())
    
    # Pipeline: TF-IDF vectorizer + Random Forest Classifier with balanced subsampling
    pipeline = Pipeline([
        ('tfidf', TfidfVectorizer(
            ngram_range=(1, 2),
            max_features=8000,
            sublinear_tf=True,
            stop_words='english',
            min_df=2
        )),
        ('rf', RandomForestClassifier(
            n_estimators=200,
            max_depth=None,
            min_samples_split=2,
            min_samples_leaf=1,
            class_weight='balanced_subsample',
            random_state=42,
            n_jobs=-1
        ))
    ])
    
    print("\nFitting Random Forest model...")
    pipeline.fit(X_train, y_train)
    
    # Evaluate
    y_pred = pipeline.predict(X_val)
    acc = accuracy_score(y_val, y_pred)
    
    print(f"\nSOAP Validation Accuracy: {acc * 100:.2f}%\n")
    print("Classification Report:")
    print(classification_report(y_val, y_pred, zero_division=0))
    
    # Save model
    save_path = os.path.join(MODELS_DIR, "soap_random_forest.joblib")
    joblib.dump(pipeline, save_path)
    print(f"Model saved to: {save_path}")
    return pipeline

def train_section_random_forest(train_df, val_df):
    print("\n" + "="*50)
    print("TRAINING DETAILED SECTION RANDOM FOREST CLASSIFIER")
    print("="*50)
    
    # Keep sections with sufficient representation (>= 15 samples)
    top_sections = train_df['section_header'].value_counts()[lambda x: x >= 15].index
    train_subset = train_df[train_df['section_header'].isin(top_sections)]
    val_subset = val_df[val_df['section_header'].isin(top_sections)]
    
    X_train = train_subset['dialogue']
    y_train = train_subset['section_header']
    
    X_val = val_subset['dialogue']
    y_val = val_subset['section_header']
    
    pipeline = Pipeline([
        ('tfidf', TfidfVectorizer(
            ngram_range=(1, 2),
            max_features=6000,
            sublinear_tf=True,
            stop_words='english'
        )),
        ('rf', RandomForestClassifier(
            n_estimators=150,
            max_depth=40,
            class_weight='balanced_subsample',
            random_state=42,
            n_jobs=-1
        ))
    ])
    
    print("\nFitting Section Classifier...")
    pipeline.fit(X_train, y_train)
    
    y_pred = pipeline.predict(X_val)
    acc = accuracy_score(y_val, y_pred)
    print(f"\nSection Validation Accuracy: {acc * 100:.2f}%\n")
    
    save_path = os.path.join(MODELS_DIR, "section_random_forest.joblib")
    joblib.dump(pipeline, save_path)
    print(f"Model saved to: {save_path}")
    return pipeline

if __name__ == "__main__":
    train_df, val_df = load_data()
    soap_model = train_soap_random_forest(train_df, val_df)
    section_model = train_section_random_forest(train_df, val_df)
    print("\nTraining completed successfully! Both Random Forest models are ready.")
