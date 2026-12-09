"""Checks whether the required Python packages, spaCy models and system tools are installed.

Only uses the standard library, so the Setup page works before anything else is installed.
"""

from __future__ import annotations

import platform
import shutil
import sys
from importlib import metadata, util
from pathlib import Path
from typing import Dict, List

PIP = "python -m pip install"

# (distribution name, purpose, needed from version)
CORE_PACKAGES = [
    ("presidio-analyzer", "Detects personal data (PII)", 1),
    ("spacy", "Language models for names, places, organisations", 1),
    ("fastapi", "Web server", 1),
    ("uvicorn", "Web server runner", 1),
    ("jinja2", "Web page templates", 1),
    ("charset-normalizer", "Detects text file encodings", 1),
    ("lingua-language-detector", "Detects whether a document is English or Dutch", 1),
]
FORMAT_PACKAGES = [
    ("beautifulsoup4", "HTML / XML", 2),
    ("lxml", "HTML / XML (fast parser)", 2),
    ("python-docx", "Word (.docx)", 3),
    ("openpyxl", "Excel (.xlsx)", 3),
    ("python-pptx", "PowerPoint (.pptx)", 3),
    ("pymupdf", "PDF", 4),
]
MODELS = [
    ("en", "English", ["en_core_web_lg", "en_core_web_md", "en_core_web_sm"]),
    ("nl", "Dutch", ["nl_core_news_lg", "nl_core_news_md", "nl_core_news_sm"]),
]
SYSTEM_TOOLS = [
    ("soffice", "LibreOffice — converts old .doc files", 3,
     {"Darwin": "brew install --cask libreoffice", "Linux": "sudo apt install libreoffice",
      "Windows": "winget install TheDocumentFoundation.LibreOffice"},
     ["/Applications/LibreOffice.app/Contents/MacOS/soffice"]),
    ("tesseract", "Tesseract OCR — scanned PDFs", 5,
     {"Darwin": "brew install tesseract tesseract-lang", "Linux": "sudo apt install tesseract-ocr tesseract-ocr-nld",
      "Windows": "winget install UB-Mannheim.TesseractOCR"},
     []),
]


def _version(dist: str):
    try:
        return metadata.version(dist)
    except metadata.PackageNotFoundError:
        return None


def check_python() -> Dict:
    v = sys.version_info
    ok = (3, 10) <= (v.major, v.minor) < (3, 14)
    return {
        "name": "Python", "version": platform.python_version(), "status": "ok" if ok else "missing",
        "purpose": "Presidio supports Python 3.10 – 3.13 (3.12 recommended)",
        "command": "" if ok else "Install Python 3.12 (see Instructions) and recreate the virtual environment",
        "executable": sys.executable,
    }


def check_packages(packages) -> List[Dict]:
    out = []
    for dist, purpose, needed_from in packages:
        version = _version(dist)
        out.append({
            "name": dist, "purpose": purpose, "version": version or "",
            "status": "ok" if version else ("missing" if needed_from == 1 else "later"),
            "needed_from": needed_from, "command": "" if version else f"{PIP} {dist}",
        })
    return out


def check_models() -> List[Dict]:
    out = []
    for code, label, names in MODELS:
        found = next((n for n in names if util.find_spec(n) is not None), None)
        best = names[0]
        if found == best:
            status, note = "ok", "best model installed"
        elif found:
            status, note = "warn", f"works, but lower accuracy than {best}"
        else:
            status, note = "missing", "needed to detect names, places and organisations"
        out.append({
            "name": f"{label} model", "lang": code, "version": found or "", "status": status,
            "purpose": note, "command": "" if status == "ok" else f"python -m spacy download {best}",
        })
    return out


def check_system_tools() -> List[Dict]:
    system = platform.system()
    out = []
    for exe, purpose, needed_from, commands, extra_paths in SYSTEM_TOOLS:
        path = shutil.which(exe) or next((p for p in extra_paths if Path(p).exists()), None)
        out.append({
            "name": exe, "purpose": purpose, "version": path or "", "needed_from": needed_from,
            "status": "ok" if path else "later",
            "command": "" if path else commands.get(system, commands["Linux"]),
        })
    return out


def check_all() -> Dict:
    core = [check_python()] + check_packages(CORE_PACKAGES)
    models = check_models()
    formats = check_packages(FORMAT_PACKAGES)
    tools = check_system_tools()
    missing = [i for i in core + models if i["status"] == "missing"]
    core_ok = all(i["status"] == "ok" for i in core)
    return {
        "core": core, "models": models, "formats": formats, "tools": tools,
        # Ready = all core packages + at least one language model.
        "ready": core_ok and any(m["status"] in ("ok", "warn") for m in models),
        "missing_commands": [i["command"] for i in missing if i["command"]],
        "platform": f"{platform.system()} {platform.machine()}",
    }
