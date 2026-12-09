"""Registry of format adapters. Add new formats here."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Optional

from .base import Adapter
from .text import TextAdapter

ADAPTERS = [TextAdapter()]

# Word needs lxml; the app still starts (text formats only) if it is missing.
try:
    from .doc import DocAdapter
    from .docx import DocxAdapter

    ADAPTERS += [DocxAdapter(), DocAdapter()]
except ImportError:  # pragma: no cover
    pass

# PDF needs PyMuPDF.
try:
    from .pdf import PdfAdapter

    ADAPTERS.append(PdfAdapter())
except ImportError:  # pragma: no cover
    pass

# Formats on the roadmap: shown in the log when such a file is skipped.
PLANNED = {
    ".pdf": "install pymupdf",
    ".xlsx": "version 4", ".pptx": "version 4",
    ".csv": "version 5", ".tsv": "version 5", ".html": "version 5", ".htm": "version 5",
    ".xml": "version 5", ".json": "version 5",
}

_BY_EXT: Dict[str, Adapter] = {ext: a for a in ADAPTERS for ext in a.extensions}


def adapter_for(path: Path) -> Optional[Adapter]:
    return _BY_EXT.get(path.suffix.lower())


def supported_extensions() -> list:
    return sorted(_BY_EXT)
