
import os
import re
import uuid
import logging
from datetime import datetime
from typing import List, Dict, Tuple, Optional

# Tokenizer (tiktoken if available, else simple word split)
try:
    import tiktoken
except ImportError:
    tiktoken = None

# Vector database (ChromaDB)
try:
    import chromadb
except ImportError:
    chromadb = None

# Logging configuration
LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "logs")
os.makedirs(LOG_DIR, exist_ok=True)
log = logging.getLogger("backend.rag")
if not log.handlers:
    fh = logging.FileHandler(os.path.join(LOG_DIR, "rag.log"))
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(fh)
log.setLevel(os.getenv("RAG_LOG_LEVEL", "INFO"))

# Persistent ChromaDB storage path
CHROMADB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "chromadb")
os.makedirs(CHROMADB_PATH, exist_ok=True)

# Configuration constants
COLLECTION_NAME = "therapy_transcripts"
CHUNK_SIZE_TOKENS = int(os.getenv("CHUNK_SIZE_TOKENS", "512"))
CHUNK_OVERLAP_TOKENS = int(os.getenv("CHUNK_OVERLAP_TOKENS", "64"))
CONFIDENCE_THRESHOLD = float(os.getenv("CONFIDENCE_THRESHOLD", "0.2"))  # on-topic questions score ~0.3, unrelated ~0.0-0.1

# Initialize ChromaDB client (with lightweight in-memory fallback)
chroma_client = None
if chromadb is not None:
    try:
        chroma_client = chromadb.PersistentClient(path=CHROMADB_PATH)
    except Exception:
        try:
            chroma_client = chromadb.Client()
        except Exception:
            chroma_client = None

if chroma_client is None:
    class InMemoryCollection:
        def __init__(self):
            self.docs = []
            self.ids = []
            self.metadatas = []

        def add(self, ids, documents, metadatas=None):
            for _id, doc, md in zip(ids, documents, metadatas or [{}] * len(documents)):
                self.ids.append(_id)
                self.docs.append(doc)
                self.metadatas.append(md)

        def upsert(self, ids, documents, metadatas=None):
            for _id, doc, md in zip(ids, documents, metadatas or [{}] * len(documents)):
                if _id in self.ids:
                    i = self.ids.index(_id)
                    self.docs[i], self.metadatas[i] = doc, md
                else:
                    self.add([_id], [doc], [md])

        def count(self):
            return len(self.ids)

        def query(self, query_texts, n_results=5, where=None, include=None):
            q_words = set(w for w in query_texts[0].lower().split() if len(w) > 2)
            scored = []
            for doc, md in zip(self.docs, self.metadatas):
                if where and any(md.get(k) != v for k, v in where.items()):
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

        def delete(self, where=None, ids=None):
            filtered = [
                (i, d, m) for i, d, m in zip(self.ids, self.docs, self.metadatas)
                if not ((where and all(m.get(k) == v for k, v in where.items())) or (ids and i in ids))
            ]
            self.ids = [f[0] for f in filtered]
            self.docs = [f[1] for f in filtered]
            self.metadatas = [f[2] for f in filtered]

        def get(self, include=None, ids=None):
            return {"ids": list(self.ids), "metadatas": list(self.metadatas), "documents": list(self.docs)}

    class InMemoryClient:
        def __init__(self):
            self._collections = {}

        def get_or_create_collection(self, name, metadata=None):
            if name not in self._collections:
                self._collections[name] = InMemoryCollection()
            return self._collections[name]

    chroma_client = InMemoryClient()


# Tokenizer setup
if tiktoken is not None:
    try:
        encoding = tiktoken.encoding_for_model("gpt-3.5-turbo")
    except Exception:
        encoding = tiktoken.get_encoding("cl100k_base")
else:
    class _SimpleEncoding:
        def encode(self, text: str):
            return text.split()
        def decode(self, tokens):
            return " ".join(tokens)
    encoding = _SimpleEncoding()


def get_collection():
    """Get or create the therapy transcripts collection."""
    if chroma_client is None:
        raise RuntimeError("ChromaDB client is not initialized.")
    return chroma_client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"}
    )


def count_tokens(text: str) -> int:
    """Count tokens in a text string."""
    try:
        return len(encoding.encode(text))
    except Exception:
        return len(text) // 4


def split_into_chunks(text: str, chunk_size: int = CHUNK_SIZE_TOKENS, overlap: int = CHUNK_OVERLAP_TOKENS) -> List[str]:
    """Split text into overlapping chunks based on token count."""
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
    """Split transcript into chunks and store into ChromaDB vector database."""
    if chroma_client is None:
        log.warning("ChromaDB client not available.")
        return None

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
            "total_chunks": len(chunks),
        }
        for i in range(len(chunks))
    ]

    collection.add(
        ids=chunk_ids,
        documents=chunks,
        metadatas=chunk_metadatas,
    )
    log.info(f"Stored {len(chunks)} chunks for transcript {transcript_id}")
    return transcript_id


def _distance_converter(collection):
    """Turn a ChromaDB distance into cosine similarity (0..1) for whatever metric the collection uses.

    Collections created by older runs use squared L2 (0..4 for normalised embeddings), not cosine,
    and `get_or_create_collection` never changes an existing collection's metric.
    """
    space = "cosine"
    try:
        space = (collection.configuration_json or {}).get("hnsw", {}).get("space") or space
    except Exception:
        space = (getattr(collection, "metadata", None) or {}).get("hnsw:space", space)
    if space == "l2":
        return lambda d: 1.0 - d / 2.0   # squared L2 between unit vectors = 2 - 2*cos
    return lambda d: 1.0 - d             # cosine and inner product distances = 1 - similarity


def query_chromadb(question: str, transcript_id: str, top_k: int = 5) -> List[Tuple[str, float]]:
    """Retrieve top-K relevant chunks for a question from ChromaDB."""
    if chroma_client is None:
        return []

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

        to_similarity = _distance_converter(collection)
        retrieved_chunks = []
        for doc, distance in zip(results["documents"][0], results["distances"][0]):
            retrieved_chunks.append((doc, max(0.0, min(1.0, to_similarity(float(distance))))))

        return retrieved_chunks
    except Exception as e:
        log.error(f"Error querying ChromaDB: {e}")
        return []


# Patient profiles: one document per patient, so QnA can find patients by what's in
# their record ("allergic to penicillin", "works as a teacher").
PATIENT_COLLECTION_NAME = "patient_profiles"


def get_patient_collection():
    if chroma_client is None:
        raise RuntimeError("ChromaDB client is not initialized.")
    return chroma_client.get_or_create_collection(
        name=PATIENT_COLLECTION_NAME, metadata={"hnsw:space": "cosine"})


def sync_patient_profiles(docs: Dict[str, str]) -> Dict[str, int]:
    """Make the patient index match {username: profile_text}. Only changed profiles are
    re-embedded (content hash in metadata); patients no longer registered are removed."""
    import hashlib
    if chroma_client is None:
        return {"upserted": 0, "removed": 0}
    col = get_patient_collection()
    existing = col.get(include=["metadatas"]) or {}
    have = {i: (m or {}).get("hash") for i, m in zip(existing.get("ids") or [], existing.get("metadatas") or [])}
    want = {f"patient::{u}": (u, t, hashlib.sha1(t.encode("utf-8")).hexdigest()) for u, t in docs.items()}

    changed = [(pid, u, t, h) for pid, (u, t, h) in want.items() if have.get(pid) != h]
    if changed:
        col.upsert(ids=[c[0] for c in changed], documents=[c[2] for c in changed],
                   metadatas=[{"username": c[1], "hash": c[3], "kind": "patient_profile",
                               "updated_at": datetime.utcnow().isoformat()} for c in changed])
    stale = [pid for pid in have if pid not in want]
    if stale:
        col.delete(ids=stale)
    if changed or stale:
        log.info(f"Patient index synced: {len(changed)} upserted, {len(stale)} removed")
    return {"upserted": len(changed), "removed": len(stale)}


def query_patient_profiles(question: str, top_k: int = 3) -> List[Tuple[str, float, str]]:
    """Retrieve (profile_text, similarity, username) for the most relevant patients."""
    if chroma_client is None:
        return []
    try:
        col = get_patient_collection()
        n = col.count()
        if not n:
            return []
        res = col.query(query_texts=[question], n_results=min(top_k, n),
                        include=["documents", "distances", "metadatas"])
        if not res or not res.get("documents") or not res["documents"][0]:
            return []
        to_sim = _distance_converter(col)
        return [(d, max(0.0, min(1.0, to_sim(float(dist)))), (m or {}).get("username", ""))
                for d, dist, m in zip(res["documents"][0], res["distances"][0], res["metadatas"][0])]
    except Exception as e:
        log.error(f"Error querying patient profiles: {e}")
        return []


def rerank_chunks(question: str, chunks_with_scores: List[Tuple[str, float]]) -> List[Tuple[str, float]]:
    """
    Hybrid re-ranker: blends vector similarity (70%) with lexical keyword overlap (30%)
    and applies a small conciseness boost.
    """
    if not chunks_with_scores:
        return []

    q_words = set(w for w in (question or "").lower().split() if len(w) > 2)
    reranked = []

    for chunk, orig_conf in chunks_with_scores:
        chunk_words = set(w for w in chunk.lower().split() if len(w) > 2)
        overlap = 0.0
        if q_words:
            overlap = len(q_words.intersection(chunk_words)) / max(1, len(q_words.union(chunk_words)))

        # 70% vector confidence + 30% keyword overlap
        adjusted = float(orig_conf) * 0.7 + float(overlap) * 0.3

        # Minor boost for concise snippets
        if count_tokens(chunk) < 60:
            adjusted += 0.03

        adjusted = max(0.0, min(1.0, adjusted))
        reranked.append((chunk, adjusted))

    reranked.sort(key=lambda x: x[1], reverse=True)
    return reranked


def build_context_prompt(chunks_with_scores: List[Tuple[str, float]]) -> Tuple[str, List[Dict]]:
    """Format retrieved chunks into a prompt context and citation sources."""
    sources = []
    context_parts = []

    for idx, (chunk, confidence) in enumerate(chunks_with_scores):
        context_parts.append(f"[Source {idx + 1}] {chunk}")
        sources.append({
            "chunk": chunk[:500] + "..." if len(chunk) > 500 else chunk,
            "confidence": round(confidence, 3),
            "index": idx + 1
        })

    context_prompt = "\n\n".join(context_parts)
    return context_prompt, sources


def apply_guardrails(question: str, answer: str) -> Tuple[str, List[str]]:
    """Check LLM answer against clinical guardrails (PII, hallucinations, medical advice)."""
    warnings: List[str] = []
    q_lower = (question or "").lower()
    a_lower = (answer or "").lower()

    # Guardrail 1: PII Protection
    pii_keywords = ["phone", "address", "ssn", "social security", "credit card", "bank account", "password"]
    if any(k in q_lower for k in pii_keywords):
        warnings.append("⚠️ Question may request PII. Sensitive personal information is restricted.")

    # Guardrail 2: Hallucination / Missing Info Indicator
    low_info = ["i don't have information", "not mentioned", "i could not find", "no relevant"]
    if any(k in a_lower for k in low_info):
        warnings.append("ℹ️ Answer indicates limited session information.")

    # Guardrail 3: Clinical Disclaimer
    med_keywords = ["diagnose", "prescribe", "treatment", "medication"]
    if any(k in q_lower for k in med_keywords):
        warnings.append("⚠️ Medical advice: This is AI-assisted clinical analysis. Consult a licensed provider.")

    return answer, warnings


def clear_transcript_embeddings(transcript_id: str) -> bool:
    """Delete all embeddings for a specific transcript from ChromaDB."""
    if chroma_client is None:
        return False
    try:
        collection = get_collection()
        collection.delete(where={"transcript_id": transcript_id})
        log.info(f"Cleared embeddings for transcript {transcript_id}")
        return True
    except Exception as e:
        log.error(f"Error clearing embeddings: {e}")
        return False


def list_stored_transcripts() -> List[str]:
    """Return all unique transcript IDs stored in ChromaDB."""
    if chroma_client is None:
        return []
    try:
        collection = get_collection()
        data = collection.get(include=["metadatas"]) or {}
        metadatas = data.get("metadatas") or []
        return list({m.get("transcript_id") for m in metadatas if isinstance(m, dict) and m.get("transcript_id")})
    except Exception as e:
        log.error(f"Error listing transcripts: {e}")
        return []


def strip_timestamps_and_labels(text: str) -> str:
    """Remove speaker labels and bracketed timestamps from transcript text."""
    if not text:
        return text

    # Remove timestamps like [00:00:06]
    text = re.sub(r"\[\d{1,2}:\d{2}:?\d{0,2}\]", "", text)
    # Remove speaker prefixes
    text = re.sub(r"\b(Therapist|Client|Doctor|Patient|Dr\.?)\s*:\s*", "", text, flags=re.IGNORECASE)
    # Collapse extra whitespace
    return re.sub(r"\s+", " ", text).strip()


def stitch_paragraph_from_sources(sources: List[Dict], max_sentences: int = 6) -> str:
    """Offline extractive fallback: stitch clean sentences from top sources into a summary."""
    if not sources:
        return ""

    cleaned = []
    for s in sources:
        text = strip_timestamps_and_labels(s.get("chunk", ""))
        if text:
            cleaned.append(text)
        if len(cleaned) >= max_sentences:
            break

    paragraph = " ".join(cleaned)
    if len(paragraph) > 1200:
        paragraph = paragraph[:1200].rsplit(".", 1)[0] + "."
    return paragraph


# Offline answers
_QA_STOP = set("""a an the of for to in on at is are was were be been what which who whom how why when where
did does do has have had i you he she they we it this that there and or but with about from as by
tell me please session therapist client patient doctor say said mention mentioned""".split())
_SPEAKER_RE = re.compile(r"^\s*(?:\[\d{1,2}:\d{2}(?::\d{2})?\]\s*)?(Therapist|Client|Doctor|Patient|Dr\.?)\s*:\s*", re.I)
_qa_ef = None
_QA_SYNONYMS = [
    (r"\bhomework|assignment|tasks?\b", "action items this week practice focus on journaling"),
    (r"\bmedic|meds?\b|drug|pill", "prescribe prescription mg tablet dose take"),
    (r"\bplan\b|next steps?|follow[- ]?up", "next week next session focus on recommend continue"),
    (r"\bsleep|insomnia", "sleeping night bed tired exhausted"),
    (r"\bstress|anxi|worr", "stress anxiety overwhelmed hectic"),
    (r"\bsupport|family|husband|wife|partner", "support husband wife family encouraging"),
]


def _sentence_embedder():
    """Same local MiniLM model that ChromaDB uses."""
    global _qa_ef
    if _qa_ef is None:
        try:
            from chromadb.utils import embedding_functions
            _qa_ef = embedding_functions.DefaultEmbeddingFunction()
        except Exception:
            _qa_ef = False
    return _qa_ef or None


def _qa_terms(text: str) -> set:
    return {w[:5] for w in re.findall(r"[a-z0-9']+", text.lower()) if w not in _QA_STOP and len(w) > 2}


def answer_from_chunks(question: str, chunks_with_scores: List[Tuple[str, float]], max_sentences: int = 3,
                       min_score: float = 0.2) -> str:
    """Pick the sentences that best answer the question and say who said them.
    Returns "" when nothing in the chunks is a good match."""
    units = []  # (order, speaker, sentence)
    for chunk, _ in chunks_with_scores or []:
        speaker = ""
        for line in chunk.splitlines():
            m = _SPEAKER_RE.match(line)
            if m:
                who = m.group(1).lower()
                speaker = "therapist" if who in ("therapist", "doctor", "dr", "dr.") else "client"
                line = line[m.end():]
            for sent in re.split(r"(?<=[.!?])\s+", line.strip()):
                sent = sent.strip()
                if len(sent.split()) >= 4 and not any(sent == u[2] for u in units):
                    units.append((len(units), speaker, sent))
    if not units:
        return ""

    # so "homework" also matches "action items", "meds" matches "prescribe", etc.
    expanded = question
    for pat, extra in _QA_SYNONYMS:
        if re.search(pat, question, re.I):
            expanded += " " + extra
    q_terms = _qa_terms(expanded)
    lex = [len(q_terms & _qa_terms(s)) / max(1, len(q_terms)) for _, _, s in units]
    ef = _sentence_embedder()
    if ef is not None:
        import numpy as np
        vecs = np.array(ef([expanded] + [s for _, _, s in units]), dtype=float)
        vecs /= np.linalg.norm(vecs, axis=1, keepdims=True) + 1e-9
        sem = list(vecs[1:] @ vecs[0])
    else:
        sem = [0.0] * len(units)
    asks_therapist = bool(re.search(r"\b(therapist|doctor|recommend|suggest|advise|plan|prescrib|homework|assign|give|gave|given)", question, re.I))
    asks_client = bool(re.search(r"\b(client|patient|feel|felt|report|said she|said he|complain)", question, re.I))
    scored = []
    for (i, spk, s), se, lx in zip(units, sem, lex):
        score = 0.7 * float(se) + 0.3 * lx
        if s.endswith("?"):
            score -= 0.15  # questions don't usually answer questions
        if asks_therapist and not asks_client:
            score += 0.05 if spk == "therapist" else -0.1  # plan/advice questions
        elif asks_client and not asks_therapist:
            score += 0.05 if spk == "client" else 0.0
        scored.append((score, i, spk, s))
    scored.sort(reverse=True)
    best = scored[0][0]
    if best < min_score:
        return ""
    chosen = sorted([x for x in scored[:max_sentences] if x[0] >= best * 0.8], key=lambda x: x[1])

    parts, last = [], None
    for _, _, spk, s in chosen:
        who = {"therapist": "The therapist", "client": "The client"}.get(spk, "")
        if who and spk != last:
            parts.append(f'{who} said: "{s}"')
        else:
            parts.append(f'"{s}"' if who else s)
        last = spk
    return " ".join(parts)
