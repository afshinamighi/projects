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

## Version 3.1 — Faster review ✅

| ID | Feature | Acceptance criteria | Status |
|---|---|---|---|
| 3.1.1 | One checkbox per value | Ticked = replace, unticked = keep (replaces the ✓/✕ buttons) | ✅ |
| 3.1.2 | Select / deselect all | Header checkbox ticks or unticks every value shown (respects search and filters) | ✅ |
| 3.1.3 | Start state | New run option: start with all ticked (default, the safe side), all unticked, or undecided | ✅ |
| 3.1.4 | Per-type bar | Count per type (ticked/total) with one-click tick/untick all of a type | ✅ |
| 3.1.5 | Sorting | By type, lowest score first (false positives cluster), most occurrences, A–Z | ✅ |
| 3.1.6 | Keyboard | ↑/↓ move, space tick, enter context, m remember | ✅ |

## Version 3.2 — Lists, rules and learning ✅

| ID | Feature | Acceptance criteria | Status |
|---|---|---|---|
| 3.2.1 | Never-replace list | Rejected values (e.g. “Intake”, own organisation) are kept automatically in later runs; per type or any type | ✅ |
| 3.2.2 | Always-replace list | Values are searched in every document and replaced, whatever type the model gives them | ✅ |
| 3.2.3 | Remember in review | ★ per value saves the decision to the matching list when files are anonymized | ✅ |
| 3.2.4 | CSV import / export | Upload a CSV (value [, type]; comma/semicolon/tab; header skipped) to either list; download as CSV | ✅ |
| 3.2.5 | Regular-expression rules | **Replace** every match (own type, e.g. `<CASE_ID>`) or **ignore** detected values that fully match; on/off per rule; live tester; unsafe patterns (matching empty text) refused | ✅ |
| 3.2.6 | Per-type learning | Decisions counted per type and score band (no values); suggested per-type threshold with one-click apply | ✅ |
| 3.2.7 | Lists & rules page | View, search, add, remove, clear; shows where the data is stored | ✅ |
| 3.2.8 | Pre-decided values visible | Review shows why a value was decided (list / rule) and can still be changed; filter “decided by lists / rules” | ✅ |
| 3.2.9 | Local and private | Stored in the user's application-data folder (file readable only by the user), never in the project folder; can be switched off per run | ✅ |

## Version 3.3 — Defaults and fixes ✅

| ID | Feature | Acceptance criteria | Status |
|---|---|---|---|
| 3.3.1 | Defaults | Replacement `<replaced>`; threshold 0.6; only person names, e-mail, locations and organisations ticked | ✅ |
| 3.3.2 | Threshold scope | The threshold applies to model detections (names, places, organisations); ticked number/code types (phone 0.4, postcode, …) use the pattern scale (0.35) so they are never silently dropped | ✅ |
| 3.3.3 | Empty review page (bug) | Scripts/styles get a version in their URL and pages are never cached, so an outdated script from an earlier version is never used | ✅ |
| 3.3.4 | Visible page errors | A script error shows a message on the page instead of an empty screen | ✅ |

## Version 3.4 — Home page and responsibility statement ✅

| ID | Feature | Acceptance criteria | Status |
|---|---|---|---|
| 3.4.1 | Home page | Explains the tool, how it works, features, the NLP libraries with their installed versions, accuracy (missed data vs false alarms, strong and weak spots) and English/Dutch handling | ✅ |
| 3.4.2 | Responsibility statement | Red statement: detection is not 100% accurate; the user is responsible for review, decisions and checking the output. Must be ticked and accepted | ✅ |
| 3.4.3 | Lock until accepted | New run, Lists & rules and Runs (pages and API) are locked until accepted; Setup check and Instructions stay open; asked again every time the app starts | ✅ |
| 3.4.4 | Tab order | Home · New run · Lists & rules · Runs · Setup check · Instructions | ✅ |
| 3.4.5 | No local paths on screen | The Lists page no longer shows the folder where lists are stored | ✅ |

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
| 5.5 | ~~Allow / deny lists~~ | Moved forward and delivered in 3.2 | ✅ |
| 5.6 | Save & resume | Review saved automatically; continue after closing the app | 📋 |
| 5.7 | Mapping file (optional) | Off by default; original → replacement table with a clear warning | 📋 |
| 5.8 | Mixed-language documents | Language detected per paragraph | 📋 |
| 5.9 | Large folders | Paging in review; lower memory use | 📋 |

Saved reviews contain real personal data: stored in the app's data folder (like the lists, see 3.2),
and deleted when a run finishes.

## Version 6 — Accuracy & deployment 📋

| ID | Feature | Acceptance criteria | Status |
|---|---|---|---|
| 6.1 | OCR | Scanned PDFs / images in documents via Tesseract + presidio-image-redactor | 📋 |
| 6.2 | Dutch tuning + evaluation | Small labelled NL/EN test set; precision/recall per entity type; tuned scores and context words | 📋 |
| 6.3 | Docker | Dockerfile + compose bundling Python, models, LibreOffice and Tesseract; folders mounted as volumes | 📋 |
| 6.4 | Transformer models | Optional `*_trf` / transformer NER for higher accuracy (slower, needs PyTorch) | 📋 |
| 6.5 | Learned false-positive filter | Small local model on top of Presidio, trained on review decisions (features: type, recognizer, score, capitalisation, word shape, context words — no stored names); measured on the evaluation set (6.2) before it is switched on | 📋 |
| 6.6 | Train / fine-tune spaCy | Fine-tune the NER models on confirmed annotations from reviews. Needs: an annotation step for missed entities (a reject alone is not enough), thousands of examples, the evaluation set (6.2) to catch regressions, model versioning and rollback, and explicit consent because training data contains real names. Local only | 📋 |

## Assumptions & out of scope

- File and folder names contain no personal data: they are kept as-is (only prefixed with `anonym_`) and may appear in the log and report.
- Not planned: RTF, e-mail files (`.eml`/`.msg`), macro-enabled Word files (`.docm`).

## Ideas / later

| ID | Feature | Notes | Status |
|---|---|---|---|
| L.1 | OpenDocument (ODT/ODS/ODP) | Via LibreOffice conversion | 📋 |
| L.2 | Export / import decision lists | Share allow/deny lists within a team | 📋 |
| L.3 | Desktop packaging | One-click app (e.g. PyInstaller) instead of a Python install | 📋 |
