"""Shared utility helpers for the Therapy Notes Summarizer.

Exposes the AI integration layer (transcription, summarization, SOAP/BIRP,
entity extraction) and audio pre-processing helpers. This is the single
source of truth for these helpers; the backend API loads `ai_integration`
from here.
"""

from . import ai_integration  # noqa: F401

try:  # audio_processor depends on pydub/ffmpeg which may be absent in some envs
    from . import audio_processor  # noqa: F401
    __all__ = ["ai_integration", "audio_processor"]
except Exception:  # pragma: no cover - optional dependency
    __all__ = ["ai_integration"]
