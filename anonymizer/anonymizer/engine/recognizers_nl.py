"""Dutch-specific Presidio recognizers.

Presidio's built-in number recognizers are mostly US/UK oriented, so the Dutch
identifiers below are added for both the English and the Dutch analyzer.
"""

from __future__ import annotations

from typing import List, Optional

from presidio_analyzer import Pattern, PatternRecognizer


def bsn_is_valid(text: str) -> bool:
    """11-proef (elfproef) for a 9-digit BSN: 9a+8b+…+2h-1i must be divisible by 11."""
    digits = [int(c) for c in text if c.isdigit()]
    if len(digits) != 9 or all(d == 0 for d in digits):
        return False
    total = sum(w * d for w, d in zip(range(9, 1, -1), digits[:8])) - digits[8]
    return total % 11 == 0


class NlBsnRecognizer(PatternRecognizer):
    PATTERNS = [
        Pattern("BSN 9 digits", r"\b\d{9}\b", 0.5),
        Pattern("BSN grouped", r"\b\d{3}[ .]\d{3}[ .]\d{3}\b|\b\d{4}\.\d{2}\.\d{3}\b", 0.5),
    ]
    CONTEXT = ["bsn", "burgerservicenummer", "sofinummer", "sofi", "persoonsnummer", "citizen service number"]

    def __init__(self, supported_language: str = "nl"):
        super().__init__(
            supported_entity="NL_BSN",
            patterns=self.PATTERNS,
            context=self.CONTEXT,
            supported_language=supported_language,
            name="NlBsnRecognizer",
        )

    def validate_result(self, pattern_text: str) -> Optional[bool]:
        # None keeps the pattern score (raised by context words); False drops the match.
        return None if bsn_is_valid(pattern_text) else False


class NlPostcodeRecognizer(PatternRecognizer):
    # 1234 AB — letter combinations SA, SD and SS are not issued.
    PATTERNS = [Pattern("NL postcode", r"\b[1-9][0-9]{3} ?(?!SA|SD|SS)[A-Z]{2}\b", 0.4)]
    CONTEXT = ["postcode", "adres", "woonplaats", "address", "zip"]

    def __init__(self, supported_language: str = "nl"):
        super().__init__(
            supported_entity="NL_POSTCODE",
            patterns=self.PATTERNS,
            context=self.CONTEXT,
            supported_language=supported_language,
            name="NlPostcodeRecognizer",
        )


class NlKvkRecognizer(PatternRecognizer):
    # An 8-digit number is too generic on its own: very low base score, so it only
    # passes the threshold when a context word (e.g. "KvK") is nearby.
    PATTERNS = [Pattern("KvK 8 digits", r"\b\d{8}\b", 0.05)]
    CONTEXT = ["kvk", "kvk-nummer", "kamer", "koophandel", "handelsregister", "chamber", "commerce"]

    def __init__(self, supported_language: str = "nl"):
        super().__init__(
            supported_entity="NL_KVK",
            patterns=self.PATTERNS,
            context=self.CONTEXT,
            supported_language=supported_language,
            name="NlKvkRecognizer",
        )


_PLATE_SIDECODES = [
    r"[A-Z]{2}-\d{2}-\d{2}", r"\d{2}-\d{2}-[A-Z]{2}", r"\d{2}-[A-Z]{2}-\d{2}",
    r"[A-Z]{2}-\d{2}-[A-Z]{2}", r"[A-Z]{2}-[A-Z]{2}-\d{2}", r"\d{2}-[A-Z]{2}-[A-Z]{2}",
    r"\d{2}-[A-Z]{3}-\d", r"\d-[A-Z]{3}-\d{2}", r"[A-Z]{2}-\d{3}-[A-Z]", r"[A-Z]-\d{3}-[A-Z]{2}",
    r"[A-Z]{3}-\d{2}-[A-Z]", r"[A-Z]-\d{2}-[A-Z]{3}", r"\d-[A-Z]{2}-\d{3}", r"\d{3}-[A-Z]{2}-\d",
]


class NlLicensePlateRecognizer(PatternRecognizer):
    PATTERNS = [Pattern("NL license plate", r"\b(?:" + "|".join(_PLATE_SIDECODES) + r")\b", 0.4)]
    CONTEXT = ["kenteken", "nummerplaat", "auto", "voertuig", "license", "plate", "vehicle", "car"]

    def __init__(self, supported_language: str = "nl"):
        super().__init__(
            supported_entity="NL_LICENSE_PLATE",
            patterns=self.PATTERNS,
            context=self.CONTEXT,
            supported_language=supported_language,
            name="NlLicensePlateRecognizer",
        )


def dutch_recognizers(language: str) -> List[PatternRecognizer]:
    return [
        NlBsnRecognizer(language),
        NlPostcodeRecognizer(language),
        NlKvkRecognizer(language),
        NlLicensePlateRecognizer(language),
    ]
