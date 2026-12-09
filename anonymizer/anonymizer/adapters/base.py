"""Format adapter interface.

Every file format implements the same three steps, so the review and replacement
logic never needs to know about the format:

    extract(path)            -> ExtractedDoc   (text split into segments)
    write(doc, target, reps)  -> notes          (apply replacements, save)
    output_name(path)        -> file name in the target folder

A *segment* is a piece of text the adapter can map back into the file
(a chunk of a text file, a paragraph or table cell in Word, a cell in Excel, …).
Replacement offsets are relative to the segment.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List

from ..config import OUTPUT_PREFIX


@dataclass
class Replacement:
    start: int
    end: int
    text: str


@dataclass
class ExtractedDoc:
    segments: List[str]
    state: Dict[str, Any] = field(default_factory=dict)  # adapter-private (encoding, handles, …)


class Adapter(ABC):
    name: str = "base"
    extensions: tuple = ()

    def output_name(self, path: Path) -> str:
        return OUTPUT_PREFIX + path.name

    @abstractmethod
    def extract(self, path: Path) -> ExtractedDoc: ...

    @abstractmethod
    def write(
        self,
        doc: ExtractedDoc,
        target: Path,
        replacements: Dict[int, List[Replacement]],
        options: Dict[str, bool],
    ) -> List[str]:
        """Write the anonymized file. Returns notes for the log (no sensitive values)."""


def apply_replacements(text: str, reps: List[Replacement]) -> str:
    """Replace spans (relative to text); spans must not overlap."""
    out = text
    last_start = len(text) + 1
    for r in sorted(reps, key=lambda r: r.start, reverse=True):
        if r.end > last_start:
            raise ValueError("Overlapping replacements")
        out = out[: r.start] + r.text + out[r.end:]
        last_start = r.start
    return out
