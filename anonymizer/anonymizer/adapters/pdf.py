"""PDF adapter (PyMuPDF): true redaction of the text layer.

Checked: page text (also invisible text, e.g. an OCR layer), form field values,
bookmark titles, link targets (mailto:…), title/subject/keywords — and annotation
text when comments are kept.

Redaction: the characters under each approved value are deleted from the file
(not just covered), then a black box with a white label is drawn. The file is
rebuilt on save, so no older revisions stay inside, and the output is read back
to check that no replaced value is still in its text (self-check).

Hidden data (run options):
  comments     → annotations (sticky notes, highlights, stamps, …) removed
  metadata     → author/creator/producer emptied, XMP metadata removed, title/subject/keywords checked
  annotations  → form values + bookmarks checked, attachments and JavaScript removed
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pymupdf

from .base import Adapter, ExtractedDoc, Replacement, SkipFile, apply_replacements

BOX = (0, 0, 0)
LABEL = (1, 1, 1)
MIN_LABEL_SIZE = 4.0        # pt; below this the box gets no label
SCAN_TEXT_CHARS = 25        # fewer characters than this + a large image → "looks scanned"
FLAGS = (pymupdf.TEXT_PRESERVE_WHITESPACE | pymupdf.TEXT_MEDIABOX_CLIP | pymupdf.TEXT_ACCURATE_BBOXES)
# (ligatures are expanded so "ﬁ" is read as "fi")

CHECKED_META = ["title", "subject", "keywords"]
CLEARED_META = ["author", "creator", "producer"]


def opt(options: Dict[str, bool], key: str) -> bool:
    return options.get(key, True)


# ------------------------------------------------------------------ segments
@dataclass
class PageText:
    """One text block on a page. chars[i] is the box of character i (None for joins).
    Boxes are in the page's unrotated coordinates, like all drawing commands."""
    page: int
    chars: List[Optional[Tuple[pymupdf.Rect, int]]]   # (char bbox, line number)
    horizontal: Dict[int, bool]                        # line number -> text runs left to right
    visible: Dict[int, bool]                           # line number -> not invisible text (e.g. OCR layer)

    def boxes(self, start: int, end: int) -> List[Tuple[pymupdf.Rect, bool, bool]]:
        """One (rectangle, horizontal, visible) per text line covered by [start, end)."""
        per_line: Dict[int, pymupdf.Rect] = {}
        for c in self.chars[start:end]:
            if c is None:
                continue
            rect, line = c
            per_line[line] = per_line[line] | rect if line in per_line else pymupdf.Rect(rect)
        return [(per_line[k], self.horizontal.get(k, True), self.visible.get(k, True)) for k in sorted(per_line)]


@dataclass
class FieldText:
    page: int
    xref: int


@dataclass
class LinkText:
    page: int
    index: int


@dataclass
class AnnotText:
    page: int
    xref: int


@dataclass
class MetaText:
    key: str


@dataclass
class TocText:
    index: int


def block_text(block: dict, line_offset: int) -> Tuple[str, list, Dict[int, bool], Dict[int, bool], int]:
    """Text of a rawdict block; lines joined by a space (so a name wrapped over two lines
    is read as one), each character mapped to its box."""
    parts, chars, horizontal, visible, line_no = [], [], {}, {}, line_offset
    for line in block.get("lines", []):
        if chars:
            parts.append(" ")
            chars.append(None)
        dx, dy = line.get("dir", (1, 0))
        horizontal[line_no] = dx > 0.99 and abs(dy) < 0.01
        visible[line_no] = any(span.get("alpha", 255) > 0 for span in line.get("spans", []))
        for span in line.get("spans", []):
            for ch in span.get("chars", []):
                parts.append(ch["c"])
                chars.append((pymupdf.Rect(ch["bbox"]), line_no))
        line_no += 1
    return "".join(parts), chars, horizontal, visible, line_no


def label_fontsize(label: str, rect: pymupdf.Rect) -> float:
    width_at_1 = pymupdf.get_text_length(label, fontname="helv", fontsize=1) or 1
    return min(rect.height * 0.78, (rect.width - 1.5) / width_at_1)


# ------------------------------------------------------------------ adapter
class PdfAdapter(Adapter):
    name = "pdf"
    extensions = (".pdf",)

    def extract(self, path: Path, options: Dict[str, bool] | None = None) -> ExtractedDoc:
        options = options or {}
        try:
            doc = pymupdf.open(path)
        except Exception as exc:
            raise RuntimeError(f"not a readable PDF ({exc})")
        if doc.needs_pass:
            raise SkipFile("password-protected PDF — skipped (remove the password and run again)")
        if not doc.is_pdf:
            raise RuntimeError("not a PDF file")

        segments: List[str] = []
        labels: List[str] = []
        locators: list = []
        notes: List[str] = []
        hints: List[str] = []

        def add(text: str, loc, label: str) -> None:
            if text and text.strip():
                segments.append(text)
                labels.append(label)
                locators.append(loc)

        if doc.is_encrypted:
            notes.append("permissions password removed (output is not encrypted)")
        xmp = doc.get_xml_metadata() or ""
        if "pdfaid" in xmp:
            notes.append("was PDF/A — the redacted copy no longer claims PDF/A")
        if any(w.field_type == pymupdf.PDF_WIDGET_TYPE_SIGNATURE for p in doc for w in p.widgets()):
            notes.append("WARNING digital signature: invalid after redaction")

        meta = doc.metadata or {}
        hints += [meta.get(k) or "" for k in ("author", "creator")]

        # --- annotations (comments): remove, or check their text
        removed = 0
        for page in doc:
            for annot in list(page.annots()):
                hints.append(annot.info.get("title", ""))
                if opt(options, "comments"):
                    page.delete_annot(annot)
                    removed += 1
                else:
                    add(annot.info.get("content", ""), AnnotText(page.number, annot.xref),
                        f"page {page.number + 1} · annotation")
        if removed:
            notes.append(f"removed {removed} annotation{'s' if removed != 1 else ''} (comments, highlights, …)")

        # --- page text
        scanned, unreadable, image_pages = [], [], 0
        for page in doc:
            raw = page.get_text("rawdict", flags=FLAGS)
            line_no, page_chars = 0, 0
            # Text drawn by form fields is handled as the field's value, not as page text.
            field_rects = [w.rect for w in page.widgets()]
            for block in raw.get("blocks", []):
                if block.get("type") != 0:
                    continue
                bbox = pymupdf.Rect(block["bbox"]) * page.rotation_matrix if page.rotation else pymupdf.Rect(block["bbox"])
                if any(fr.intersects(bbox) and abs(fr & bbox) > 0.6 * abs(bbox) for fr in field_rects):
                    continue
                text, chars, horizontal, visible, line_no = block_text(block, line_no)
                page_chars += len(text.strip())
                where = f"page {page.number + 1}" + ("" if all(visible.values()) else " · invisible text")
                add(text, PageText(page.number, chars, horizontal, visible), where)
            images = page.get_images(full=True)
            if images:
                image_pages += 1
                covered = sum(abs(r) for img in images for r in page.get_image_rects(img[0]))
                if page_chars < SCAN_TEXT_CHARS and covered > 0.5 * abs(page.rect):
                    scanned.append(page.number + 1)
            page_text = "".join(s for s, l in zip(segments, labels) if l == f"page {page.number + 1}")
            if page_text and (page_text.count("�") + sum(1 for c in page_text if "" <= c <= "")) > 0.3 * len(page_text):
                unreadable.append(page.number + 1)

        # --- form fields, links, bookmarks
        if opt(options, "annotations"):
            for page in doc:
                for w in page.widgets():
                    if isinstance(w.field_value, str) and w.field_type in (
                            pymupdf.PDF_WIDGET_TYPE_TEXT, pymupdf.PDF_WIDGET_TYPE_COMBOBOX, pymupdf.PDF_WIDGET_TYPE_LISTBOX):
                        add(w.field_value, FieldText(page.number, w.xref), f"page {page.number + 1} · form field")
                for i, link in enumerate(page.get_links()):
                    if link.get("uri"):
                        add(link["uri"], LinkText(page.number, i), f"page {page.number + 1} · link target")
            toc = doc.get_toc(simple=False)
            for i, entry in enumerate(toc):
                add(entry[1], TocText(i), "bookmark")
        else:
            notes.append("form fields, bookmarks, links and attachments kept and not checked (option off)")

        # --- metadata
        if opt(options, "metadata"):
            for key in CHECKED_META:
                add(meta.get(key) or "", MetaText(key), f"properties · {key}")
        else:
            notes.append("document properties kept (option off)")

        if scanned:
            notes.append(f"WARNING page{'s' if len(scanned) > 1 else ''} {_pages(scanned)} look{'s' if len(scanned) == 1 else ''} "
                         "scanned (image only) — NOT anonymized, needs OCR")
        if unreadable:
            notes.append(f"WARNING page{'s' if len(unreadable) > 1 else ''} {_pages(unreadable)}: text not readable "
                         "(font without character map) — check manually")
        other_images = image_pages - len(scanned)
        if other_images > 0:
            notes.append(f"WARNING images on {other_images} page{'s' if other_images != 1 else ''} not checked "
                         "(text in images needs OCR)")

        hints = [h for h in dict.fromkeys(" ".join(h.split()) for h in hints) if len(h) >= 3]
        return ExtractedDoc(segments=segments, labels=labels, notes=notes, hints=hints,
                            state={"doc": doc, "locators": locators})

    # ------------------------------------------------------------------ write
    def write(self, doc_x: ExtractedDoc, target: Path, replacements: Dict[int, List[Replacement]],
              options: Dict[str, bool]) -> List[str]:
        doc: pymupdf.Document = doc_x.state["doc"]
        locators = doc_x.state["locators"]
        boxes: Dict[int, List[Tuple[pymupdf.Rect, str]]] = {}
        replaced_values: Dict[str, int] = {}
        meta_updates: Dict[str, str] = {}
        toc = doc.get_toc(simple=False) if any(isinstance(l, TocText) for l in locators) else None

        for idx, reps in replacements.items():
            if not reps:
                continue
            original = doc_x.segments[idx]
            loc = locators[idx]
            for r in reps:
                value = " ".join(original[r.start:r.end].split())
                replaced_values[value] = replaced_values.get(value, 0) + 1
            if isinstance(loc, PageText):
                for r in reps:
                    rects = loc.boxes(r.start, r.end)
                    for i, (rect, horizontal, visible) in enumerate(rects):
                        boxes.setdefault(loc.page, []).append(
                            (rect, r.text if i == 0 and horizontal else "", visible))
                continue
            new_text = apply_replacements(original, reps)
            if isinstance(loc, FieldText):
                page = doc[loc.page]          # keep the page alive while the widget is updated
                widget = next(w for w in page.widgets() if w.xref == loc.xref)
                widget.field_value = new_text
                widget.update()
            elif isinstance(loc, LinkText):
                page = doc[loc.page]
                link = page.get_links()[loc.index]
                link["uri"] = new_text
                page.update_link(link)
            elif isinstance(loc, AnnotText):
                page = doc[loc.page]
                annot = page.load_annot(loc.xref)
                annot.set_info(content=new_text)
                annot.update()
            elif isinstance(loc, MetaText):
                meta_updates[loc.key] = new_text
            elif isinstance(loc, TocText) and toc is not None:
                toc[loc.index][1] = new_text

        # 1) remove the text under every box (slightly shrunk so neighbouring lines stay intact)
        for pno, items in boxes.items():
            page = doc[pno]
            for rect, _, _ in items:
                page.add_redact_annot(_shrink(rect), fill=False, cross_out=False)
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS,
                                  graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                                  text=pymupdf.PDF_REDACT_TEXT_REMOVE)
        # 2) draw black boxes with white labels (unrotated coordinates, same direction as the text)
        unlabeled = 0
        for pno, items in boxes.items():
            page = doc[pno]
            for rect, label, visible in items:
                if not visible:
                    continue          # invisible text is removed without drawing a box
                page.draw_rect(rect, color=BOX, fill=BOX, width=0)
                if label:
                    size = label_fontsize(label, rect)
                    if size >= MIN_LABEL_SIZE:
                        page.insert_text(_baseline(rect, size), label, fontsize=size, fontname="helv", color=LABEL)
                    else:
                        unlabeled += 1

        # 3) document-level data
        if toc is not None:
            doc.set_toc(toc)
        if opt(options, "metadata"):
            meta = dict(doc.metadata or {})
            new_meta = {k: meta.get(k) or "" for k in CHECKED_META}
            new_meta.update(meta_updates)
            new_meta.update({k: "" for k in CLEARED_META})
            new_meta.update({"creationDate": meta.get("creationDate") or "", "modDate": meta.get("modDate") or ""})
            doc.set_metadata(new_meta)
            doc.del_xml_metadata()
        if opt(options, "annotations"):
            for name in doc.embfile_names():
                doc.embfile_del(name)
            remove_javascript(doc)
            doc.scrub(attached_files=True, embedded_files=True, javascript=True, thumbnails=True,
                      clean_pages=False, hidden_text=False, metadata=False, redactions=False,
                      redact_images=0, remove_links=False, reset_fields=False, reset_responses=False,
                      xml_metadata=False)

        target.parent.mkdir(parents=True, exist_ok=True)
        doc.save(target, garbage=4, deflate=True, encryption=pymupdf.PDF_ENCRYPT_NONE)

        notes = [f"{sum(len(v) for v in boxes.values())} boxes on {len(boxes)} page{'s' if len(boxes) != 1 else ''}"]
        if unlabeled:
            notes.append(f"{unlabeled} box{'es' if unlabeled != 1 else ''} too small for a label")
        notes.append(self.self_check(target, replaced_values))
        return notes

    @staticmethod
    def self_check(path: Path, values: Dict[str, int]) -> str:
        """Read the written file back and look for every replaced value."""
        if not values:
            return "self-check: nothing to check"
        out = pymupdf.open(path)
        texts = [p.get_text("text", flags=FLAGS) for p in out]
        texts += [w.field_value for p in out for w in p.widgets() if isinstance(w.field_value, str)]
        texts += [l.get("uri", "") for p in out for l in p.get_links()]
        texts += [e[1] for e in out.get_toc()] + [v for v in (out.metadata or {}).values() if isinstance(v, str)]
        texts += [a.info.get("content", "") for p in out for a in p.annots()]
        haystack = " ".join(" ".join(t.split()) for t in texts if t).lower()
        left = [v for v in values if re.search(r"(?<!\w)" + re.escape(v.lower()) + r"(?!\w)", haystack)]
        out.close()
        if left:
            return (f"WARNING self-check: {len(left)} of {len(values)} replaced values still readable "
                    "(expected only if you switched single occurrences off)")
        return f"self-check OK: none of the {len(values)} replaced values is readable in the output"


def remove_javascript(doc: pymupdf.Document) -> None:
    """Remove document-level scripts: open action, named scripts and additional actions."""
    def drop(xref: int, key: str) -> None:
        if doc.xref_get_key(xref, key)[0] != "null":   # only touch keys that exist
            doc.xref_set_key(xref, key, "null")

    cat = doc.pdf_catalog()
    kind, value = doc.xref_get_key(cat, "OpenAction")
    if kind != "null" and "JavaScript" in value:
        drop(cat, "OpenAction")
    drop(cat, "AA")
    kind, names = doc.xref_get_key(cat, "Names")
    if kind == "xref":
        drop(int(names.split()[0]), "JavaScript")
    elif kind == "dict":
        drop(cat, "Names/JavaScript")
    for page in doc:
        drop(page.xref, "AA")


def _shrink(rect: pymupdf.Rect) -> pymupdf.Rect:
    dy = rect.height * 0.2
    return pymupdf.Rect(rect.x0 + 0.3, rect.y0 + dy, rect.x1 - 0.3, rect.y1 - dy)


def _baseline(rect: pymupdf.Rect, size: float) -> pymupdf.Point:
    """Start point for a label vertically centred in rect."""
    return pymupdf.Point(rect.x0 + 0.75, rect.y0 + (rect.height + size * 0.7) / 2)


def _pages(nums: List[int]) -> str:
    return ", ".join(map(str, nums[:10])) + ("…" if len(nums) > 10 else "")
