# Anonymizer

A small **local web app** that anonymizes documents with [Microsoft Presidio](https://microsoft.github.io/presidio/).
It scans a folder (including subfolders), detects personal data in **English and Dutch**, lets you **approve every
detected value**, and writes anonymized copies to a target folder with the same structure.

- 🔒 Runs only on your computer (`127.0.0.1`); documents are never uploaded
- 👀 Nothing is replaced without your approval
- 📁 Target folder mirrors the source folder; files are named `anonym_<original name>`
- 📝 Live log + per-run report (the log never contains the original values)

> **Status:** version 3.2 — `.txt`, `.md`, Word `.docx`/`.doc`, **PDF**, plus saved lists, regex rules and
> learning from review decisions. Excel/PowerPoint (v4) and CSV/JSON/HTML/XML (v5) follow — see [BACKLOG.md](BACKLOG.md).

---

## Home page and responsibility

The app opens on **Home**: what the tool does, the NLP libraries it uses (with installed versions), how accurate
detection is, and how English and Dutch are handled. At the bottom is a statement that detection is **not 100%
accurate** and that you are responsible for reviewing, deciding and checking the output. **New run**, **Lists & rules**
and **Runs** stay locked until you tick and accept it — every time the app starts. *Setup check* and *Instructions*
are always available.

## How it works

```
 Source folder ──► Scan ──► Extract text ──► Detect (Presidio + spaCy) ──► Review ──► Write copies ──► Report
                    │         (per format)      EN / NL, Dutch IDs           you        anonym_*.ext     .log + .csv
                    └─ subfolders, hidden files skipped
```

1. **New run**: choose source and target folder, languages, entity types, confidence threshold and default replacement.
   Defaults: person names, e-mail, locations and organisations; threshold 0.6; replacement `<replaced>`.
   The threshold applies to what the language model finds (names, places, organisations); ticked numbers and
   codes (phone, IBAN, BSN, postcode…) are found by fixed patterns and checks and are always included.
2. **Detect**: each document's language is detected (English or Dutch). Presidio then finds names, places, organisations,
   e-mail, phone, IBAN, BSN, postcodes, … Every value found is also searched in all other files (*propagation*),
   and first names / surnames of detected persons are searched separately (*name parts*).
3. **Review**: one row per **unique value** across all files. **Ticked = replace**, unticked = keep.
   - by default every value starts ticked — untick the false positives (other start states: all unticked, or undecided)
   - header checkbox: tick/untick everything shown; type bar: tick/untick a whole type in one click
   - sort by lowest score first to bring likely false positives together
   - keyboard: `↑`/`↓` move, `space` tick, `enter` context, `m` remember
   - expand a row to see each occurrence in context and switch single occurrences off
   - change the entity type if the model got it wrong
   - ★ remember a decision for future runs; add values the model missed (“+ Add missed value”)
4. **Write**: copies are written to the target folder; originals are never changed.

### Word documents (.docx, .doc)

| Where | What happens (all options on, the default) |
|---|---|
| Body text, tables, text boxes | Checked. A name split over differently formatted parts (e.g. **Jan** de Vries) is found and replaced; the replacement keeps the formatting of the first part |
| Headers, footers, footnotes, endnotes | Checked like the body |
| Comments | Removed completely |
| Tracked changes | Accepted: deleted text is really removed from the file, not just hidden |
| Document properties | Author, last modified by, company, manager emptied; title, subject, keywords… checked like text; custom properties, thumbnail and template path removed |
| Image alt text, link targets (`mailto:…`), field codes | Checked / cleaned |
| Hidden text | Removed |
| Images, embedded objects | Kept, and listed in the log as **not checked** (text inside images needs OCR — v6) |

- Author names from the metadata are also searched in the text (they often appear in footers or signatures) and offered for review.
- Unticking an option on the *New run* page leaves that content **untouched and unchecked**.
- `.doc` files are converted with LibreOffice first and saved as `anonym_<name>.docx`.
- Everything else in the file (styles, images, layout) is copied unchanged.

### PDF

Values are **really removed** from the file, not just covered: the characters under each approved value are
deleted, then a black box with a white label (e.g. `<PERSON_1>`) is drawn in their place.

| Where | What happens (all options on, the default) |
|---|---|
| Page text | Checked; also text in columns, a name wrapped over two lines, rotated pages and **invisible text** (e.g. the hidden text layer of a scan — removed without drawing a box) |
| Labels | Shrink to fit the box; a box too small for a readable label stays plain black |
| Comments, sticky notes, highlights, stamps | Removed |
| Form fields | Values checked; the form stays fillable |
| Bookmarks, link targets (`mailto:…`) | Checked |
| Properties | Author/creator/producer emptied, XMP metadata removed, title/subject/keywords checked |
| Attachments, JavaScript | Removed |
| Scanned pages (image only) | **Not anonymized** — flagged in the log (needs OCR, v6) |
| Images on text pages | Kept, flagged in the log |
| Password-protected files | Skipped, noted in the log |

- The file is rebuilt on save, so no older versions of the content stay hidden inside it.
- **Self-check:** each output is read back and searched for every replaced value; the result is in the log.
- Lines, frames and layout around the boxes are kept; surrounding text does not move.
- A redacted PDF/A file is no longer PDF/A, and digital signatures become invalid (both noted in the log).

### Lists, rules and learning (page *Lists & rules*)

| | What it does |
|---|---|
| **Never replace** | Values that are not personal data for you (“Intake”, your organisation). Detections are kept automatically. Per type or any type |
| **Always replace** | Values searched in every document and replaced, whatever the model calls them (e.g. a client list) |
| **CSV upload** | Fill either list from a CSV: value in the first column, optional type in the second; comma, semicolon or tab; header row skipped |
| **Regex rules** | *Replace* every match with its own type (e.g. `ZK\d{4}-\d{3}` → `<CASE_ID>`), or *ignore* detected values that fully match. Live tester on the page |
| **★ Remember** | In the review: saves the decision to the matching list when you anonymize |
| **Learning** | Counts per entity type how often you kept or replaced the model's detections (counts per score band only, no values). When a type is mostly rejected at low scores, the page suggests a higher threshold for just that type |

- Applied to every run unless you untick *Use saved lists & rules* on the New run page.
- Values decided by a list or rule are labelled in the review and can still be changed.
- **Stored only on this computer**, outside the project folder:
  macOS `~/Library/Application Support/anonymizer/lists.json`, Linux `~/.local/share/anonymizer/`,
  Windows `%APPDATA%\anonymizer\` (override with the `ANONYMIZER_DATA_DIR` environment variable).
  The always-replace list contains real names — don't commit or share it.
- Retraining the spaCy model itself is planned for later (backlog 6.5 / 6.6).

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
spaCy language models. For old `.doc` files you also need LibreOffice. PDF support (PyMuPDF) is
installed with `requirements.txt`.

**Check first — works before installing anything:**
```bash
python -m anonymizer --check     # run inside the project folder, with the Python you want to use
```
It lists what is installed, what is missing and the command to install it. The app has the same check as
a **Setup check** page, plus an **Instructions** page.

`pip install -r requirements.txt` only installs what is missing or too old; packages that already fit are skipped.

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
`spacy download` can download a model again even if it is installed — check first with `python -m spacy info`.

### Already have Presidio? (Miniconda / an existing environment)

A new `.venv` only sees its own packages. To reuse an environment that already has Presidio and spaCy,
use that environment instead of creating a `.venv`:

```bash
conda env list                                   # find the environment
conda activate <env-name>
python --version                                 # must be 3.10 – 3.13
python -m anonymizer --check                     # what is already there / missing

python -m pip install --dry-run -r requirements.txt   # preview: changes nothing
python -m pip install -r requirements.txt             # installs only what is missing
python -m spacy info                                  # download models only if not listed
```

- Safer: clone it first so other projects keep their versions — `conda create --name anonymizer --clone <env-name>`.
- Don't install into `base`.
- Use `python -m pip`, not plain `pip`, so packages go into the active environment.
- Alternative without conda: `python3.12 -m venv --system-site-packages .venv` lets a venv see your global packages.

### LibreOffice (only for `.doc`)

```bash
brew install --cask libreoffice          # macOS
sudo apt install libreoffice             # Linux
winget install TheDocumentFoundation.LibreOffice   # Windows
```

### Optional — for the next versions

```bash
python -m pip install -r requirements-formats.txt   # Excel/PowerPoint (v4), HTML (v5)
brew install tesseract tesseract-lang               # scanned PDFs (v6)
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
2. Read **Home** and accept the responsibility statement.
3. **New run** → pick folders (type a path or use *Browse…*) → *Scan & detect*.
4. Follow the live log; when analysis is done click **Review detected values**.
5. Decide on every value → **Anonymize files**.
6. Download the CSV report or open `<target>/_anonymizer_reports/`.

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
│   ├── store.py             saved lists, regex rules, learning statistics (local app-data folder)
│   ├── adapters/            one adapter per file format
│   │   ├── base.py          adapter interface: extract → segments, write ← replacements
│   │   ├── text.py          .txt / .md (keeps encoding, BOM, line endings)
│   │   ├── ooxml.py         Office zip packages: parts, relationships, safe saving
│   │   ├── docx.py          Word .docx + hidden-data cleaning
│   │   ├── doc.py           Word .doc via LibreOffice
│   │   └── pdf.py           PDF redaction, hidden data, self-check (PyMuPDF)
│   ├── engine/
│   │   ├── analyzer.py      Presidio engine (EN/NL), overlap resolution
│   │   ├── recognizers_nl.py  BSN, postcode, KvK, license plate
│   │   ├── language.py      per-document language detection
│   │   ├── run.py           a run: scan, detect, group, propagate, apply, report
│   │   └── logbus.py        run log (live + file)
│   ├── templates/           HTML pages
│   └── static/              CSS + JavaScript (no external downloads)
├── tests/                   pytest (unit, Word, PDF, lists & rules, end-to-end)
├── examples/sample_docs/    fictional EN/NL test documents (txt, md, docx, doc, pdf)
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

The end-to-end test needs an English and a Dutch spaCy model (any size); the `.doc` test needs LibreOffice.
Tests use a temporary lists folder, never your real lists.
`tests/fixtures/dossier.fodt` is the LibreOffice source of the Word samples (comments, tracked changes, footnote…);
`tests/fixtures/make_pdf.py` builds the PDF samples (form, rotated and scanned page, invisible text, attachment…).

---

## Privacy & limitations

- **Automatic detection is never perfect.** Models miss some names and flag some normal words. That is why every value is reviewed
  and why propagation, name parts and “Add missed value” exist. Spot-check the output before sharing it.
- **The review screen shows original values** (that's its job). It is only reachable from this computer.
  POST requests need an app-specific header and the server only accepts `localhost` host names, so other websites
  open in your browser cannot use it.
- **Assumption: file and folder names contain no personal data.** They are kept as-is (only prefixed with `anonym_`) and appear in the log and report.
- Text inside images and scanned PDF pages is not read yet (OCR is planned for v6); such files are flagged in the log.
- PDF: words broken by hyphenation over two lines (“Jan-” / “sen”) and fonts without a character map
  (text extracts as gibberish — flagged) can be missed. Spot-check redacted PDFs.
- PDF support uses PyMuPDF (AGPL licence): fine for internal use; distributing the app needs AGPL compliance or a commercial licence.
- After updating the app, pages always load the new scripts. If a page ever looks empty or broken,
  a red message says what went wrong — reload with Cmd+Shift+R and report the message if it stays.
- Runs are kept in memory: closing the app ends unfinished reviews (save & resume is planned for v5).
- Replacement is done by the app per format rather than by `presidio-anonymizer`, because Word/PDF/Excel
  need position-exact edits inside the file structure. Detection is fully Presidio.
- Not supported: macro-enabled `.docm`, RTF, e-mail files.
