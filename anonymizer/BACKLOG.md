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

## Version 2 — Structured text, reusable decisions 📋

| ID | Feature | Acceptance criteria | Status |
|---|---|---|---|
| 2.1 | CSV / TSV | Cell by cell; delimiter + quoting preserved; optional column selection (e.g. skip ID columns) | 📋 |
| 2.2 | HTML / HTM | Only visible text changed, never tags; optional attributes (`alt`, `title`); HTML comments cleaned | 📋 |
| 2.3 | XML | Text nodes (+ optional attributes); structure and namespaces preserved | 📋 |
| 2.4 | JSON | Values only, keys kept | 📋 |
| 2.5 | Allow / deny lists | “Never anonymize” and “always anonymize” lists, saved and applied automatically in later runs; editable page | 📋 |
| 2.6 | Save & resume | Review progress saved to disk; resume after closing the app | 📋 |
| 2.7 | Mapping file (optional) | Off by default; when on, writes original → replacement table with a clear sensitivity warning | 📋 |
| 2.8 | Mixed-language documents | Language detected per paragraph instead of per document | 📋 |
| 2.9 | Large folders | Pagination / virtual scrolling in review; segments streamed from disk instead of kept in memory | 📋 |

## Version 3 — Office formats 📋

| ID | Feature | Acceptance criteria | Status |
|---|---|---|---|
| 3.1 | DOCX | Body, tables, headers/footers, footnotes/endnotes, text boxes; entities split over formatting runs handled; formatting kept | 📋 |
| 3.2 | DOC | Converted with LibreOffice (headless) → written as `anonym_<name>.docx` | 📋 |
| 3.3 | XLSX | Cell values (not formulas), sheet names, comments/notes, hidden sheets | 📋 |
| 3.4 | PPTX | Slides, tables, grouped shapes, speaker notes, comments | 📋 |
| 3.5 | Hidden-data cleaning | Applies the run's options: document properties/metadata, comments, tracked changes, headers/footers, footnotes, speaker notes, hidden content | 📋 |

## Version 4 — PDF 📋

| ID | Feature | Acceptance criteria | Status |
|---|---|---|---|
| 4.1 | PDF text layer | True redaction with PyMuPDF (underlying text removed), replacement label drawn in the box; long labels shrink to fit | 📋 |
| 4.2 | PDF hidden data | Metadata (incl. XMP), annotations, form fields, bookmarks, attachments | 📋 |
| 4.3 | Scanned page warning | Pages without a text layer are reported as “not anonymized — needs OCR” | 📋 |

## Version 5 — Accuracy & deployment 📋

| ID | Feature | Acceptance criteria | Status |
|---|---|---|---|
| 5.1 | OCR | Scanned PDFs / images via Tesseract + presidio-image-redactor (output: redacted image) | 📋 |
| 5.2 | Dutch tuning + evaluation | Small labelled NL/EN test set; precision/recall per entity type; tuned scores and context words | 📋 |
| 5.3 | Docker | Dockerfile + compose bundling Python, models, LibreOffice and Tesseract; folders mounted as volumes | 📋 |
| 5.4 | Transformer models | Optional `*_trf` / transformer NER for higher accuracy (slower, needs PyTorch) | 📋 |

## Assumptions & out of scope

- File and folder names contain no personal data: they are kept as-is (only prefixed with `anonym_`) and may appear in the log and report.
- Not planned: RTF, e-mail files (`.eml`/`.msg`).

## Ideas / later

| ID | Feature | Notes | Status |
|---|---|---|---|
| L.1 | OpenDocument (ODT/ODS/ODP) | Via LibreOffice conversion | 📋 |
| L.2 | Export / import decision lists | Share allow/deny lists within a team | 📋 |
| L.3 | Desktop packaging | One-click app (e.g. PyInstaller) instead of a Python install | 📋 |
