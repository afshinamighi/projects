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
CURRENT_VERSION = 3   # components needed up to this app version are required

# (distribution name, purpose, needed from version)
CORE_PACKAGES = [
    ("presidio-analyzer", "Detects personal data (PII)", 1),
    ("spacy", "Language models for names, places, organisations", 1),
    ("fastapi", "Web server", 1),
    ("uvicorn", "Web server runner", 1),
    ("jinja2", "Web page templates", 1),
    ("charset-normalizer", "Detects text file encodings", 1),
    ("lingua-language-detector", "Detects whether a document is English or Dutch", 1),
    ("lxml", "Reads and writes Word files (.docx/.doc)", 2),
    ("pymupdf", "Reads and redacts PDF files", 3),
]
FORMAT_PACKAGES = [
    ("openpyxl", "Excel (.xlsx)", 4),
    ("python-pptx", "PowerPoint (.pptx)", 4),
    ("beautifulsoup4", "HTML / XML", 5),
]
MODELS = [
    ("en", "English", ["en_core_web_lg", "en_core_web_md", "en_core_web_sm"]),
    ("nl", "Dutch", ["nl_core_news_lg", "nl_core_news_md", "nl_core_news_sm"]),
]
SYSTEM_TOOLS = [
    ("soffice", "LibreOffice — only needed for old .doc files", 2,
     {"Darwin": "brew install --cask libreoffice", "Linux": "sudo apt install libreoffice",
      "Windows": "winget install TheDocumentFoundation.LibreOffice"},
     ["/Applications/LibreOffice.app/Contents/MacOS/soffice"]),
    ("tesseract", "Tesseract OCR — scanned PDFs", 6,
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
            "status": "ok" if version else ("missing" if needed_from <= CURRENT_VERSION else "later"),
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
            "status": "ok" if path else ("optional" if needed_from <= CURRENT_VERSION else "later"),
            "command": "" if path else commands.get(system, commands["Linux"]),
        })
    return out


def components() -> List[Dict]:
    """Underlying libraries and models with their installed versions (for the Home page)."""
    rows = [
        ("Microsoft Presidio", "presidio-analyzer", "Finds personal data: combines language models, patterns and checksums"),
        ("spaCy", "spacy", "Natural-language processing engine that runs the language models"),
    ]
    out = [{"name": n, "role": r, "version": _version(d) or "not installed"} for n, d, r in rows]
    for code, label, names in MODELS:
        found = next((n for n in names if util.find_spec(n) is not None), None)
        out.append({"name": f"{label} model", "role": f"Recognises names, places and organisations in {label} text",
                    "version": f"{found} {_version(found) or ''}".strip() if found else "not installed"})
    for name, dist, role in [
        ("Lingua", "lingua-language-detector", "Decides per document whether it is English or Dutch"),
        ("PyMuPDF", "pymupdf", "Reads PDF files and removes (redacts) text from them"),
        ("lxml", "lxml", "Reads and writes Word files"),
    ]:
        out.append({"name": name, "role": role, "version": _version(dist) or "not installed"})
    soffice = check_system_tools()[0]
    out.append({"name": "LibreOffice", "role": "Converts old .doc files (optional)",
                "version": "installed" if soffice["status"] == "ok" else "not installed"})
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


SYMBOL = {"ok": "✓", "warn": "⚠", "missing": "✕", "later": "○", "optional": "○"}
LABEL = {"ok": "installed", "warn": "works", "missing": "MISSING", "later": "needed later", "optional": "optional"}


def print_report() -> int:
    """Terminal version of the Setup check. Returns exit code 0 when ready."""
    result = check_all()
    sections = [("Core (required)", result["core"]), ("Language models", result["models"]),
                ("Formats (next versions)", result["formats"]), ("System tools", result["tools"])]
    print(f"Anonymizer setup check · {result['platform']} · Python {sys.executable}\n")
    for title, items in sections:
        print(title)
        for i in items:
            later = f" (from v{i['needed_from']})" if i.get("needed_from", 1) > CURRENT_VERSION else ""
            version = f" {i['version']}" if i["version"] else ""
            print(f"  {SYMBOL[i['status']]} {i['name']:<26} {LABEL[i['status']]:<12}{version}{later}")
            if i["command"] and i["status"] in ("missing", "warn", "optional"):
                print(f"      → {i['command']}")
        print()
    if result["ready"]:
        print("Ready: everything needed is installed.")
    else:
        print("Not ready. Install the missing items:")
        for cmd in result["missing_commands"]:
            print(f"  {cmd}")
    return 0 if result["ready"] else 1
