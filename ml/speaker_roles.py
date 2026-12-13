"""Speaker-role labelling: decide which transcript turns are the Therapist vs the Client.

Why this exists: Whisper returns words, not speakers. Labelling turns by position
(even = therapist, odd = client) breaks as soon as one person speaks twice in a row.

How it decides (each signal is optional; the module degrades gracefully):
  1. Turn segmentation - Whisper word timestamps; a new turn starts at a pause.
  2. Voice clustering - MFCC voice-print per turn, clustered into 2 voices (numpy/scipy/sklearn).
  3. Text role classifier - TF-IDF + logistic regression trained on labelled dialogue
     (MTS-Dialog doctor/patient + samples/*.txt + clinician corrections in data/feedback/).
  4. Viterbi decoding - combines 2 + 3 with a turn-taking prior so the sequence is coherent.

Train / evaluate:   python ml/speaker_roles.py            (writes ml/models/speaker_role.joblib)
Use from code:      get_role_labeler().label_audio(path) / .label_text(text)
"""
from __future__ import annotations

import json
import logging
import math
import re
import sys
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent
MODEL_PATH = ROOT / "ml" / "models" / "speaker_role.joblib"
FEEDBACK_PATH = ROOT / "data" / "feedback" / "speaker_roles.jsonl"
MTS_DIR = ROOT / "data" / "MTS-Dialog-main" / "Main-Dataset"
SAMPLES_DIR = ROOT / "samples"

THERAPIST = "Therapist"
CLIENT = "Client"
ROLES = (THERAPIST, CLIENT)  # state 0, state 1

_ALIASES = {
    "doctor": THERAPIST, "dr": THERAPIST, "therapist": THERAPIST, "clinician": THERAPIST,
    "counselor": THERAPIST, "counsellor": THERAPIST, "psychologist": THERAPIST, "provider": THERAPIST,
    "patient": CLIENT, "client": CLIENT,
}
_LABEL_RE = re.compile(r"^\s*(?:\[[^\]]*\]\s*)?([A-Za-z_ ]{2,20}?)\s*:\s*(.+)$")

FEEDBACK_WEIGHT = 5.0   # a clinician correction counts more than a dataset line
TURN_GAP_S = 0.3        # pause after sentence end that starts a new turn (over-splitting is
                        # harmless: same-speaker turns are merged back after labelling)
HARD_GAP_S = 1.4        # pause that always starts a new turn
AUDIO_SWITCH_P = 0.6    # audio turns are over-segmented, so switching is only mildly favoured

def normalize_role(label: str) -> Optional[str]:
    return _ALIASES.get(label.strip().lower().replace("_", " ").split(" ")[0])

def parse_labeled_lines(text: str) -> List[Tuple[str, str]]:
    """'Doctor: hi' / 'Client: hello' lines -> [(utterance, role)]. Unknown speakers are skipped."""
    out = []
    for line in text.splitlines():
        m = _LABEL_RE.match(line)
        if not m:
            continue
        role = normalize_role(m.group(1))
        utt = m.group(2).strip()
        if role and utt:
            out.append((utt, role))
    return out

def has_role_labels(text: str) -> bool:
    lines = [l for l in text.splitlines() if l.strip()]
    return bool(lines) and len(parse_labeled_lines(text)) >= max(1, int(0.6 * len(lines)))

def format_timestamp(seconds: float) -> str:
    s = max(0, int(seconds))
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"

def format_turns(turns: Sequence[Tuple[str, str]], starts: Optional[Sequence[float]] = None) -> str:
    """Merge consecutive same-speaker turns and render 'Role: text' lines.
    With `starts` (seconds into the audio) each line is '[00:00:38] Role: text', stamped with
    the time the merged turn began."""
    merged: List[list] = []
    for i, (role, text) in enumerate(turns):
        if merged and merged[-1][0] == role:
            merged[-1][1] += " " + text
        else:
            merged.append([role, text, starts[i] if starts is not None else None])
    return "\n".join((f"[{format_timestamp(st)}] " if st is not None else "") + f"{r}: {t.strip()}"
                     for r, t, st in merged)

# Data
def _mts_dialogues(names: Iterable[str]) -> List[List[Tuple[str, str]]]:
    try:
        import pandas as pd
    except ImportError:
        return []
    dialogues = []
    for name in names:
        p = MTS_DIR / name
        if not p.exists():
            continue
        for d in pd.read_csv(p)["dialogue"].dropna():
            turns = parse_labeled_lines(str(d))
            if len(turns) >= 2:
                dialogues.append(turns)
    return dialogues

def _sample_dialogues() -> List[List[Tuple[str, str]]]:
    out = []
    for p in sorted(SAMPLES_DIR.glob("*.txt")):
        if p.with_suffix(".mp3").exists():  # held out: reference answers for the sample audio
            continue
        turns = parse_labeled_lines(p.read_text(encoding="utf-8", errors="ignore"))
        if len(turns) >= 2:
            out.append(turns)
    return out

def _feedback_rows() -> List[Tuple[str, str]]:
    rows = []
    if FEEDBACK_PATH.exists():
        for line in FEEDBACK_PATH.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
                role = normalize_role(r.get("role", ""))
                if role and r.get("text", "").strip():
                    rows.append((r["text"].strip(), role))
            except json.JSONDecodeError:
                continue
    return rows

def record_feedback(text: str, role: str, source: str = "clinician") -> dict:
    """Persist one clinician correction (gitignored: contains session text)."""
    norm = normalize_role(role)
    if not norm or not text.strip():
        raise ValueError("text must be non-empty and role must be therapist/client")
    FEEDBACK_PATH.parent.mkdir(parents=True, exist_ok=True)
    row = {"text": text.strip(), "role": norm, "source": source,
           "at": datetime.now(timezone.utc).isoformat()}
    with FEEDBACK_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


# Model

# Role cues the n-gram model can't infer from data alone. In dialogue datasets "I am ..." is
# overwhelmingly the patient, so "I am prescribing" gets misread; and questions lean clinician,
# so "Do I need antibiotics?" gets misread. Each cue is one feature column the classifier weights.
_CUES = {
    # clinician acts: only the clinician prescribes / orders / refers / doses
    "t_prescribe": r"\b(?:i(?:'m| am)?|we(?:'re| are)?|i'll|i will|we'll|we will)\s+(?:not\s+)?(?:going to\s+|gonna\s+)?"
                   r"(?:prescrib\w*|order\w*|refer\w*|start(?:ing)? you|put(?:ting)? you on|switch(?:ing)? you|"
                   r"increas\w*|decreas\w*|taper\w*|adjust\w*|recommend\w*|suggest\w*|advis\w*)",
    "t_whatiprescribe": r"\b(?:here is|here's|this is) what (?:i|we)(?:'m| am| are| will| would| 'd)?\s*\w*",
    "t_plan": r"\b(?:our goal|the goal|the plan|my plan|treatment plan|going forward|for the next \w+ (?:days|weeks))\b",
    "t_lets": r"\b(?:let's|let us)\b",
    "t_followup": r"\b(?:follow[- ]?up|come back (?:in|if)|see you (?:again )?in|schedule)\b",
    "t_directive": r"\b(?:i want you to|i'd like you to|i would like you to|make sure (?:you|to)|you (?:should|need to|must))\b",
    "t_dosing": r"\b(?:take|use|apply)\b.{0,40}\b(?:daily|twice|once|times a day|every \w+ hours|after (?:food|meals)|before bed)\b",
    "t_ask_you": r"\b(?:how (?:are|have|do|did|is|long|often|much) you|are you|have you|do you|did you|can you|tell me)\b",
    # client: asking for own permission/advice, own symptoms, addressing the clinician
    "c_ask_me": r"\b(?:do|should|can|could|will|would|must) i\b|\bis it (?:bad|serious|normal|okay|ok|safe)\b|\bam i\b",
    "c_feel": r"\bi(?:'ve| have)? (?:been )?(?:feel\w*|felt|hurt\w*|can't|cannot|couldn't|don't|didn't|was|am (?:so|really|very|not|feeling|worried|scared|tired))\b",
    "c_my": r"\bmy (?:husband|wife|son|daughter|mom|mother|dad|father|boss|partner|chest|head|back|stomach|sleep|anxiety|pain)\b",
    "c_doctor": r"\b(?:doctor|doc|dr\.?)\b[\s,.?!]*$|^(?:thank you|thanks|hello|hi|okay|ok)[,]?\s+(?:doctor|doc|dr)\b",
}
_CUE_RES = {k: re.compile(v, re.I) for k, v in _CUES.items()}

# Fixed log-odds boosts (positive = Therapist) for cues that are near-unambiguous by role.
# The classifier learns cue weights from data where these phrases are rare, so it under-trusts
# them; this prior encodes the clinical fact (only the clinician prescribes / gives dosing).
_CUE_PRIOR = {"t_prescribe": 2.5, "t_whatiprescribe": 2.5, "t_dosing": 2.0, "t_plan": 1.0,
              "c_ask_me": -2.0, "c_feel": -1.0}


class RoleCueFeatures:
    """sklearn transformer: one 0/1 column per role cue (stateless, picklable)."""

    def fit(self, _X, _y=None):
        return self

    def transform(self, X):
        from scipy.sparse import csr_matrix
        return csr_matrix(np.array([[1.0 if r.search(t) else 0.0 for r in _CUE_RES.values()] for t in X]))

    def get_params(self, deep=True):  # noqa: ARG002 - sklearn API
        del deep
        return {}

    def set_params(self, **_params):
        return self


def _cue_prior(text: str) -> float:
    return sum(w for k, w in _CUE_PRIOR.items() if _CUE_RES[k].search(text))


def _build_pipeline():
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import FeatureUnion, Pipeline

    features = FeatureUnion([
        ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True, lowercase=True)),
        ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=3, sublinear_tf=True)),
        ("cues", RoleCueFeatures()),
    ], transformer_weights={"word": 1.0, "char": 1.0, "cues": 2.0})
    return Pipeline([("feat", features),
                     ("clf", LogisticRegression(C=4.0, max_iter=2000, class_weight="balanced"))])


def _turn_stats(dialogues: List[List[Tuple[str, str]]]) -> Tuple[float, float]:
    starts = [d[0][1] == THERAPIST for d in dialogues]
    switches = [a[1] != b[1] for d in dialogues for a, b in zip(d, d[1:])]
    p_start = (sum(starts) + 1) / (len(starts) + 2)
    p_switch = (sum(switches) + 1) / (len(switches) + 2)
    return p_start, p_switch


def train(verbose: bool = True) -> dict:
    """Train the text role classifier and save it. Returns evaluation metrics."""
    import joblib

    train_d = _mts_dialogues(["MTS-Dialog-TrainingSet.csv", "MTS-Dialog-ValidationSet.csv"]) + _sample_dialogues()
    test_d = _mts_dialogues(["MTS-Dialog-TestSet-1-MEDIQA-Chat-2023.csv", "MTS-Dialog-TestSet-2-MEDIQA-Sum-2023.csv"])
    feedback = _feedback_rows()
    if not train_d and not feedback:
        raise RuntimeError("No labelled dialogue found (data/MTS-Dialog-main or samples/*.txt).")

    X = [t for d in train_d for t, _ in d] + [t for t, _ in feedback]
    y = [r for d in train_d for _, r in d] + [r for _, r in feedback]
    w = [1.0] * (len(X) - len(feedback)) + [FEEDBACK_WEIGHT] * len(feedback)
    p_start, p_switch = _turn_stats(train_d) if train_d else (0.8, 0.9)

    pipe = _build_pipeline()
    pipe.fit(X, y, clf__sample_weight=np.asarray(w))

    labeler = RoleLabeler(pipe, p_start=p_start, p_switch=p_switch)
    metrics = {"train_turns": len(X), "feedback_rows": len(feedback),
               "p_start_therapist": round(p_start, 3), "p_switch": round(p_switch, 3)}
    if test_d:
        metrics.update(labeler.evaluate(test_d))

    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"pipeline": pipe, "p_start": p_start, "p_switch": p_switch,
                 "metrics": metrics, "trained_at": datetime.now(timezone.utc).isoformat()}, MODEL_PATH)
    if verbose:
        print(json.dumps(metrics, indent=2))
        print(f"Saved -> {MODEL_PATH}")
    return metrics


# Audio

@dataclass
class Turn:
    text: str
    start: float = 0.0
    end: float = 0.0
    cluster: Optional[int] = None
    role: Optional[str] = None


def _whisper_turns(audio_path: str, model) -> List[Turn]:
    segments, _ = model.transcribe(str(audio_path), beam_size=5, word_timestamps=True)
    words = [w for s in segments for w in (s.words or [])]
    turns: List[Turn] = []
    cur: List = []
    for i, w in enumerate(words):
        cur.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else None
        gap = (nxt.start - w.end) if nxt else math.inf
        sentence_end = w.word.strip()[-1:] in ".?!"
        if nxt is None or gap >= HARD_GAP_S or (sentence_end and gap >= TURN_GAP_S):
            text = "".join(x.word for x in cur).strip()
            if text:
                turns.append(Turn(text=text, start=cur[0].start, end=cur[-1].end))
            cur = []
    return turns


def _mfcc(signal: np.ndarray, sr: int = 16000, n_mfcc: int = 20, n_mels: int = 40) -> np.ndarray:
    """Plain numpy/scipy MFCC (frames x n_mfcc). Avoids librosa/torchaudio dependencies."""
    from scipy.fft import dct

    frame, hop, n_fft = int(0.025 * sr), int(0.010 * sr), 512
    if len(signal) < frame:
        return np.empty((0, n_mfcc))
    signal = np.append(signal[0], signal[1:] - 0.97 * signal[:-1])
    n_frames = 1 + (len(signal) - frame) // hop
    idx = np.arange(frame)[None, :] + hop * np.arange(n_frames)[:, None]
    frames = signal[idx] * np.hamming(frame)
    power = (np.abs(np.fft.rfft(frames, n_fft)) ** 2) / n_fft

    mel = lambda f: 2595 * np.log10(1 + f / 700.0)
    inv = lambda m: 700 * (10 ** (m / 2595.0) - 1)
    pts = inv(np.linspace(mel(60), mel(sr / 2 - 200), n_mels + 2))
    bins = np.floor((n_fft + 1) * pts / sr).astype(int)
    fb = np.zeros((n_mels, n_fft // 2 + 1))
    for m in range(1, n_mels + 1):
        l, c, r = bins[m - 1], bins[m], bins[m + 1]
        if c > l:
            fb[m - 1, l:c] = (np.arange(l, c) - l) / (c - l)
        if r > c:
            fb[m - 1, c:r] = (r - np.arange(c, r)) / (r - c)
    energy = np.log(np.maximum(power @ fb.T, 1e-10))
    return dct(energy, type=2, axis=1, norm="ortho")[:, :n_mfcc]


def _cluster_voices(audio: np.ndarray, turns: List[Turn], sr: int = 16000) -> float:
    """Assign turn.cluster in {0,1} by voice; returns a confidence in [0,1] (0 = unusable)."""
    from sklearn.cluster import KMeans
    from sklearn.metrics import silhouette_score
    from sklearn.preprocessing import StandardScaler

    feats, keep = [], []
    for i, t in enumerate(turns):
        seg = audio[int(t.start * sr): int(t.end * sr)]
        m = _mfcc(seg, sr)
        if len(m) < 30:  # < ~0.3 s of speech: too short for a voice print
            continue
        frame_energy = m[:, 0]
        voiced = m[frame_energy > np.percentile(frame_energy, 30)]
        coeffs = voiced[:, 1:]  # drop c0 (loudness)
        feats.append(np.concatenate([coeffs.mean(0), coeffs.std(0)]))
        keep.append(i)
    if len(feats) < 3:
        return 0.0

    X = StandardScaler().fit_transform(np.asarray(feats))
    km = KMeans(n_clusters=2, n_init=10, random_state=0).fit(X)
    if min(np.bincount(km.labels_, minlength=2)) == 0:
        return 0.0
    sil = float(silhouette_score(X, km.labels_))
    for i, lab in zip(keep, km.labels_):
        turns[i].cluster = int(lab)
    # silhouette ~0.1 = noise, >=0.35 = clearly two voices
    return float(np.clip((sil - 0.08) / 0.27, 0.0, 1.0))

# Labeler

class RoleLabeler:
    def __init__(self, pipeline=None, p_start: float = 0.8, p_switch: float = 0.9):
        self.pipeline = pipeline
        # Sessions usually open with the clinician (~98% in MTS-Dialog), but a pasted excerpt may
        # open with a client question; cap the prior so one clear client line can override it.
        self.p_start = min(p_start, 0.8)
        self.p_switch = p_switch

    # ---- emissions
    def _text_loglik(self, texts: Sequence[str]) -> np.ndarray:
        """(n, 2) log-likelihood-ish scores for [Therapist, Client]."""
        if self.pipeline is not None and texts:
            classes = list(self.pipeline.classes_)
            proba = self.pipeline.predict_proba(list(texts))
            p = np.stack([proba[:, classes.index(THERAPIST)], proba[:, classes.index(CLIENT)]], 1)
            logit = np.log(p[:, 0] / np.clip(p[:, 1], 1e-9, None)) + np.array([_cue_prior(t) for t in texts])
            p_t = 1 / (1 + np.exp(-logit))
            # Cap confidence: one sentence ("My name is Dr. X") must not outvote a clear voice.
            return np.log(np.clip(np.stack([p_t, 1 - p_t], 1), 0.02, 0.98))
        return np.log(np.asarray([_heuristic(t) for t in texts]).reshape(-1, 2))

    # ---- decoding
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

    def assign(self, turns: List[Turn], voice_conf: float = 0.0, p_switch: Optional[float] = None) -> List[Turn]:
        if not turns:
            return turns
        emis = self._text_loglik([t.text for t in turns])
        if voice_conf > 0 and any(t.cluster is not None for t in turns):
            # Map voice cluster -> role using the summed text evidence of that voice.
            margin = emis[:, 0] - emis[:, 1]
            s0 = sum(margin[i] for i, t in enumerate(turns) if t.cluster == 0)
            s1 = sum(margin[i] for i, t in enumerate(turns) if t.cluster == 1)
            therapist_cluster = 0 if s0 >= s1 else 1
            bonus = 6.0 * voice_conf  # log-space weight of the voice signal (text caps at ~3.9)
            for i, t in enumerate(turns):
                if t.cluster is not None:
                    emis[i, 0 if t.cluster == therapist_cluster else 1] += bonus
        path = self._viterbi(emis, self.p_switch if p_switch is None else p_switch)
        for t, s in zip(turns, path):
            t.role = ROLES[s]
        return turns

    # ---- public API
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

    def label_text(self, text: str) -> str:
        """Label an unlabelled transcript (one turn per line, or free text split into sentences)."""
        if not text.strip() or has_role_labels(text):
            return text
        lines = [l.strip() for l in text.splitlines() if l.strip()]
        if len(lines) <= 1:
            lines = [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s]
            p_switch = AUDIO_SWITCH_P
        else:
            p_switch = None
        turns = self.assign([Turn(text=l) for l in lines], p_switch=p_switch)
        return format_turns([(t.role, t.text) for t in turns])

    def label_audio(self, audio_path: str, whisper_model) -> Tuple[str, dict]:
        """Transcribe + diarize. Returns (labelled transcript, info)."""
        turns = _whisper_turns(audio_path, whisper_model)
        voice_conf = 0.0
        try:
            from faster_whisper import decode_audio
            audio = decode_audio(str(audio_path), sampling_rate=16000)
            voice_conf = _cluster_voices(audio, turns)
        except Exception as e:  # voice clustering is a bonus, never a hard failure
            log.warning("Voice clustering skipped: %s", e)
        self.assign(turns, voice_conf=voice_conf, p_switch=AUDIO_SWITCH_P)
        info = {"turns": len(turns), "voice_confidence": round(voice_conf, 2),
                "text_model": self.pipeline is not None}
        return format_turns([(t.role, t.text) for t in turns], starts=[t.start for t in turns]), info

    def evaluate(self, dialogues: List[List[Tuple[str, str]]]) -> dict:
        tot = per_turn = seq = alt = 0
        for d in dialogues:
            texts, gold = [t for t, _ in d], [r for _, r in d]
            emis = self._text_loglik(texts)
            ind = [ROLES[int(i)] for i in emis.argmax(1)]
            dec = [ROLES[s] for s in self._viterbi(emis, self.p_switch)]
            alternate = [ROLES[i % 2] for i in range(len(d))]
            tot += len(d)
            per_turn += sum(a == b for a, b in zip(ind, gold))
            seq += sum(a == b for a, b in zip(dec, gold))
            alt += sum(a == b for a, b in zip(alternate, gold))
        return {"test_turns": tot,
                "acc_alternating_baseline": round(alt / tot, 4),
                "acc_text_only": round(per_turn / tot, 4),
                "acc_text_plus_sequence": round(seq / tot, 4)}


_Q_WORDS = re.compile(r"^(how|what|when|where|why|can you|could you|do you|did you|have you|are you|tell me|let's|let us)\b", re.I)


def _heuristic(text: str) -> Tuple[float, float]:
    """No-model fallback: questions/directives lean therapist, first-person lean client."""
    t = text.strip()
    score = 0.0
    if t.endswith("?"):
        score += 1.0
    if _Q_WORDS.match(t):
        score += 1.0
    fp = len(re.findall(r"\b(i|i'm|i've|my|me)\b", t.lower()))
    score -= min(fp, 4) * 0.5
    p = 1 / (1 + math.exp(-score))
    return p, 1 - p


_instance: Optional[RoleLabeler] = None
_lock = threading.Lock()


def get_role_labeler(reload: bool = False) -> RoleLabeler:
    """Load the trained model once (never per request). Falls back to heuristics."""
    global _instance
    with _lock:
        if _instance is None or reload:
            try:
                import joblib
                bundle = joblib.load(MODEL_PATH)
                _instance = RoleLabeler(bundle["pipeline"], bundle["p_start"], bundle["p_switch"])
            except Exception as e:
                log.warning("Speaker-role model unavailable (%s); using heuristic fallback. "
                            "Run: python ml/speaker_roles.py", e)
                _instance = RoleLabeler()
        return _instance


_retrain_state = {"running": False, "pending": False, "last_metrics": None, "last_error": None}


def retrain_async() -> dict:
    """Retrain in a background thread (after clinician corrections) and hot-swap the model.
    Calls made while a retrain is running are coalesced into one follow-up retrain."""
    def worker():
        while True:
            try:
                _retrain_state["last_metrics"] = train(verbose=False)
                _retrain_state["last_error"] = None
                get_role_labeler(reload=True)
            except Exception as e:
                log.exception("Speaker-role retrain failed")
                _retrain_state["last_error"] = str(e)
            with _lock:
                if not _retrain_state["pending"]:
                    _retrain_state["running"] = False
                    return
                _retrain_state["pending"] = False

    with _lock:
        if _retrain_state["running"]:
            _retrain_state["pending"] = True
        else:
            _retrain_state["running"] = True
            threading.Thread(target=worker, daemon=True).start()
    return {k: _retrain_state[k] for k in ("running", "pending")}


def status() -> dict:
    info = {"model_path": str(MODEL_PATH), "model_exists": MODEL_PATH.exists(),
            "feedback_rows": len(_feedback_rows()), **{k: v for k, v in _retrain_state.items()}}
    try:
        import joblib
        b = joblib.load(MODEL_PATH)
        info.update(metrics=b.get("metrics"), trained_at=b.get("trained_at"))
    except Exception:
        pass
    return info


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    # Run via the package so the saved model references ml.speaker_roles.RoleCueFeatures,
    # not __main__.RoleCueFeatures (which the backend could not unpickle).
    sys.path.insert(0, str(ROOT))
    from ml import speaker_roles as _sr
    _sr.train()
    if len(sys.argv) > 1:  # optional: python ml/speaker_roles.py samples/x.mp3
        from faster_whisper import WhisperModel
        labeler = _sr.get_role_labeler(reload=True)
        wm = WhisperModel("base", device="cpu", compute_type="int8")
        for p in sys.argv[1:]:
            text, info = labeler.label_audio(p, wm)
            print(f"\n=== {p} {info}\n{text}")
