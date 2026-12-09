"""Registry of format adapters. Add new formats here."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Optional

from .base import Adapter
from .text import TextAdapter

ADAPTERS = [TextAdapter()]

# Formats on the roadmap: shown in the log when such a file is skipped.
PLANNED = {
    ".csv": "version 2", ".tsv": "version 2", ".html": "version 2", ".htm": "version 2",
    ".xml": "version 2", ".json": "version 2",
    ".docx": "version 3", ".doc": "version 3", ".xlsx": "version 3", ".pptx": "version 3",
    ".pdf": "version 4",
}

_BY_EXT: Dict[str, Adapter] = {ext: a for a in ADAPTERS for ext in a.extensions}


def adapter_for(path: Path) -> Optional[Adapter]:
    return _BY_EXT.get(path.suffix.lower())


def supported_extensions() -> list:
    return sorted(_BY_EXT)
