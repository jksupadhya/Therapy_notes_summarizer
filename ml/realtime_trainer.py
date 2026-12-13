"""
Real-time learning for the SOAP section model.

Works with either live model type from ml/train_models.py:

* learn_one(text, label)   - a clinician correction, live immediately and saved so
                             full retraining keeps it.
                             SGD: nudged with partial_fit until it agrees (milliseconds).
                             Random Forest: refit on the dataset plus every saved
                             correction (a few seconds).
* stream_train_dataset()   - replays the dataset in mini-batches over a few epochs
                             on a *copy* of the model (SGD: partial_fit per batch;
                             Random Forest: grows new trees on the data streamed so far),
                             and only swaps the copy in if it scores at least as well.

    python ml/realtime_trainer.py --status
    python ml/realtime_trainer.py --feedback "Start sertraline 50 mg daily" Plan
    python ml/realtime_trainer.py --stream --epochs 3
"""

import argparse
import copy
import json
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.metrics import accuracy_score, f1_score
from sklearn.pipeline import Pipeline

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ml.inference import SECTIONS, get_summarizer  # noqa: E402
from ml.train_models import (  # noqa: E402
    FEEDBACK_DIR, MODEL_KINDS, build_model, fit_model, model_kind, model_path, prepare_data, save_model, set_active,
)

CANONICAL_CLASSES = SECTIONS["soap"]
ANCHORS_PER_CLASS = 8      # a few known examples per section keep one correction from skewing everything
CORRECTION_WEIGHT = 5.0
MAX_PASSES = 20


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class RealtimeRandomForestTrainer:  # name kept so existing API imports keep working
    _instance: Optional["RealtimeRandomForestTrainer"] = None
    _instance_lock = threading.Lock()

    @classmethod
    def get_instance(cls) -> "RealtimeRandomForestTrainer":
        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    def __init__(self):
        self.summarizer = get_summarizer()
        self.train_df, self.val_df, _, _ = prepare_data("SOAP")
        self.train_df = self.train_df.reset_index(drop=True)
        counts = self.train_df["label"].value_counts()
        self.class_weight = {c: len(self.train_df) / (len(counts) * n) for c, n in counts.items()}

        if not self.summarizer.is_ready():  # first run: build a model from the dataset
            self._publish(fit_model(build_model("rf"), self.train_df))

        anchors = self.train_df.sample(frac=1.0, random_state=0).groupby("label").head(ANCHORS_PER_CLASS)
        self.anchor_texts: List[str] = anchors["text"].tolist()
        self.anchor_labels: List[str] = anchors["label"].tolist()

        self._stop = threading.Event()
        self.is_streaming = False
        self.current_epoch = self.total_epochs = 0
        self.batches_processed = self.total_batches = 0
        self.samples_processed = 0
        self.updates_applied = 0
        self.stream_kind: Optional[str] = None
        self.stream_trees = 0
        self.epoch_history: List[Dict[str, Any]] = []
        self.recent_events: List[Dict[str, Any]] = []
        self.last_updated = _now()
        self.current_accuracy, self.current_f1 = self._score(self.model)

    # ------------------------------------------------------------- helpers

    @property
    def model(self):
        return self.summarizer.models["soap"]

    def _weights(self, labels) -> np.ndarray:
        return np.array([self.class_weight.get(label, 1.0) for label in labels])

    def _score(self, model):
        predicted = model.predict(self.val_df["text"])
        return (float(accuracy_score(self.val_df["label"], predicted)),
                float(f1_score(self.val_df["label"], predicted, average="macro", zero_division=0)))

    def _publish(self, model) -> None:
        """Make a model live for inference and save it (soap_random_forest / soap_sgd) in the background."""
        with self.summarizer.lock:
            self.summarizer.models["soap"] = model
            snapshot = copy.deepcopy(model)
        kind = model_kind(model)
        path = model_path("SOAP", kind)

        def write():
            save_model(snapshot, path)
            with self.summarizer.lock:  # we already hold this model; don't make inference reload it
                set_active("SOAP", kind)
                self.summarizer._mtimes["soap"] = (path.name, path.stat().st_mtime)

        threading.Thread(target=write, daemon=True).start()

    def _event(self, **event) -> Dict[str, Any]:
        self.last_updated = event["timestamp"] = _now()
        self.recent_events = (self.recent_events + [event])[-50:]
        return event

    # ------------------------------------------------------------- public API

    def get_status(self) -> Dict[str, Any]:
        clf = self.model[-1]
        return {
            "status": "streaming" if self.is_streaming else "idle",
            "is_streaming": self.is_streaming,
            "model": MODEL_KINDS[model_kind(self.model)],
            "total_trees": len(getattr(clf, "estimators_", [])),
            "streaming_model": MODEL_KINDS.get(self.stream_kind),
            "streaming_trees": self.stream_trees,
            "epoch_history": self.epoch_history,
            "current_epoch": self.current_epoch,
            "total_epochs": self.total_epochs,
            "batches_processed": self.batches_processed,
            "total_batches": self.total_batches,
            "samples_processed": self.samples_processed,
            "updates_applied": self.updates_applied,
            "current_accuracy": round(self.current_accuracy * 100, 2),
            "balanced_f1": round(self.current_f1, 4),
            "classes": CANONICAL_CLASSES,
            "recent_events": self.recent_events[-15:],
            "last_updated": self.last_updated,
        }

    def learn_one(self, text: str, label: str, **_ignored) -> Dict[str, Any]:
        label = label.strip().capitalize()
        if label not in CANONICAL_CLASSES:
            raise ValueError(f"Label '{label}' is invalid. Must be one of {CANONICAL_CLASSES}")
        start = time.perf_counter()
        correction = pd.DataFrame([{"text": text, "label": label}])
        self.train_df = pd.concat([self.train_df, correction], ignore_index=True)

        with self.summarizer.lock:
            model = self.model
            before = str(model.predict([text])[0])
            if model_kind(model) == "sgd":
                X = model[:-1].transform([text] + self.anchor_texts)
                y = np.array([label] + self.anchor_labels)
                w = np.array([CORRECTION_WEIGHT] + [1.0] * len(self.anchor_texts))
                passes = 0
                while passes < MAX_PASSES and model[-1].predict(X[:1])[0] != label:
                    model[-1].partial_fit(X, y, sample_weight=w)
                    passes += 1
            else:  # a forest can't be nudged: refit it with the correction weighted up
                weights = np.ones(len(self.train_df))
                weights[self.train_df["text"].eq(text).to_numpy()] = CORRECTION_WEIGHT
                model = fit_model(clone(model), self.train_df, weights)
                passes = 1
            after = str(model.predict([text])[0])

        self._publish(model)
        FEEDBACK_DIR.mkdir(parents=True, exist_ok=True)
        with open(FEEDBACK_DIR / "soap_feedback.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"text": text, "label": label, "at": _now()}) + "\n")

        self.samples_processed += 1
        self.updates_applied += passes
        return self._event(
            type="feedback_learned", label=label, previous_prediction=before, new_prediction=after,
            learned=after == label, passes=passes,
            text_snippet=text[:80] + ("..." if len(text) > 80 else ""),
            latency_ms=round((time.perf_counter() - start) * 1000, 1),
        )

    def _candidate(self, kind: str):
        """A model of `kind` to stream into: features ready, classifier empty."""
        with self.summarizer.lock:
            live = copy.deepcopy(self.model)
        if model_kind(live) == kind:
            features = live[:-1]
        else:  # different type than the live model: learn its vocabulary first (about a second)
            features = build_model(kind)[:-1].fit(self.train_df["text"])
        clf = clone(build_model(kind)[-1])
        if kind == "rf":
            clf.set_params(warm_start=True, n_estimators=0)
        return features, clf

    def stream_train_dataset(self, epochs: int = 3, batch_size: int = 256, max_batches: Optional[int] = None,
                             delay_seconds: float = 0.0, verbose: bool = True, model: str = "rf",
                             trees: int = 300, make_live: bool = False, **_ignored) -> None:
        """Stream the dataset batch by batch for `epochs` passes.

        Random Forest: every batch grows a few new trees on all data streamed so far,
        so the forest reaches about `trees` trees by the last batch.
        SGD: every batch is one partial_fit step.
        The result goes live if it scores at least as well as the current model (or if make_live).
        """
        kind = "rf" if model == "rf" else "sgd"
        self.is_streaming, self.stream_kind = True, kind
        self._stop.clear()
        self.epoch_history = []
        try:
            features, clf = self._candidate(kind)
            X_all = features.transform(self.train_df["text"])     # vectorise once, slice per batch
            y_all = self.train_df["label"].to_numpy()
            anchor_idx = self.train_df.index.get_indexer(
                self.train_df.sample(frac=1.0, random_state=0).groupby("label").head(ANCHORS_PER_CLASS).index)
            per_epoch = -(-len(y_all) // batch_size)
            if max_batches:
                per_epoch = min(per_epoch, max_batches)
            trees_per_batch = max(1, -(-trees // (epochs * per_epoch)))
            self.total_epochs, self.total_batches = epochs, per_epoch
            if verbose:
                what = f"Random Forest (+{trees_per_batch} trees per batch)" if kind == "rf" else "Linear SGD"
                print(f"Streaming {what}: {epochs} epochs x {per_epoch} batches of {batch_size} sentences")
                print(f"Current live model: {MODEL_KINDS[model_kind(self.model)]}, "
                      f"{self.current_accuracy:.0%} correct, balanced score {self.current_f1:.3f}\n")

            for epoch in range(1, epochs + 1):
                if self._stop.is_set():
                    break
                self.current_epoch, started = epoch, time.perf_counter()
                order = np.random.default_rng(epoch).permutation(len(y_all))[:per_epoch * batch_size]
                for b in range(per_epoch):
                    if self._stop.is_set():
                        break
                    t0 = time.perf_counter()
                    if kind == "rf":  # new trees see everything streamed so far this epoch, plus anchors
                        idx = np.concatenate([order[:(b + 1) * batch_size], anchor_idx])
                        clf.n_estimators += trees_per_batch
                        clf.fit(X_all[idx], y_all[idx])
                    else:
                        idx = order[b * batch_size:(b + 1) * batch_size]
                        clf.partial_fit(X_all[idx], y_all[idx], classes=CANONICAL_CLASSES,
                                        sample_weight=self._weights(y_all[idx]))
                    self.batches_processed = b + 1
                    self.samples_processed += min(batch_size, len(order) - b * batch_size)
                    self.stream_trees = len(getattr(clf, "estimators_", []))
                    if verbose:
                        self._progress(epoch, epochs, b + 1, per_epoch, self.samples_processed,
                                       self.stream_trees if kind == "rf" else None, (time.perf_counter() - t0) * 1000)
                    if delay_seconds > 0:
                        time.sleep(delay_seconds)

                accuracy, f1 = self._score(Pipeline([("features", features), ("clf", clf)]))
                record = dict(epoch=epoch, total_epochs=epochs, live_accuracy=round(accuracy * 100, 2),
                              balanced_f1=round(f1, 4), total_trees=self.stream_trees,
                              duration_sec=round(time.perf_counter() - started, 2))
                self.epoch_history.append(record)
                self._event(type="epoch_completed", **record)
                if verbose:
                    trees_note = f", {self.stream_trees} trees" if kind == "rf" else ""
                    print(f"\rEpoch {epoch}/{epochs} done in {record['duration_sec']}s: "
                          f"{accuracy:.0%} correct, balanced score {f1:.3f}{trees_note}".ljust(100))

            candidate = Pipeline([("features", features), ("clf", clf)])
            accuracy, f1 = self._score(candidate)
            keep = make_live or f1 >= self.current_f1 - 0.005
            if keep:
                self._publish(candidate)
                self.current_accuracy, self.current_f1 = accuracy, f1
                message = f"The streamed {MODEL_KINDS[kind]} is now live (balanced score {f1:.3f})."
            else:
                message = (f"Kept the current model: the streamed {MODEL_KINDS[kind]} scored {f1:.3f}, "
                           f"the live one {self.current_f1:.3f}. Use --make-live to switch anyway.")
            self._event(type="stream_completed", kept_new_model=keep, message=message)
            if verbose:
                print("\n" + message)
        finally:
            self.is_streaming = False

    @staticmethod
    def _progress(epoch, epochs, batch, batches, sentences, trees, ms):
        """One live progress line per batch (redrawn in place on a terminal)."""
        filled = round(20 * batch / batches)
        line = (f"Epoch {epoch}/{epochs} [{'#' * filled}{'-' * (20 - filled)}] {batch / batches:4.0%} "
                f"| batch {batch:>3}/{batches} | {sentences:>6,} sentences"
                + (f" | {trees:>3} trees" if trees is not None else "") + f" | {ms:5.0f} ms/batch")
        if sys.stdout.isatty():
            print("\r" + line, end="", flush=True)
        elif batch == batches or batch % max(1, batches // 4) == 0:  # logs/pipes: a few lines per epoch
            print(line, flush=True)

    def stop_streaming(self) -> None:
        self._stop.set()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--status", action="store_true", help="show the current model's status")
    parser.add_argument("--feedback", nargs=2, metavar=("TEXT", "LABEL"), help="teach one correction")
    parser.add_argument("--stream", action="store_true", help="replay the dataset in mini-batches (default)")
    parser.add_argument("--model", choices=["rf", "sgd"], default="rf", help="model to stream-train (default rf)")
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--batch-size", type=int, default=256)
    parser.add_argument("--batches", type=int, default=None, help="limit batches per epoch (default: whole dataset)")
    parser.add_argument("--trees", type=int, default=300, help="Random Forest size after the last batch")
    parser.add_argument("--delay", type=float, default=0.0, help="pause between batches, seconds")
    parser.add_argument("--make-live", action="store_true", help="use the streamed model even if it scores lower")
    args = parser.parse_args()

    trainer = RealtimeRandomForestTrainer.get_instance()
    if args.status:
        s = trainer.get_status()
        print(f"Model: {s['model']}\nValidation: {s['current_accuracy']}% correct, balanced score {s['balanced_f1']}")
    elif args.feedback:
        ev = trainer.learn_one(*args.feedback)
        verdict = "learned" if ev["learned"] else "could not fully learn"
        print(f"{verdict}: was '{ev['previous_prediction']}', now '{ev['new_prediction']}' "
              f"({ev['passes']} passes, {ev['latency_ms']} ms)")
    else:
        trainer.stream_train_dataset(args.epochs, args.batch_size, args.batches, args.delay, model=args.model,
                                     trees=args.trees, make_live=args.make_live)
    time.sleep(1)  # let the background save finish
