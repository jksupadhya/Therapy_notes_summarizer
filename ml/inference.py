"""
Offline SOAP / BIRP note builder.

Each transcript sentence is classified by the trained section models
(see ml/train_models.py), nudged by a few clinical rules (vitals belong in
Objective, prescriptions in Plan, ...), and the strongest sentences per
section become the note. No cloud services are needed.

Use `get_summarizer()` - it loads the models once and shares them.
"""

import json
import re
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import joblib

MODEL_DIR = Path(__file__).resolve().parent / "models"
SECTIONS = {
    "soap": ["Subjective", "Objective", "Assessment", "Plan"],
    "birp": ["Behavior", "Intervention", "Response", "Plan"],
}

# Said when the transcript contains nothing for a section. Never invent findings.
EMPTY = "Nothing in this transcript was identified for this section."

LINE = re.compile(
    r"^\s*(?:\[?\d{1,2}:\d{2}(?::\d{2})?\]?\s*)?"           # optional [00:01:23] timestamp
    r"(?:(?P<speaker>patient|pt|client|doctor|dr\.?|clinician|therapist|counsel(?:l)?or)\s*:\s*)?"
    r"(?P<text>.*)$",
    re.IGNORECASE,
)
PATIENT_WORDS = {"patient", "pt", "client"}
SMALL_TALK = re.compile(r"^(?:good (?:morning|afternoon|evening)|hi|hello|hey|thanks?|thank you|you're welcome|okay|ok|yes|no|sure|great|that is (?:good|great|encouraging)|very good)\b", re.I)

VITALS = re.compile(r"\b(?:bp|blood pressure|heart rate|pulse|spo2|oxygen|temp(?:erature)?)\b\s*(?:is|of|:)?\s*\d[\d./]*|\bbpm\b|oriented x\s?\d", re.I)
MEDS_OR_FOLLOWUP = re.compile(
    r"\b(?:\d+\s*(?:mg|mcg|ml|milligrams?|tablets?|capsules?)\b|prescrib\w*|dosage|twice daily|once daily|prn\b"
    r"|homework|next (?:session|appointment)|follow[- ]?up|schedule)", re.I)
DIAGNOSIS = re.compile(r"\b(?:diagnos\w*|meets criteria|disorder|syndrome|consistent with|major depressive|generalized anxiety|panic disorder|bipolar|ptsd)\b", re.I)
KEYWORDS = {  # weak hints, only used when the model is unsure
    "Objective": ("exam", "observed", "appears", "affect", "speech", "posture", "tremor", "gait", "vitals"),
    "Assessment": ("prognosis", "progress", "remission", "severity", "mild", "moderate", "severe", "stable", "improving"),
    "Plan": ("recommend", "continue", "practice", "referral", "goal", "treatment", "exercise"),
}


class MLClinicalSummarizer:
    def __init__(self):
        self.lock = threading.RLock()
        self.models: Dict[str, Any] = {}
        self._mtimes: Dict[str, Tuple[str, float]] = {}
        self.refresh()

    # ---------------------------------------------------------------- models

    @staticmethod
    def path(scheme: str) -> Path:
        """The live model file: whatever active_models.json names, else any trained one."""
        try:
            name = json.loads((MODEL_DIR / "active_models.json").read_text(encoding="utf-8"))[scheme]
            if (MODEL_DIR / name).exists():
                return MODEL_DIR / name
        except (OSError, ValueError, KeyError):
            pass
        for kind in ("random_forest", "sgd"):
            if (MODEL_DIR / f"{scheme}_{kind}.joblib").exists():
                return MODEL_DIR / f"{scheme}_{kind}.joblib"
        return MODEL_DIR / f"{scheme}_random_forest.joblib"

    def refresh(self) -> None:
        """Load models that are new, switched, or retrained since we last looked (cheap file-time check)."""
        with self.lock:
            for scheme in SECTIONS:
                path = self.path(scheme)
                if not path.exists():
                    continue
                stamp = (path.name, path.stat().st_mtime)
                if stamp != self._mtimes.get(scheme):
                    try:
                        self.models[scheme] = joblib.load(path)
                        self._mtimes[scheme] = stamp
                    except Exception as e:  # keep the previous model rather than failing requests
                        print(f"[inference] could not load {path.name}: {e}")

    def is_ready(self) -> bool:
        self.refresh()
        return "soap" in self.models

    @property
    def soap_model(self):
        return self.models.get("soap")

    @property
    def birp_model(self):
        return self.models.get("birp")

    @property
    def model_name(self) -> str:
        clf = self.soap_model[-1] if self.soap_model is not None else None
        kind = "Random Forest" if type(clf).__name__ == "RandomForestClassifier" else "linear SGD"
        return f"SOAP/BIRP section classifier ({kind}, MTS-Dialog)"

    # ---------------------------------------------------------------- parsing

    @staticmethod
    def segment_transcript(transcript: str) -> List[Tuple[Optional[str], str]]:
        """Return (speaker, sentence) pairs. Speaker is 'patient', 'clinician' or None."""
        pieces = []
        for line in (transcript or "").splitlines():
            m = LINE.match(line)
            text = re.sub(r"\s+", " ", m.group("text")).strip()
            if not text:
                continue
            who = m.group("speaker")
            speaker = None if not who else "patient" if who.lower() in PATIENT_WORDS else "clinician"
            for s in re.split(r"(?<=[.!?])\s+", text):
                words = len(s.split())
                clinical = VITALS.search(s) or MEDS_OR_FOLLOWUP.search(s) or DIAGNOSIS.search(s)
                filler = (SMALL_TALK.match(s) and words <= 5) or (speaker == "clinician" and words < 5)
                if words >= 3 and (clinical or not filler):
                    pieces.append((speaker, s))
        return pieces

    # ---------------------------------------------------------------- classification

    def _predict(self, scheme: str, texts: List[str]) -> List[Dict[str, float]]:
        """Probability per section for every text, in one batched call."""
        model = self.models.get(scheme)
        if model is None or not texts:
            fallback = SECTIONS[scheme][0]
            return [{fallback: 0.5} for _ in texts]
        with self.lock:
            probs = model.predict_proba(texts)
            classes = [str(c) for c in model.classes_]
        return [dict(zip(classes, map(float, row))) for row in probs]

    def predict_utterance_category(self, utterance: str, model_type: str = "soap") -> Dict[str, Any]:
        self.refresh()
        scheme = "birp" if model_type.lower() == "birp" and "birp" in self.models else "soap"
        scores = self._predict(scheme, [utterance])[0]
        best = max(scores, key=scores.get)
        return {"category": best, "confidence": scores[best], "all_scores": scores}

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

    @staticmethod
    def _birp_rules(speaker, text, section, conf):
        if speaker == "patient":  # the patient's words show their behavior or their response
            return ("Response" if section == "Response" else "Behavior"), conf
        if MEDS_OR_FOLLOWUP.search(text) and not text.endswith("?"):
            return "Plan", max(conf, 0.95)
        if speaker == "clinician" and (section != "Plan" or text.endswith("?")):
            return "Intervention", conf  # what the clinician said or asked is the intervention
        return section, conf

    def _classify(self, scheme: str, pieces) -> Dict[str, List[Tuple[int, str, float]]]:
        rules = self._soap_rules if scheme == "soap" else self._birp_rules
        buckets = {name: [] for name in SECTIONS[scheme]}
        for i, ((speaker, text), scores) in enumerate(zip(pieces, self._predict(scheme, [t for _, t in pieces]))):
            section = max(scores, key=scores.get)
            section, conf = rules(speaker, text, section, scores[section])
            if section in buckets:  # None means "leave it out of the note"
                buckets[section].append((i, text, conf))
        return buckets

    def classify_dialogue_soap(self, utterances: List[str]):
        return {k: [(t, c) for _, t, c in v] for k, v in self._classify("soap", [(None, u) for u in utterances]).items()}

    def classify_dialogue_birp(self, utterances: List[str]):
        return {k: [(t, c) for _, t, c in v] for k, v in self._classify("birp", [(None, u) for u in utterances]).items()}

    classify_dialogue = classify_dialogue_soap

    # ---------------------------------------------------------------- notes

    @staticmethod
    def _section_text(items, limit: int = 5) -> str:
        """Pick the most confident, most informative sentences and keep them in the order they were said."""
        best = sorted(items, key=lambda x: x[2] * min(len(x[1]), 200), reverse=True)
        chosen, seen = [], set()
        for i, text, _ in best:
            if text.lower() not in seen:
                seen.add(text.lower())
                chosen.append((i, text))
            if len(chosen) == limit:
                break
        return "\n".join(f"- {t}" for _, t in sorted(chosen)) or EMPTY

    def _note(self, scheme: str, transcript: str) -> Dict[str, Any]:
        self.refresh()
        pieces = self.segment_transcript(transcript)
        names = SECTIONS[scheme]
        if not pieces:
            sections = {n.lower(): EMPTY for n in names}
            note = "No transcript available."
        else:
            buckets = self._classify(scheme, pieces)
            sections = {n.lower(): self._section_text(buckets[n]) for n in names}
            note = "\n\n".join(f"### {n.upper()}\n{sections[n.lower()]}" for n in names)
        return {f"{scheme}_note": note, **sections, "total_utterances": len(pieces), "model_used": self.model_name}

    def summarize_to_soap(self, transcript: str) -> Dict[str, Any]:
        return self._note("soap", transcript)

    def summarize_to_birp(self, transcript: str) -> Dict[str, Any]:
        return self._note("birp", transcript)

    def summarize_combined(self, transcript: str) -> Dict[str, Any]:
        soap, birp = self.summarize_to_soap(transcript), self.summarize_to_birp(transcript)
        assessment = "\n".join(t for t in (soap["assessment"], birp["response"]) if t != EMPTY) or EMPTY
        note = "\n\n".join([
            "CLINICAL SESSION NOTE (SOAP + BIRP)",
            f"### 1. SUBJECTIVE & PATIENT BEHAVIOR\n{soap['subjective']}",
            f"### 2. OBJECTIVE OBSERVATIONS\n{soap['objective']}",
            f"### 3. THERAPEUTIC INTERVENTIONS\n{birp['intervention']}",
            f"### 4. ASSESSMENT & PATIENT RESPONSE\n{assessment}",
            f"### 5. PLAN & ACTION ITEMS\n{soap['plan']}",
        ])
        return {"clinical_note": note, "combined_note": note, "soap": soap, "birp": birp, "model_used": self.model_name}


_shared: Optional[MLClinicalSummarizer] = None
_shared_lock = threading.Lock()


def get_summarizer() -> MLClinicalSummarizer:
    """The one shared summarizer (models stay in memory between requests)."""
    global _shared
    with _shared_lock:
        if _shared is None:
            _shared = MLClinicalSummarizer()
        return _shared


if __name__ == "__main__":
    demo = """Patient: I have had severe anxiety and trouble sleeping every night for three weeks.
Doctor: I notice muscle tension and rapid breathing. Blood pressure is 126/82, heart rate 84 bpm.
Doctor: This is consistent with generalized anxiety disorder.
Doctor: Let's start Sertraline 50 mg daily, practice breathing exercises, and follow up next Tuesday."""
    s = get_summarizer()
    print("Models loaded:", ", ".join(s.models) or "none - run python ml/train_models.py")
    print("\n" + s.summarize_to_soap(demo)["soap_note"])
    print("\n" + s.summarize_to_birp(demo)["birp_note"])
