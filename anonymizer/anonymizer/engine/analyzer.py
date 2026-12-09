"""Builds one shared Presidio AnalyzerEngine for all installed languages (EN/NL)."""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from typing import Dict, List, Optional

from ..config import MODEL_CANDIDATES

_lock = threading.Lock()
_engine = None
_models: Dict[str, str] = {}

# Recognizers based on a language model; on overlap, pattern recognizers win over these.
NER_RECOGNIZERS = {"SpacyRecognizer", "TransformersRecognizer", "StanzaRecognizer", "GLiNERRecognizer"}


def find_model(lang: str) -> Optional[str]:
    """Best installed spaCy model for a language, or None."""
    try:
        import spacy.util
    except ImportError:
        return None
    for name in MODEL_CANDIDATES.get(lang, []):
        if spacy.util.is_package(name):
            return name
    return None


def installed_models() -> Dict[str, Optional[str]]:
    return {lang: find_model(lang) for lang in MODEL_CANDIDATES}


def _keep_offline() -> None:
    """Presidio's e-mail recognizer uses tldextract, which downloads the public suffix
    list on first use. Use the copy bundled with the package so the app stays offline."""
    try:
        import tldextract
        import tldextract.tldextract as tld

        tld.TLD_EXTRACTOR = tldextract.TLDExtract(suffix_list_urls=())
    except Exception:  # pragma: no cover - optional dependency details
        pass
    for name in ("presidio-analyzer", "tldextract"):
        logging.getLogger(name).setLevel(logging.ERROR)


def get_analyzer():
    """Return (AnalyzerEngine, {lang: model}); built once, reused by all runs."""
    global _engine, _models
    with _lock:
        if _engine is not None:
            return _engine, _models

        _keep_offline()
        from presidio_analyzer import AnalyzerEngine, RecognizerRegistry
        from presidio_analyzer.nlp_engine import NlpEngineProvider
        from presidio_analyzer.predefined_recognizers import PhoneRecognizer

        from .recognizers_nl import dutch_recognizers

        models = {lang: m for lang, m in installed_models().items() if m}
        if not models:
            raise RuntimeError(
                "No spaCy language model is installed. See the Setup check page, e.g. "
                "python -m spacy download en_core_web_lg"
            )
        langs = list(models)
        nlp_engine = NlpEngineProvider(
            nlp_configuration={
                "nlp_engine_name": "spacy",
                "models": [{"lang_code": lang, "model_name": m} for lang, m in models.items()],
            }
        ).create_engine()

        registry = RecognizerRegistry(supported_languages=langs)
        registry.load_predefined_recognizers(nlp_engine=nlp_engine, languages=langs)
        regions = tuple(PhoneRecognizer.DEFAULT_SUPPORTED_REGIONS) + ("NL", "BE")
        for lang in langs:
            # Replace the phone recognizer by one that also knows Dutch/Belgian numbers.
            registry.remove_recognizer("PhoneRecognizer", language=lang)
            registry.add_recognizer(PhoneRecognizer(supported_language=lang, supported_regions=regions))
            for rec in dutch_recognizers(lang):
                registry.add_recognizer(rec)

        _engine = AnalyzerEngine(nlp_engine=nlp_engine, registry=registry, supported_languages=langs)
        _models = models
        return _engine, _models


@dataclass
class Candidate:
    start: int
    end: int
    entity_type: str
    score: float
    ner: bool  # found by the language model (vs. a pattern/checksum)


def analyze_text(text: str, language: str, entities: List[str], threshold: float) -> List[Candidate]:
    engine, _ = get_analyzer()
    results = engine.analyze(text=text, language=language, entities=entities or None, score_threshold=threshold)
    out = []
    for r in results:
        meta = r.recognition_metadata or {}
        out.append(
            Candidate(
                start=r.start,
                end=r.end,
                entity_type=r.entity_type,
                score=float(r.score),
                ner=meta.get("recognizer_name") in NER_RECOGNIZERS,
            )
        )
    return resolve_overlaps(trim(out, text))


def trim(cands: List[Candidate], text: str) -> List[Candidate]:
    """Strip surrounding whitespace/punctuation that NER sometimes includes."""
    out = []
    for c in cands:
        s, e = c.start, c.end
        while s < e and (text[s].isspace() or text[s] in "\"'([{«“‘"):
            s += 1
        while e > s and (text[e - 1].isspace() or text[e - 1] in "\"')]},.;:»”’"):
            e -= 1
        if e > s and any(ch.isalnum() for ch in text[s:e]):
            c.start, c.end = s, e
            out.append(c)
    return out


def resolve_overlaps(cands: List[Candidate]) -> List[Candidate]:
    """Keep one candidate per text span: patterns before NER, then higher score, then longer."""
    ranked = sorted(cands, key=lambda c: (c.ner, -c.score, -(c.end - c.start), c.start))
    chosen: List[Candidate] = []
    for c in ranked:
        if all(c.end <= k.start or c.start >= k.end for k in chosen):
            chosen.append(c)
    return sorted(chosen, key=lambda c: c.start)
