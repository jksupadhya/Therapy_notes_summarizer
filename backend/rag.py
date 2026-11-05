"""
RAG (Retrieval-Augmented Generation) module for QnA over therapy session transcripts.

Features:
- Split transcripts into chunks with overlap
- Embed chunks using Azure OpenAI embeddings
- Store in ChromaDB with persistent storage
- Retrieve top-K relevant chunks with confidence scores
- Provide guardrails to prevent hallucinations and PII leakage
"""

import os
import json
import uuid
# tiktoken is optional: try to import, but allow running without it.
try:
    import tiktoken  # type: ignore
except Exception:
    tiktoken = None

# chromadb is optional: try to import, but allow running without it (useful for linting/test environments)
try:
    import chromadb  # type: ignore
except Exception:
    chromadb = None

from datetime import datetime
from typing import List, Dict, Tuple, Optional
import logging
import requests

# Safe import of Settings from chromadb; provide a lightweight fallback if chromadb is not available
try:
    import importlib
    _chroma_config = importlib.import_module("chromadb.config")
    Settings = getattr(_chroma_config, "Settings")
except Exception:
    class Settings:
        def __init__(self, **kwargs):
            for k, v in kwargs.items():
                setattr(self, k, v)

# Initialize ChromaDB client with persistent storage
CHROMADB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "chromadb")
os.makedirs(CHROMADB_PATH, exist_ok=True)

# Logging setup for RAG operations (write to logs/rag.log)
LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "logs")
os.makedirs(LOG_DIR, exist_ok=True)
_log_path = os.path.join(LOG_DIR, "rag.log")
log = logging.getLogger("backend.rag")
if not log.handlers:
    fh = logging.FileHandler(_log_path)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    fh.setFormatter(fmt)
    log.addHandler(fh)
log.setLevel(os.getenv("RAG_LOG_LEVEL", "INFO"))

# ChromaDB client with persistent storage
chroma_client = None
if chromadb is not None:
    try:
        if hasattr(chromadb, "PersistentClient"):
            chroma_client = chromadb.PersistentClient(path=CHROMADB_PATH)
        else:
            chroma_settings = Settings(
                chroma_db_impl="duckdb+parquet",
                persist_directory=CHROMADB_PATH,
                anonymized_telemetry=False,
            )
            chroma_client = chromadb.Client(chroma_settings)
    except Exception:
        try:
            chroma_client = chromadb.Client()
        except Exception:
            chroma_client = None

if chroma_client is None:
    # Provide a lightweight in-memory fallback so ingestion and queries still work

        # Provide a lightweight in-memory fallback so ingestion and queries still work
        class InMemoryCollection:
            def __init__(self):
                self.docs = []
                self.ids = []
                self.metadatas = []

            def add(self, ids, documents, metadatas=None):
                for _id, doc, md in zip(ids, documents, metadatas or [{}]*len(documents)):
                    self.ids.append(_id)
                    self.docs.append(doc)
                    self.metadatas.append(md)

            def query(self, query_texts, n_results=5, where=None, include=None):
                q = query_texts[0].lower()
                q_words = set([w for w in q.split() if len(w) > 2])
                scored = []
                for doc, md in zip(self.docs, self.metadatas):
                    if where and md.get('transcript_id') != where.get('transcript_id'):
                        continue
                    doc_words = set([w for w in doc.lower().split() if len(w) > 2])
                    inter = q_words.intersection(doc_words)
                    # similarity heuristic
                    sim = len(inter) / max(1, len(q_words.union(doc_words)))
                    # emulate distances list (smaller is better)
                    distance = max(0.0, 1.0 - sim)
                    scored.append((doc, distance, md))
                # sort by distance ascending
                scored.sort(key=lambda x: x[1])
                top = scored[:n_results]
                documents = [[s[0] for s in top]]
                distances = [[s[1] for s in top]]
                metadatas = [[s[2] for s in top]]
                return {"documents": documents, "distances": distances, "metadatas": metadatas}

            def delete(self, where=None):
                new_docs = []
                new_ids = []
                new_mds = []
                for _id, doc, md in zip(self.ids, self.docs, self.metadatas):
                    if where and md.get('transcript_id') == where.get('transcript_id'):
                        continue
                    new_ids.append(_id)
                    new_docs.append(doc)
                    new_mds.append(md)
                self.ids, self.docs, self.metadatas = new_ids, new_docs, new_mds

            def get(self, include=None):
                return {"metadatas": self.metadatas}

        class InMemoryClient:
            def __init__(self):
                self._collections = {}

            def get_or_create_collection(self, name, metadata=None):
                if name not in self._collections:
                    self._collections[name] = InMemoryCollection()
                return self._collections[name]

        chroma_client = InMemoryClient()

# Collection name for therapy transcripts
COLLECTION_NAME = "therapy_transcripts"

# Chunking parameters
# Default chunk/token settings (can be overridden via environment variables)
CHUNK_SIZE_TOKENS = int(os.getenv("CHUNK_SIZE_TOKENS", "512"))
CHUNK_OVERLAP_TOKENS = int(os.getenv("CHUNK_OVERLAP_TOKENS", "64"))

# Confidence threshold used to flag low-confidence retrievals (0.0 - 1.0)
CONFIDENCE_THRESHOLD = float(os.getenv("CONFIDENCE_THRESHOLD", "0.6"))

# Encoding for token counting (use tiktoken if available, otherwise provide a simple fallback)
if tiktoken is not None:
    try:
        encoding = tiktoken.encoding_for_model("gpt-3.5-turbo")
    except Exception:
        encoding = tiktoken.get_encoding("cl100k_base")
else:
    # Simple fallback encoding object with encode/decode methods
    class _SimpleEncoding:
        def encode(self, text: str):
            # naive whitespace tokenizer as fallback
            return text.split()
        def decode(self, tokens):
            # join tokens back into string
            return " ".join(tokens)
    encoding = _SimpleEncoding()


def get_collection():
    """Get or create ChromaDB collection for therapy transcripts."""
    if chroma_client is None:
        raise RuntimeError("ChromaDB client not initialized.")
    try:
        collection = chroma_client.get_or_create_collection(
            name=COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"}
        )
        return collection
    except Exception as e:
        print(f"Error getting ChromaDB collection: {e}")
        raise


def count_tokens(text: str) -> int:
    """Count tokens in text using tiktoken."""
    try:
        tokens = encoding.encode(text)
        return len(tokens)
    except Exception:
        # Fallback: rough estimate (1 token ≈ 4 chars)
        return len(text) // 4


def split_into_chunks(text: str, chunk_size: int = CHUNK_SIZE_TOKENS, overlap: int = CHUNK_OVERLAP_TOKENS) -> List[str]:
    """
    Split text into overlapping chunks by token count.
    
    Args:
        text: Input text to split
        chunk_size: Target chunk size in tokens
        overlap: Overlap in tokens between chunks
        
    Returns:
        List of text chunks
    """
    try:
        tokens = encoding.encode(text)
    except Exception:
        # Fallback: split by character count
        tokens = text.split()
    
    chunks = []
    stride = chunk_size - overlap
    
    for i in range(0, len(tokens), stride):
        chunk_tokens = tokens[i : i + chunk_size]
        try:
            chunk_text = encoding.decode(chunk_tokens)
        except Exception:
            # Fallback: rejoin words
            chunk_text = " ".join(chunk_tokens)
        
        if chunk_text.strip():
            chunks.append(chunk_text)
    # Log chunking information for monitoring
    try:
        num_tokens = len(tokens)
    except Exception:
        num_tokens = None
    log.info(f"split_into_chunks: num_tokens={num_tokens} chunk_size={chunk_size} overlap={overlap} produced_chunks={len(chunks)}")
    if log.isEnabledFor(logging.DEBUG):
        for idx, ch in enumerate(chunks[:10]):
            try:
                tcount = count_tokens(ch)
            except Exception:
                tcount = None
            log.debug(f"chunk[{idx}] tokens={tcount} len_chars={len(ch)} preview={ch[:140]!r}")

    return chunks


def embed_and_store_transcript(transcript_text: str, transcript_id: Optional[str] = None) -> str:
    """
    Embed transcript chunks and store in ChromaDB.
    
    Args:
        transcript_text: Full therapy session transcript
        transcript_id: Optional ID; if None, a UUID is generated
        
    Returns:
        transcript_id used for storing (for later retrieval)
    """
    if chroma_client is None:
        log.warning("ChromaDB client not available; RAG will not work.")
        return None
    
    if not transcript_id:
        transcript_id = str(uuid.uuid4())
    
    try:
        collection = get_collection()

        # Split into chunks
        log.info(f"embed_and_store_transcript: starting embed for transcript_id={transcript_id}")
        chunks = split_into_chunks(transcript_text)
        if not chunks:
            log.warning("No chunks generated from transcript.")
            return transcript_id
        
        # Prepare documents, embeddings, metadatas, and IDs
        chunk_ids = []
        chunk_documents = []
        chunk_metadatas = []
        
        for idx, chunk in enumerate(chunks):
            chunk_id = f"{transcript_id}_chunk_{idx}"
            chunk_ids.append(chunk_id)
            chunk_documents.append(chunk)
            chunk_metadatas.append({
                "transcript_id": transcript_id,
                "chunk_index": idx,
                "created_at": datetime.utcnow().isoformat(),
                "total_chunks": len(chunks),
            })
        
        # Add to collection (ChromaDB may handle embeddings internally depending on configuration)
        collection.add(
            ids=chunk_ids,
            documents=chunk_documents,
            metadatas=chunk_metadatas,
        )

        log.info(f"Stored {len(chunks)} chunks for transcript {transcript_id} (first_chunk_id={chunk_ids[0] if chunk_ids else None})")
        if log.isEnabledFor(logging.DEBUG):
            log.debug(json.dumps({"transcript_id": transcript_id, "chunk_ids_sample": chunk_ids[:10], "total_chunks": len(chunks)}))
        
        # Flush handlers so external tailing tools see content quickly
        for h in log.handlers:
            try:
                h.flush()
            except Exception:
                pass
        return transcript_id
    
    except Exception as e:
        print(f"Error embedding and storing transcript: {e}")
        raise


def query_chromadb(question: str, transcript_id: str, top_k: int = 5) -> List[Tuple[str, float]]:
    """
    Query ChromaDB for chunks relevant to the question.
    
    Args:
        question: User's question
        transcript_id: ID of transcript to search within
        top_k: Number of top results to return
        
    Returns:
        List of (chunk_text, confidence_score) tuples, sorted by confidence descending
    """
    if chroma_client is None:
        log.warning("ChromaDB not available for query.")
        return []
    
    try:
        collection = get_collection()

        log.info(f"query_chromadb: question={question!r} transcript_id={transcript_id} top_k={top_k}")
        # Query with where filter to only get chunks from this transcript
        results = collection.query(
            query_texts=[question],
            n_results=top_k,
            where={"transcript_id": transcript_id},
            include=["documents", "distances", "metadatas"]
        )
        
        if not results or not results["documents"] or not results["documents"][0]:
            log.info(f"No relevant chunks found for question: {question}")
            return []
        
        # Convert distances to confidence scores (ChromaDB uses cosine distance, so closer = lower distance)
        # Normalize: distance 0 -> confidence 1.0, distance 2 -> confidence 0.0
        retrieved_chunks = []
        for doc, distance in zip(results["documents"][0], results["distances"][0]):
            confidence = max(0.0, 1.0 - distance)  # Convert distance to similarity (naive mapping)
            retrieved_chunks.append((doc, confidence))
        
        # Log retrieved distances and confidences (debug level)
        if log.isEnabledFor(logging.DEBUG):
            pairs = []
            for i, (doc, dist) in enumerate(zip(results["documents"][0], results["distances"][0])):
                pairs.append({"index": i, "distance": float(dist), "confidence": max(0.0, 1.0 - float(dist)), "snippet": doc[:120]})
            log.debug(json.dumps({"question": question, "transcript_id": transcript_id, "results": pairs}, ensure_ascii=False))

        return retrieved_chunks
    
    except Exception as e:
        print(f"Error querying ChromaDB: {e}")
        return []


def build_context_prompt(chunks_with_scores: List[Tuple[str, float]]) -> Tuple[str, List[Dict]]:
    """
    Build a context prompt from retrieved chunks and extract source info.
    
    Args:
        chunks_with_scores: List of (chunk_text, confidence_score) tuples
        
    Returns:
        Tuple of (context_prompt_text, sources_list)
    """
    sources = []
    context_parts = []
    
    for idx, (chunk, confidence) in enumerate(chunks_with_scores):
        context_parts.append(f"[Source {idx + 1}] {chunk}")
        sources.append({
            "chunk": chunk[:500] + "..." if len(chunk) > 500 else chunk,  # Truncate for display
            "confidence": round(confidence, 3),
            "index": idx + 1
        })
    
    context_prompt = "\n\n".join(context_parts)
    return context_prompt, sources


def rerank_chunks(question: str, chunks_with_scores: List[Tuple[str, float]]) -> List[Tuple[str, float]]:
    """Lightweight reranker that adjusts confidence based on lexical overlap with the question.

    This function is designed to be fast and dependency-free: it computes a small lexical
    overlap score and blends it with the original confidence returned from the vector store.

    The output is a newly sorted list of (chunk_text, adjusted_confidence) sorted by
    adjusted_confidence descending.
    """
    if not chunks_with_scores:
        return []

    q_words = set([w for w in (question or '').lower().split() if len(w) > 2])

    reranked = []
    for chunk, orig_conf in chunks_with_scores:
        chunk_words = set([w for w in chunk.lower().split() if len(w) > 2])
        # lexical overlap ratio
        overlap = 0.0
        if q_words:
            overlap = len(q_words.intersection(chunk_words)) / max(1, len(q_words.union(chunk_words)))

        # Blend original confidence (weight 0.7) and overlap (weight 0.3)
        adjusted = float(orig_conf) * 0.7 + float(overlap) * 0.3

        # Slight boost for short chunks (prefer concise, high-density snippets)
        try:
            token_count = count_tokens(chunk)
            if token_count < 60:
                adjusted += 0.03
        except Exception:
            pass

        # Clamp between 0 and 1
        adjusted = max(0.0, min(1.0, adjusted))
        reranked.append((chunk, adjusted))

    # Sort by adjusted confidence descending
    reranked.sort(key=lambda x: x[1], reverse=True)
    return reranked
def apply_guardrails(question: str, answer: str) -> Tuple[str, List[str]]:
    """Apply lightweight guardrails to an LLM-generated answer.

    Returns the (possibly unchanged) answer and a list of warnings describing
    potential problems (PII, low confidence, or requests for medical advice).
    """

    warnings: List[str] = []
    modified_answer = answer

    # Guardrail 1: Detect potential PII requests
    pii_keywords = ["phone", "address", "ssn", "social security", "credit card", "bank account", "password"]
    if any(keyword in (question or '').lower() for keyword in pii_keywords):
        warnings.append("⚠️ Question may request PII. Ensure answer doesn't contain sensitive personal information.")

    # Guardrail 2: Low-information/hallucination indicators in the LLM answer
    low_info_indicators = ["i don't have information", "not mentioned", "i could not find", "no relevant"]
    if any(ind in (answer or '').lower() for ind in low_info_indicators):
        warnings.append("ℹ️ Answer indicates limited information; rely on the provided session context.")

    # Guardrail 3: Medical advice safety note
    medical_keywords = ["diagnose", "prescribe", "treatment", "medication"]
    if any(keyword in (question or '').lower() for keyword in medical_keywords):
        warnings.append("⚠️ Medical advice: This is AI-assisted analysis, not medical advice. Consult a healthcare provider.")

    return modified_answer, warnings


def clear_transcript_embeddings(transcript_id: str) -> bool:
    """Clear all embeddings for a specific transcript from ChromaDB."""
    if chroma_client is None:
        return False
    try:
        collection = get_collection()
        collection.delete(where={"transcript_id": transcript_id})
        log.info(f"Cleared embeddings for transcript {transcript_id}")
        return True
    except Exception as e:
        log.exception(f"Error clearing embeddings: {e}")
        return False


def list_stored_transcripts() -> List[str]:
    """List all transcript IDs currently stored in ChromaDB."""
    if chroma_client is None:
        return []
    try:
        collection = get_collection()
        all_data = collection.get(include=["metadatas"]) or {}
        metadatas = all_data.get("metadatas") if isinstance(all_data.get("metadatas"), list) else all_data
        if not metadatas:
            return []
        transcript_ids = list({m.get("transcript_id") for m in metadatas if isinstance(m, dict) and m.get("transcript_id")})
        return transcript_ids
    except Exception as e:
        log.exception(f"Error listing transcripts: {e}")
        return []


def strip_timestamps_and_labels(text: str) -> str:
    """Remove common timestamp patterns and speaker labels from a text snippet.

    This tries a few heuristics: remove [hh:mm:ss] or [mm:ss] style stamps, remove
    leading 'Therapist:' or 'Client:' labels, and collapse extra whitespace.
    """
    if not text:
        return text
    import re

    # Remove bracketed timestamps like [00:00:06] or [0:00:06]
    text = re.sub(r"\[\d{1,2}:\d{2}:?\d{0,2}\]", "", text)

    # Remove leading speaker labels (Therapist:, Client:, Dr., etc.)
    text = re.sub(r"^(Therapist|Client|Dr\.?|Therapist:)[:\s-]*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"^(Therapist|Client|Dr)\b[:\s-]*", "", text, flags=re.IGNORECASE)

    # Remove inline speaker prefixes like 'Therapist: ...' within text
    text = re.sub(r"\b(Therapist|Client|Dr\.|Dr)\s*:\s*", "", text)

    # Collapse multiple spaces/newlines
    text = re.sub(r"\s+", " ", text).strip()
    return text


def stitch_paragraph_from_sources(sources: List[Dict], max_sentences: int = 6) -> str:
    """Create a single-paragraph summary by joining the top sources.

    - Strips timestamps and labels from each source chunk
    - Picks the first N high-confidence sources and joins them into a coherent paragraph
    - Attempts to truncate cleanly at sentence boundaries
    """
    if not sources:
        return ""

    cleaned = []
    for s in sources:
        chunk = s.get('chunk', '')
        text = strip_timestamps_and_labels(chunk)
        if text:
            cleaned.append(text)
        if len(cleaned) >= max_sentences:
            break

    # Join with spaces and attempt to keep it to one paragraph
    paragraph = ' '.join(cleaned)

    # Optionally truncate to a reasonable length
    if len(paragraph) > 1200:
        paragraph = paragraph[:1200].rsplit('.', 1)[0] + '.'

    return paragraph

