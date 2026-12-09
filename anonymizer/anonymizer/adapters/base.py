"""Format adapter interface.

Every file format implements the same three steps, so the review and replacement
logic never needs to know about the format:

    extract(path, options)   -> ExtractedDoc   (text split into segments; hidden data cleaned)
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


class SkipFile(Exception):
    """Raised by extract() when a file cannot be processed but is not an error
    (e.g. a password-protected PDF). The message is shown in the log."""


@dataclass
class Replacement:
    start: int
    end: int
    text: str


@dataclass
class ExtractedDoc:
    segments: List[str]
    state: Dict[str, Any] = field(default_factory=dict)  # adapter-private (encoding, handles, …)
    labels: List[str] = field(default_factory=list)      # where each segment is ("header", "footnote", …)
    notes: List[str] = field(default_factory=list)       # for the log; "WARNING …" lines are shown as warnings
    hints: List[str] = field(default_factory=list)       # names from metadata (authors) to look for in the text

    def label(self, idx: int) -> str:
        return self.labels[idx] if idx < len(self.labels) else ""


class Adapter(ABC):
    name: str = "base"
    extensions: tuple = ()

    def output_name(self, path: Path) -> str:
        return OUTPUT_PREFIX + path.name

    @abstractmethod
    def extract(self, path: Path, options: Dict[str, bool] | None = None) -> ExtractedDoc:
        """Read the file. `options` are the run's hidden-data options (missing key = on)."""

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
