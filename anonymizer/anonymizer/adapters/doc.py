"""Legacy Word .doc: converted to .docx with LibreOffice (headless), then handled as .docx.
The anonymized copy is written as anonym_<name>.docx."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Dict, Optional

from ..config import OUTPUT_PREFIX
from .base import ExtractedDoc
from .docx import DocxAdapter

SOFFICE_PATHS = [
    "/Applications/LibreOffice.app/Contents/MacOS/soffice",
    r"C:\Program Files\LibreOffice\program\soffice.exe",
    r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
]


def find_soffice() -> Optional[str]:
    found = shutil.which("soffice") or shutil.which("libreoffice")
    return found or next((p for p in SOFFICE_PATHS if Path(p).exists()), None)


def convert_to_docx(path: Path, outdir: Path, timeout: int = 180) -> Path:
    soffice = find_soffice()
    if not soffice:
        raise RuntimeError("LibreOffice is needed for .doc files (see Setup check)")
    profile = Path(tempfile.mkdtemp(prefix="anon-lo-profile-"))
    try:
        # A private profile lets this run even while LibreOffice is open on the desktop.
        cmd = [soffice, f"-env:UserInstallation={profile.as_uri()}", "--headless", "--norestore",
               "--convert-to", "docx:MS Word 2007 XML", "--outdir", str(outdir), str(path)]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        out = outdir / (path.stem + ".docx")
        if not out.exists():
            raise RuntimeError(f"LibreOffice could not convert the file: {(result.stderr or result.stdout).strip()[:200]}")
        return out
    finally:
        shutil.rmtree(profile, ignore_errors=True)


class DocAdapter(DocxAdapter):
    name = "doc"
    extensions = (".doc",)

    def output_name(self, path: Path) -> str:
        return OUTPUT_PREFIX + path.stem + ".docx"

    def extract(self, path: Path, options: Dict[str, bool] | None = None) -> ExtractedDoc:
        tmp = Path(tempfile.mkdtemp(prefix="anon-doc-"))
        try:
            converted = convert_to_docx(path, tmp)
            doc = super().extract(converted, options)   # the package is read fully into memory
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        doc.notes.insert(0, "converted .doc → .docx with LibreOffice")
        return doc
