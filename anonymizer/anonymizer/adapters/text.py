"""Plain text formats: .txt, .md. Encoding, BOM and line endings are preserved."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List

from ..config import SEGMENT_SIZE
from .base import Adapter, ExtractedDoc, Replacement, apply_replacements


def read_text(path: Path) -> tuple[str, str]:
    """Return (text, encoding). Bytes are decoded as-is, so line endings stay intact."""
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig"), "utf-8-sig"
    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        pass
    try:
        from charset_normalizer import from_bytes

        best = from_bytes(raw).best()
        if best is not None and best.encoding:
            return raw.decode(best.encoding), best.encoding
    except ImportError:
        pass
    return raw.decode("latin-1"), "latin-1"


def chunk_lines(text: str, size: int = SEGMENT_SIZE) -> List[str]:
    """Split into chunks of about `size` characters at line ends; ''.join(chunks) == text."""
    chunks, current, length = [], [], 0
    for line in text.splitlines(keepends=True):
        if current and length + len(line) > size:
            chunks.append("".join(current))
            current, length = [], 0
        current.append(line)
        length += len(line)
    if current:
        chunks.append("".join(current))
    return chunks


class TextAdapter(Adapter):
    name = "text"
    extensions = (".txt", ".text", ".md", ".markdown")

    def extract(self, path: Path, options: Dict[str, bool] | None = None) -> ExtractedDoc:
        text, encoding = read_text(path)
        return ExtractedDoc(segments=chunk_lines(text), state={"encoding": encoding})

    def write(self, doc: ExtractedDoc, target: Path, replacements: Dict[int, List[Replacement]],
              options: Dict[str, bool]) -> List[str]:
        parts = [apply_replacements(seg, replacements.get(i, [])) for i, seg in enumerate(doc.segments)]
        encoding = doc.state.get("encoding", "utf-8")
        target.parent.mkdir(parents=True, exist_ok=True)
        data = "".join(parts).encode(encoding, errors="replace")
        target.write_bytes(data)
        return [f"encoding {encoding}"]
