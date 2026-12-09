# Anonymizer

A small **local web app** that anonymizes documents with [Microsoft Presidio](https://microsoft.github.io/presidio/).
It scans a folder (including subfolders), detects personal data in **English and Dutch**, lets you **approve every
detected value**, and writes anonymized copies to a target folder with the same structure.

- 🔒 Runs only on your computer (`127.0.0.1`); documents are never uploaded
- 👀 Nothing is replaced without your approval
- 📁 Target folder mirrors the source folder; files are named `anonym_<original name>`
- 📝 Live log + per-run report (the log never contains the original values)

> **Status:** version 1 — plain text formats (`.txt`, `.md`). CSV/HTML/XML/JSON, Word, Excel, PowerPoint and PDF
> follow in the next versions — see [BACKLOG.md](BACKLOG.md).

---

## How it works

```
 Source folder ──► Scan ──► Extract text ──► Detect (Presidio + spaCy) ──► Review ──► Write copies ──► Report
                    │         (per format)      EN / NL, Dutch IDs           you        anonym_*.ext     .log + .csv
                    └─ subfolders, hidden files skipped
```

1. **New run**: choose source and target folder, languages, entity types, confidence threshold and default replacement.
2. **Detect**: each document's language is detected (English or Dutch). Presidio then finds names, places, organisations,
   e-mail, phone, IBAN, BSN, postcodes, … Every value found is also searched in all other files (*propagation*),
   and first names / surnames of detected persons are searched separately (*name parts*).
3. **Review**: one row per **unique value** across all files.
   - ✓ approve (replace) or ✕ reject (keep) — every value must be decided
   - expand a row to see each occurrence in context and switch single occurrences off
   - change the entity type if the model got it wrong
   - bulk approve/reject what the filter shows (e.g. all `EMAIL_ADDRESS`)
   - add values the model missed (“+ Add missed value”)
4. **Write**: copies are written to the target folder; originals are never changed.

### Replacement styles

| Style | “Jan de Vries” becomes |
|---|---|
| `<ENTITY_TYPE>` | `<PERSON>` |
| `<ENTITY_TYPE_n>` | `<PERSON_1>` — the same value gets the same number in every file |
| `<replaced>` | `<replaced>` |
| Custom | any text you choose, e.g. `[REDACTED]` |

The default is set per run and can be changed per value during review.

### Detected entity types

| Type | Examples | How |
|---|---|---|
| `PERSON`, `LOCATION`, `ORGANIZATION`, `NRP`, `DATE_TIME` | Jan de Vries, Utrecht, Philips | spaCy language model |
| `EMAIL_ADDRESS`, `PHONE_NUMBER`, `IBAN_CODE`, `CREDIT_CARD`, `IP_ADDRESS`, `URL`, `CRYPTO`, `MAC_ADDRESS` | jan@example.nl, 06-12345678 | Presidio patterns + checksums (phone numbers include NL/BE) |
| `NL_BSN` | 123456782 | Pattern + **11-proef** checksum (added by this app) |
| `NL_POSTCODE` | 3511 AB | Pattern (added by this app) |
| `NL_KVK` | 12345678 | 8 digits, only when a word like “KvK” is nearby (added by this app) |
| `NL_LICENSE_PLATE` | AB-123-C | Dutch side codes (added by this app) |

When two detections overlap (e.g. an e-mail address also tagged as a person), the pattern-based one wins.

### Output

```
target/
├── en/anonym_meeting_notes.txt        ← same subfolders as the source
├── nl/anonym_verslag_intake.md
└── _anonymizer_reports/
    ├── run_20261209-173133.log        ← steps and counts, no original values
    └── run_20261209-173133.csv        ← per file: status, language, replacements per type
```

If an output file already exists you choose per run: overwrite, skip, or add a number (`anonym_x (2).txt`).

---

## Installation

You need **Python 3.10 – 3.13** (3.12 recommended; Presidio does not support 3.14 yet), the Python packages, and the
spaCy language models. The app also has an **Instructions** page and a **Setup check** page that shows what is missing.

### macOS

```bash
brew install python@3.12

cd /path/to/anonymizer
python3.12 -m venv .venv
source .venv/bin/activate

python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m spacy download en_core_web_lg
python -m spacy download nl_core_news_lg
```

### Linux (Debian/Ubuntu)

```bash
sudo apt install python3.12 python3.12-venv
cd /path/to/anonymizer
python3.12 -m venv .venv && source .venv/bin/activate
python -m pip install -r requirements.txt
python -m spacy download en_core_web_lg
python -m spacy download nl_core_news_lg
```

### Windows (PowerShell)

```powershell
winget install Python.Python.3.12
cd C:\path\to\anonymizer
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m spacy download en_core_web_lg
python -m spacy download nl_core_news_lg
```

The `_lg` models are about 0.5 GB each. The smaller `_sm` models also work (faster, but they miss more names).

### Optional — for the next versions

```bash
python -m pip install -r requirements-formats.txt   # HTML/XML, Word, Excel, PowerPoint, PDF
brew install --cask libreoffice                     # old .doc files (v3)
brew install tesseract tesseract-lang               # scanned PDFs (v5)
```

---

## Usage

```bash
source .venv/bin/activate
python -m anonymizer              # opens http://127.0.0.1:8765 in your browser
python -m anonymizer --port 8800  # other port
python -m anonymizer --no-browser
```

1. Open **Setup check** once to confirm everything is installed.
2. **New run** → pick folders (type a path or use *Browse…*) → *Scan & detect*.
3. Follow the live log; when analysis is done click **Review detected values**.
4. Decide on every value → **Anonymize files**.
5. Download the CSV report or open `<target>/_anonymizer_reports/`.

Try it with the sample documents in `examples/sample_docs/` (fictional data).

---

## Project structure

```
anonymizer/
├── anonymizer/
│   ├── __main__.py          start script (python -m anonymizer)
│   ├── app.py               web pages + JSON API + live log stream (FastAPI)
│   ├── config.py            settings: entity list, models, prefix, defaults
│   ├── deps.py              Setup check (packages, models, system tools)
│   ├── scanner.py           folder walk, mirrored target paths, existing-file policy
│   ├── adapters/            one adapter per file format
│   │   ├── base.py          adapter interface: extract → segments, write ← replacements
│   │   └── text.py          .txt / .md (keeps encoding, BOM, line endings)
│   ├── engine/
│   │   ├── analyzer.py      Presidio engine (EN/NL), overlap resolution
│   │   ├── recognizers_nl.py  BSN, postcode, KvK, license plate
│   │   ├── language.py      per-document language detection
│   │   ├── run.py           a run: scan, detect, group, propagate, apply, report
│   │   └── logbus.py        run log (live + file)
│   ├── templates/           HTML pages
│   └── static/              CSS + JavaScript (no external downloads)
├── tests/                   pytest (unit + end-to-end)
├── examples/sample_docs/    fictional EN/NL test documents
├── BACKLOG.md               product backlog per version
├── requirements*.txt
└── pyproject.toml
```

**Adding a format** = one new class in `anonymizer/adapters/` with `extract()` (text → segments) and
`write()` (apply replacements per segment), registered in `adapters/__init__.py`. Review, numbering,
propagation and reporting work unchanged.

### Running the tests

```bash
python -m pip install -r requirements-dev.txt
python -m pytest
```

The end-to-end test needs an English and a Dutch spaCy model (any size).

---

## Privacy & limitations

- **Automatic detection is never perfect.** Models miss some names and flag some normal words. That is why every value is reviewed
  and why propagation, name parts and “Add missed value” exist. Spot-check the output before sharing it.
- **The review screen shows original values** (that's its job). It is only reachable from this computer.
  POST requests need an app-specific header and the server only accepts `localhost` host names, so other websites
  open in your browser cannot use it.
- **Assumption: file and folder names contain no personal data.** They are kept as-is (only prefixed with `anonym_`) and appear in the log and report.
- Runs are kept in memory: closing the app ends unfinished reviews (save & resume is planned for v2).
- Replacement is done by the app per format rather than by `presidio-anonymizer`, because Word/PDF/Excel
  need position-exact edits inside the file structure. Detection is fully Presidio.
