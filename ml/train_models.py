"""
Train the note-section classifiers that sort transcript sentences into
SOAP (Subjective / Objective / Assessment / Plan) and
BIRP (Behavior / Intervention / Response / Plan) sections.

    python ml/train_models.py              # train Random Forest AND linear model; Random Forest is live
    python ml/train_models.py --live best  # train both, keep whichever scores higher on validation
    python ml/train_models.py --model rf   # Random Forest only (becomes the live model)
    python ml/train_models.py --model sgd  # linear SGD model only (becomes the live model)
    python ml/train_models.py --with-t5    # also fine-tune the optional FLAN-T5 reply model (hours on CPU)

Two model types:
  rf   TF-IDF + Random Forest (300 trees, class-balanced). Robust, but larger on disk.
  sgd  TF-IDF word+char n-grams + logistic SGD. Small, and learns a single
       clinician correction instantly (partial_fit).
"""

import argparse
import copy
import json
import re
import sys
import time
import warnings
from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import SGDClassifier
from sklearn.metrics import (accuracy_score, classification_report, confusion_matrix, f1_score, log_loss,
                             precision_recall_fscore_support)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.utils.class_weight import compute_sample_weight

ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = ROOT / "data"
MODEL_DIR = ROOT / "ml" / "models"
FEEDBACK_DIR = DATA_DIR / "feedback"
HISTORY_FILE = MODEL_DIR / "training_history.json"
SEED = 42

SECTIONS = {
    "SOAP": ["Subjective", "Objective", "Assessment", "Plan"],
    "BIRP": ["Behavior", "Intervention", "Response", "Plan"],
}

# MTS-Dialog labels each dialogue with a clinical section header ("CC", "EXAM", ...).
# Every sentence in that dialogue inherits the header's SOAP / BIRP section.
_SOAP = {
    "Subjective": "cc genhx fam/sochx ros allergy pastmedicalhx pastsurgical gynhx other_history subjective s",
    "Objective": "exam labs imaging objective o",
    "Assessment": "assessment diagnosis assess a",
    "Plan": "plan medications disposition edcourse procedures immunizations p",
}
_BIRP = {
    "Behavior": "cc genhx fam/sochx ros behavior behaviour b",
    "Intervention": "assessment exam procedures edcourse intervention i",
    "Response": "pastmedicalhx allergy labs imaging diagnosis gynhx pastsurgical other_history response r",
    "Plan": "plan medications disposition immunizations p",
}
LABEL_MAPS = {
    scheme: {header: section for section, headers in table.items() for header in headers.split()}
    for scheme, table in (("SOAP", _SOAP), ("BIRP", _BIRP))
}

# Includes MTS-Dialog's "Guest_clinician:" / "Guest_family:" labels, which otherwise leak into the text.
SPEAKER = re.compile(r"(?:\b|(?<=_))(?:Guest_)?(?:Doctor|Patient|Clinician|Therapist|Client|Family)\s*:\s*",
                     re.IGNORECASE)


def find_file(pattern):
    return next((p for p in DATA_DIR.rglob(pattern) if p.is_file()), None)


def split_utterances(text):
    """Split a dialogue into speaker turns (or sentences when there are no speaker labels)."""
    if not isinstance(text, str):
        return []
    parts = SPEAKER.split(text) if SPEAKER.search(text) else re.split(r"(?<=[.!?])\s+", text)
    return [p for p in (re.sub(r"\s+", " ", p).strip() for p in parts) if len(p) >= 8]


def to_sentences(df, scheme):
    """Turn MTS-Dialog rows into (text, label) sentence pairs."""
    label_map = LABEL_MAPS[scheme]
    rows = [
        (sentence, label_map[header])
        for header, dialogue in zip(df["section_header"].astype(str).str.lower().str.strip(), df["dialogue"])
        if header in label_map
        for sentence in split_utterances(dialogue)
    ]
    return pd.DataFrame(rows, columns=["text", "label"]).drop_duplicates()


def load_feedback(scheme):
    """Corrections clinicians made through the real-time trainer (one JSON object per line)."""
    path = FEEDBACK_DIR / f"{scheme.lower()}_feedback.jsonl"
    if not path.exists():
        return pd.DataFrame(columns=["text", "label"])
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return pd.DataFrame(rows, columns=["text", "label"])


def prepare_data(scheme="SOAP"):
    """Return (train, validation, test_chat, test_sum) sentence tables for a scheme."""
    train_csv = find_file("*TrainingSet.csv")
    if train_csv is None:
        raise FileNotFoundError(f"MTS-Dialog training CSV not found under {DATA_DIR}")
    train = pd.concat([to_sentences(pd.read_csv(train_csv), scheme), load_feedback(scheme)], ignore_index=True)

    def official(pattern):
        path = find_file(pattern)
        return to_sentences(pd.read_csv(path), scheme) if path else None

    val = official("*ValidationSet.csv")
    if val is None:  # no official validation set: hold out 20% of training data instead
        train, val = train_test_split(train, test_size=0.2, random_state=SEED, stratify=train["label"])
    test_chat = official("*MEDIQA-Chat*.csv")
    test_sum = official("*MEDIQA-Sum*.csv")
    return train, val, test_chat if test_chat is not None else val, test_sum if test_sum is not None else val
# ----------------------------------------------------------------- model
MODEL_KINDS = {"rf": "Random Forest", "sgd": "Linear SGD (online learning)"}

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

def model_kind(model):
    return "rf" if isinstance(model[-1], RandomForestClassifier) else "sgd"

def fit_model(model, df, weights=None):
    """RF balances classes itself; SGD gets balanced sample weights."""
    if model_kind(model) == "rf":
        return model.fit(df["text"], df["label"], clf__sample_weight=weights)
    w = compute_sample_weight("balanced", df["label"]) * (1 if weights is None else weights)
    return model.fit(df["text"], df["label"], clf__sample_weight=w)

FILE_NAMES = {"rf": "random_forest", "sgd": "sgd"}
ACTIVE_FILE = MODEL_DIR / "active_models.json"   # which file the app uses per scheme

def model_path(scheme, kind):
    """e.g. ml/models/soap_random_forest.joblib or ml/models/birp_sgd.joblib"""
    return MODEL_DIR / f"{scheme.lower()}_{FILE_NAMES[kind]}.joblib"

def set_active(scheme, kind):
    """Point the app at this scheme's `kind` model file."""
    active = json.loads(ACTIVE_FILE.read_text(encoding="utf-8")) if ACTIVE_FILE.exists() else {}
    active[scheme.lower()] = model_path(scheme, kind).name
    tmp = ACTIVE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(active, indent=2), encoding="utf-8")
    tmp.replace(ACTIVE_FILE)

def save_model(model, path):
    """Write to a temp file first, then swap it in, so a crash never leaves a half-written model."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    joblib.dump(model, tmp, compress=3)
    tmp.replace(path)

def evaluate(model, df):
    predicted = model.predict(df["text"])
    return {
        "accuracy": round(accuracy_score(df["label"], predicted), 4),
        "balanced_f1": round(f1_score(df["label"], predicted, average="macro", zero_division=0), 4),
    }, predicted

def describe(f1):
    if f1 >= 0.7:
        return "reliable"
    if f1 >= 0.45:
        return "fair"
    return "weak - needs more labelled examples"

FULL = True          # set False by --quiet: only the summary lines are printed
RF_STAGES = (10, 25, 50, 100, 150, 200, 250, 300)
SGD_MAX_EPOCHS, SGD_PATIENCE, SGD_TOL = 60, 10, 1e-4

def detail(*args, **kwargs):
    """A training-sequence line: on screen unless --quiet, and always in training_log.txt."""
    if FULL:
        print(*args, **kwargs)
    elif isinstance(sys.stdout, Tee):
        print(*args, **kwargs, file=sys.stdout.file)

def step(n, total, title):
    detail(f"\n  [Step {n}/{total}] {title}")

def score_row(model, df):
    r, _ = evaluate(model, df)
    return r["accuracy"], r["balanced_f1"]

def train_sequence(kind, train, val):
    """Train one model while printing every stage: features, then trees (RF) or epochs (SGD)."""
    model = build_model(kind)
    features, clf = model[:-1], model[-1]

    t0 = time.perf_counter()
    X = features.fit_transform(train["text"])
    y = train["label"].to_numpy()
    X_val = features.transform(val["text"])
    vocab = (len(features[0].vocabulary_) if kind == "rf" else
             " + ".join(f"{len(v.vocabulary_):,} {n}" for n, v in features[0].transformer_list))
    detail(f"    Features: TF-IDF vocabulary {vocab if isinstance(vocab, str) else f'{vocab:,} word n-grams'}")
    detail(f"    Matrix: {X.shape[0]:,} sentences x {X.shape[1]:,} features, "
           f"{X.nnz / (X.shape[0] * X.shape[1]):.3%} non-zero, built in {time.perf_counter() - t0:.1f}s")

    def val_scores():
        p = clf.predict(X_val)
        return accuracy_score(val["label"], p), f1_score(val["label"], p, average="macro", zero_division=0)

    if kind == "rf":
        detail("    Growing the forest (each tree sees a bootstrap sample, classes balanced per sample):")
        detail(f"      {'trees':>5} | {'val accuracy':>12} | {'balanced F1':>11} | {'out-of-bag':>10} | time")
        clf.set_params(warm_start=True, oob_score=True)
        for n in RF_STAGES:
            t = time.perf_counter()
            clf.set_params(n_estimators=n)
            clf.fit(X, y)
            acc, f1 = val_scores()
            detail(f"      {n:>5} | {acc:>12.1%} | {f1:>11.3f} | {clf.oob_score_:>10.1%} | {time.perf_counter() - t:.1f}s")
        clf.set_params(warm_start=False)
    else:
        detail("    Learning epoch by epoch (one pass over all sentences each, balanced class weights).")
        detail(f"    Early stopping: keep the epoch with the best validation score, stop after {SGD_PATIENCE} without gain.")
        detail(f"      {'epoch':>5} | {'train loss':>10} | {'val accuracy':>12} | {'balanced F1':>11} | time")
        weights = compute_sample_weight("balanced", y)
        classes = np.array(sorted(set(y)))
        best_f1, best_epoch, best_state = -1.0, 0, None
        for epoch in range(1, SGD_MAX_EPOCHS + 1):
            t = time.perf_counter()
            clf.partial_fit(X, y, classes=classes, sample_weight=weights)
            loss = log_loss(y, clf.predict_proba(X), sample_weight=weights, labels=classes)
            acc, f1 = val_scores()
            mark = ""
            if f1 > best_f1 + SGD_TOL:
                best_f1, best_epoch, best_state = f1, epoch, copy.deepcopy(clf)
                mark = "  <- best so far"
            detail(f"      {epoch:>5} | {loss:>10.4f} | {acc:>12.1%} | {f1:>11.3f} | {time.perf_counter() - t:.2f}s{mark}")
            if epoch - best_epoch >= SGD_PATIENCE:
                break
        detail(f"      Keeping epoch {best_epoch} (balanced F1 {best_f1:.3f}).")
        model.steps[-1] = ("clf", best_state)
    return model

def explain_model(kind, model, val, labels):
    """Full report: per-class metrics, confusion matrix, what the model learned, sample predictions."""
    predicted = model.predict(val["text"])
    detail("    Classification report (validation):")
    for line in classification_report(val["label"], predicted, labels=labels, digits=3, zero_division=0).splitlines():
        if line.strip():
            detail("      " + line)

    detail("    Confusion matrix (rows = true section, columns = predicted):")
    cm = confusion_matrix(val["label"], predicted, labels=labels)
    detail("      " + " " * 14 + "".join(f"{lab[:10]:>12}" for lab in labels))
    for lab, row in zip(labels, cm):
        detail(f"      {lab:<14}" + "".join(f"{v:>12}" for v in row))

    clf, names = model[-1], model[:-1].get_feature_names_out()
    if kind == "rf":
        top = np.argsort(clf.feature_importances_)[::-1][:15]
        detail("    Most important words for the forest: " + ", ".join(names[i] for i in top))
    else:
        detail("    Words that most push a sentence into each section:")
        word_cols = np.array([n.startswith("words__") for n in names])
        for cls, coef in zip(clf.classes_, clf.coef_):
            coef = np.where(word_cols, coef, -np.inf)
            top = np.argsort(coef)[::-1][:8]
            detail(f"      {cls:<13} " + ", ".join(names[i].split("__", 1)[1] for i in top))

    detail("    Example predictions (validation sentences):")
    probs = model.predict_proba(val["text"])
    sample = val.reset_index(drop=True).groupby("label", group_keys=False).head(2)
    for i, row in sample.iterrows():
        guess = clf.classes_[probs[i].argmax()]
        verdict = "right" if guess == row["label"] else "WRONG"
        detail(f"      [{verdict:>5}] true {row['label']:<12} -> {guess:<12} {probs[i].max():.0%}  \"{row['text'][:70]}\"")

def train_scheme(scheme, kinds, live="rf"):
    print(f"\n{'=' * 70}\n{scheme} MODEL\n{'=' * 70}")
    total = 4 + 2 * len(kinds)
    step(1, total, "Loading data")
    train, val, test_chat, test_sum = prepare_data(scheme)
    for name, df in (("train", train), ("validation", val), ("test MEDIQA-Chat", test_chat), ("test MEDIQA-Sum", test_sum)):
        detail(f"    {name:<17} {len(df):>6,} sentences")
    feedback = len(load_feedback(scheme))
    detail(f"    clinician corrections included: {feedback}")

    step(2, total, "Section balance in the training data")
    counts = train["label"].value_counts()
    for label, n in counts.items():
        detail(f"    {label:<13} {n:>6,}  {n / len(train):6.1%}  " + "#" * max(1, round(40 * n / len(train))))
    print(f"Learning from {len(train):,} sentences: " + ", ".join(f"{k} {v:,}" for k, v in counts.items()))

    trained, n = {}, 3
    for kind in kinds:
        step(n, total, f"Training {MODEL_KINDS[kind]}")
        started = time.perf_counter()
        model = train_sequence(kind, train, val)
        seconds = time.perf_counter() - started
        results = {name: evaluate(model, df)[0] for name, df in
                   (("validation", val), ("test (MEDIQA-Chat)", test_chat), ("test (MEDIQA-Sum)", test_sum))}
        trained[kind] = (model, results)
        print(f"\n{MODEL_KINDS[kind]}, trained in {seconds:.1f}s. On sentences it has never seen:")
        for name, r in results.items():
            print(f"  {name:<20} {r['accuracy']:.0%} correct, balanced score {r['balanced_f1']:.2f}")
        step(n + 1, total, f"Inside the {MODEL_KINDS[kind]}")
        explain_model(kind, model, val, SECTIONS[scheme])
        n += 2

    step(n, total, "Choosing the live model")
    # The winner is chosen on validation only, so the test sets stay an honest check.
    best_score = max(trained, key=lambda k: trained[k][1]["validation"]["balanced_f1"])
    best = live if live in trained else best_score   # Random Forest is the live model by default
    model, results = trained[best]
    if len(trained) > 1:
        detail(f"    {'model':<30} {'val F1':>7} {'chat F1':>8} {'sum F1':>7}")
        for kind, (_, r) in trained.items():
            detail(f"    {MODEL_KINDS[kind]:<30} " + " ".join(f"{r[k]['balanced_f1']:>7.3f}" for k in r))
        why = ("it scores higher on the validation set" if best == best_score
               else f"it is the live model (--live {live}); {MODEL_KINDS[best_score]} scored higher balanced F1")
        print(f"\n-> Using the {MODEL_KINDS[best]}: {why}.")

    _, predicted = evaluate(model, val)
    labels = SECTIONS[scheme]
    _, _, per_f1, support = precision_recall_fscore_support(val["label"], predicted, labels=labels, zero_division=0)
    print("Per section (validation):")
    for label, f1, count in zip(labels, per_f1, support):
        print(f"  {label:<13} {f1:.2f}  {describe(f1)}  ({count} examples)")

    step(n + 1, total, "Saving")
    for kind, (m, _) in trained.items():
        path = model_path(scheme, kind)
        save_model(m, path)
        live = "  <- live" if kind == best else ""
        print(f"Saved {path.relative_to(ROOT)} ({path.stat().st_size / 1e6:.1f} MB){live}")
    set_active(scheme, best)
    return {"scheme": scheme, "model": best, "train_sentences": len(train),
            "results": {k: r for k, (_, r) in trained.items()}}

class Tee:
    """Print to the console and to ml/models/training_log.txt at the same time."""
    def __init__(self, path):
        self.file, self.console = open(path, "w", encoding="utf-8"), sys.stdout

    def write(self, text):
        self.console.write(text)
        self.file.write(text)

    def flush(self):
        self.console.flush()
        self.file.flush()


def record_history(entries):
    history = []
    if HISTORY_FILE.exists() and HISTORY_FILE.stat().st_size:
        history = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
    history.append({"trained_at": datetime.now().isoformat(timespec="seconds"), "models": entries})
    HISTORY_FILE.write_text(json.dumps(history[-50:], indent=2), encoding="utf-8")

def train_reply_model():
    """Fine-tune FLAN-T5 on patient -> clinician reply pairs. Not used by the app at runtime."""
    try:
        import accelerate  # noqa: F401  (required by Trainer)
        import torch
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer, Trainer, TrainingArguments
    except ImportError as e:
        print(f"\nSkipping FLAN-T5: {e.name} is not installed.")
        return

    print("\nFLAN-T5 reply model\n" + "-" * 40)
    pairs = []
    for dialogue in pd.read_csv(find_file("*TrainingSet.csv"))["dialogue"].dropna():
        turns = re.split(r"\b(Patient|Doctor|Clinician|Therapist)\s*:\s*", str(dialogue), flags=re.IGNORECASE)[1:]
        turns = [(who.lower(), text.strip()) for who, text in zip(turns[::2], turns[1::2])]
        pairs += [{"input": a, "target": b} for (wa, a), (wb, b) in zip(turns, turns[1:])
                  if wa == "patient" and wb != "patient" and len(a) >= 8 and len(b) >= 8]
    data = pd.DataFrame(pairs).drop_duplicates()
    print(f"Learning from {len(data):,} patient/clinician exchanges")

    base = "google/flan-t5-base"
    tokenizer = AutoTokenizer.from_pretrained(base)

    class Pairs(torch.utils.data.Dataset):
        def __init__(self, df):
            prompt = "Draft a safe, empathetic, professional clinician reply to: "
            self.x = tokenizer([prompt + t for t in df["input"]], max_length=256, truncation=True, padding="max_length")
            y = tokenizer(text_target=list(df["target"]), max_length=128, truncation=True, padding="max_length")
            self.y = [[t if t != tokenizer.pad_token_id else -100 for t in ids] for ids in y["input_ids"]]

        def __len__(self):
            return len(self.y)

        def __getitem__(self, i):
            return {"input_ids": torch.tensor(self.x["input_ids"][i]),
                    "attention_mask": torch.tensor(self.x["attention_mask"][i]),
                    "labels": torch.tensor(self.y[i])}

    train_df, val_df = train_test_split(data, test_size=0.2, random_state=SEED)
    out = MODEL_DIR / "flan_t5_response"
    gpu = torch.cuda.is_available()
    args = TrainingArguments(
        output_dir=str(out), num_train_epochs=3, per_device_train_batch_size=2, per_device_eval_batch_size=2,
        learning_rate=3e-5, weight_decay=0.01, logging_steps=20, eval_strategy="epoch",
        save_strategy="epoch", save_total_limit=1, report_to="none", fp16=gpu, use_cpu=not gpu,
    )
    trainer = Trainer(model=AutoModelForSeq2SeqLM.from_pretrained(base), args=args,
                      train_dataset=Pairs(train_df), eval_dataset=Pairs(val_df))
    trainer.train()
    trainer.save_model(str(out))
    tokenizer.save_pretrained(str(out))
    print(f"Saved {out.relative_to(ROOT)}")

def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", choices=["auto", "rf", "sgd"], default="auto",
                        help="auto = train both (default)")
    parser.add_argument("--live", choices=["rf", "sgd", "best"], default="rf",
                        help="which trained model the app uses (default rf; best = higher validation F1)")
    parser.add_argument("--with-t5", action="store_true", help="also fine-tune the optional FLAN-T5 reply model")
    parser.add_argument("--quiet", action="store_true", help="only print the summary, not every training step")
    args = parser.parse_args()

    global FULL
    FULL = not args.quiet
    warnings.filterwarnings("ignore", category=UserWarning)  # sklearn's warm_start/class_weight notices
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    sys.stdout = Tee(MODEL_DIR / "training_log.txt")
    kinds = ["rf", "sgd"] if args.model == "auto" else [args.model]
    print(f"Training note-section classifiers on MTS-Dialog  ({datetime.now():%Y-%m-%d %H:%M})")
    print(f"Full log: {(MODEL_DIR / 'training_log.txt').relative_to(ROOT)}")
    record_history([train_scheme("SOAP", kinds, args.live), train_scheme("BIRP", kinds, args.live)])
    if args.with_t5:
        train_reply_model()
    print("\nDone. The running backend picks up the new models automatically.")

if __name__ == "__main__":
    main()