# Product backlog — Anonymizer

Status: ✅ done · 🚧 in progress · 📋 planned

Build order is incremental: each version is usable on its own and adds formats/features on top of the same core
(scanner → adapters → Presidio detection → grouped review → writer → report).

---

## Version 1 — Core app, plain text formats ✅

| ID | Feature | Acceptance criteria | Status |
|---|---|---|---|
| 1.1 | Local web app | Runs on `127.0.0.1` only; opens in the browser; nothing is uploaded | ✅ |
| 1.2 | Setup check page | Shows ✅/⚠️/❌ for Python version, packages, spaCy models (EN/NL), system tools; copy-paste install command per item | ✅ |
| 1.3 | Instructions page | Step-by-step install for macOS, Linux, Windows | ✅ |
| 1.4 | New run form | Source + target folder (typed or browsed), languages, entity types, confidence threshold, default replacement, existing-file policy, hidden-data options (all ticked by default) | ✅ |
| 1.5 | Recursive scan | Source folder + all subfolders; hidden files skipped; target folder excluded if it sits inside the source | ✅ |
| 1.6 | Mirrored output | Target has exactly the source's folder structure; files named `anonym_<original name>`; originals never modified | ✅ |
| 1.7 | Detection EN/NL | Presidio + spaCy; language auto-detected per document between the selected languages | ✅ |
| 1.8 | Dutch recognizers | BSN (11-proef checksum), postcode, Dutch phone numbers, KvK number (needs context word), license plate | ✅ |
| 1.9 | Overlap resolution | One entity per text span; pattern recognizers (email, IBAN, phone…) beat NER guesses | ✅ |
| 1.10 | Grouped review | One row per unique value across all files; per-occurrence on/off with context snippet; filter by type/status/search; bulk approve/reject; every group must be decided before anonymizing | ✅ |
| 1.11 | Propagation | An approved value is also replaced where the model missed it (exact match elsewhere) — shown as “propagated” | ✅ |
| 1.12 | Add missed entity | User types a value + type; all occurrences are found and added | ✅ |
| 1.13 | Replacement styles | `<PERSON>`, numbered `<PERSON_1>` (consistent across files), `<replaced>`, custom text; per group or run default | ✅ |
| 1.14 | TXT / MD | Encoding and line endings preserved | ✅ |
| 1.15 | Live log | Steps streamed to the browser; **no original values in the log** | ✅ |
| 1.16 | Run report | Per run: `.log` + `.csv` (per file: status, counts per entity type) in `<target>/_anonymizer_reports/` | ✅ |

## Version 2 — Word ✅

| ID | Feature | Acceptance criteria | Status |
|---|---|---|---|
| 2.1 | DOCX | Body, tables, text boxes, headers/footers, footnotes/endnotes; a name split over differently formatted runs is found and replaced; formatting and all other parts kept byte for byte | ✅ |
| 2.2 | DOC | Converted with LibreOffice (headless, private profile) → written as `anonym_<name>.docx` | ✅ |
| 2.3 | Comments | Removed completely: anchors, comment parts, reply data and the people list | ✅ |
| 2.4 | Tracked changes | Accepted: deleted text is removed from the file (not just hidden), insertions kept, tracking switched off | ✅ |
| 2.5 | Document properties | Author / last modified by / company / manager emptied; title, subject, description, keywords, category checked like text; custom properties, thumbnail, template path and document variables removed; comment/revision authors replaced | ✅ |
| 2.6 | Other hidden places | Image alt text and hyperlink targets (`mailto:…`) checked; field codes cleaned; hidden text removed; bound content controls unbound | ✅ |
| 2.7 | Images & embedded objects | Kept; listed in the log as “not checked” (text in images needs OCR, v6) | ✅ |
| 2.8 | Author names as hints | Names from authorship metadata are searched in the text (e.g. the author's name in a footer) and offered for review | ✅ |
| 2.9 | “Where” in review | Each occurrence shows its location: body, table, header, footnote, properties, link target… | ✅ |
| 2.10 | Name clashes | `report.doc` + `report.docx` in one folder → second output becomes `anonym_report (2).docx` | ✅ |
| 2.11 | `--check` command | `python -m anonymizer --check` prints the setup check in the terminal; works before anything is installed | ✅ |
| 2.12 | Existing environments | README + Instructions: reuse Miniconda / existing Presidio installs | ✅ |

## Version 3 — PDF ✅

| ID | Feature | Acceptance criteria | Status |
|---|---|---|---|
| 3.1 | PDF text layer | True redaction with PyMuPDF: characters under each value deleted, then a **black box with white label** (e.g. `<PERSON_1>`); text in columns, names wrapped over two lines and rotated pages handled; line art kept | ✅ |
| 3.2 | Labels | Shrink to fit; box too small → plain black box (no label) | ✅ |
| 3.3 | Clean save + self-check | File rebuilt (no old revisions inside); output read back and searched for every replaced value | ✅ |
| 3.4 | Comments / annotations | Removed (sticky notes, highlights, stamps, file attachments) | ✅ |
| 3.5 | Form fields | Values checked; form stays fillable | ✅ |
| 3.6 | Bookmarks & links | Bookmark titles and link targets (`mailto:`) checked | ✅ |
| 3.7 | Properties | Author/creator/producer emptied; XMP removed; title/subject/keywords checked; author names used as hints | ✅ |
| 3.8 | Attachments & JavaScript | Removed | ✅ |
| 3.9 | Invisible text | Redacted too (e.g. OCR layer), without drawing a box | ✅ |
| 3.10 | Scanned / unreadable pages | Image-only pages and fonts without a character map flagged as **not anonymized** | ✅ |
| 3.11 | Password-protected PDFs | Skipped with a log message; owner-only restrictions removed | ✅ |
| 3.12 | PDF/A & signatures | Noted in the log (no longer PDF/A; signatures invalid) | ✅ |

## Version 4 — Excel & PowerPoint 📋

| ID | Feature | Acceptance criteria | Status |
|---|---|---|---|
| 4.1 | XLSX | Cell values (not formulas), shared strings, sheet names, comments/notes, hidden sheets, properties | 📋 |
| 4.2 | PPTX | Slides, tables, grouped shapes, speaker notes, comments, properties | 📋 |

## Version 5 — Structured text & reusable decisions 📋

| ID | Feature | Acceptance criteria | Status |
|---|---|---|---|
| 5.1 | CSV / TSV | Cell by cell; delimiter + quoting preserved; **column rules** (e.g. column “Name” = PERSON, replace every cell) | 📋 |
| 5.2 | JSON | String values only; keys, numbers and layout kept | 📋 |
| 5.3 | HTML / HTM | Visible text, `alt`/`title`/`meta` attributes and comments; tags and layout kept | 📋 |
| 5.4 | XML | Text and attribute values; structure and namespaces kept | 📋 |
| 5.5 | Allow / deny lists | “Never replace” / “always replace” lists reused in later runs; edit, import, export | 📋 |
| 5.6 | Save & resume | Review saved automatically; continue after closing the app | 📋 |
| 5.7 | Mapping file (optional) | Off by default; original → replacement table with a clear warning | 📋 |
| 5.8 | Mixed-language documents | Language detected per paragraph | 📋 |
| 5.9 | Large folders | Paging in review; lower memory use | 📋 |

Lists and saved reviews contain real personal data: stored in the app's data folder
(`~/Library/Application Support/anonymizer/`), saved reviews deleted when a run finishes.

## Version 6 — Accuracy & deployment 📋

| ID | Feature | Acceptance criteria | Status |
|---|---|---|---|
| 6.1 | OCR | Scanned PDFs / images in documents via Tesseract + presidio-image-redactor | 📋 |
| 6.2 | Dutch tuning + evaluation | Small labelled NL/EN test set; precision/recall per entity type; tuned scores and context words | 📋 |
| 6.3 | Docker | Dockerfile + compose bundling Python, models, LibreOffice and Tesseract; folders mounted as volumes | 📋 |
| 6.4 | Transformer models | Optional `*_trf` / transformer NER for higher accuracy (slower, needs PyTorch) | 📋 |

## Assumptions & out of scope

- File and folder names contain no personal data: they are kept as-is (only prefixed with `anonym_`) and may appear in the log and report.
- Not planned: RTF, e-mail files (`.eml`/`.msg`), macro-enabled Word files (`.docm`).

## Ideas / later

| ID | Feature | Notes | Status |
|---|---|---|---|
| L.1 | OpenDocument (ODT/ODS/ODP) | Via LibreOffice conversion | 📋 |
| L.2 | Export / import decision lists | Share allow/deny lists within a team | 📋 |
| L.3 | Desktop packaging | One-click app (e.g. PyInstaller) instead of a Python install | 📋 |
