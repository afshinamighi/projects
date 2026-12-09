"""Per-document language detection (English / Dutch)."""

from __future__ import annotations

from functools import lru_cache
from typing import Sequence


@lru_cache(maxsize=8)
def _detector(langs: tuple):
    from lingua import Language, LanguageDetectorBuilder

    mapping = {"en": Language.ENGLISH, "nl": Language.DUTCH}
    return LanguageDetectorBuilder.from_languages(*[mapping[l] for l in langs]).build()


def detect_language(text: str, candidates: Sequence[str]) -> str:
    """Pick one of the candidate language codes for this text (first candidate as fallback)."""
    candidates = [c for c in candidates if c in ("en", "nl")]
    if not candidates:
        raise ValueError("No supported language selected")
    if len(candidates) == 1 or not text.strip():
        return candidates[0]
    try:
        detected = _detector(tuple(sorted(candidates))).detect_language_of(text[:5000])
    except ImportError:
        return candidates[0]
    if detected is None:
        return candidates[0]
    code = detected.iso_code_639_1.name.lower()
    return code if code in candidates else candidates[0]
