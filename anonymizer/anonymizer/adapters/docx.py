"""Word .docx adapter.

What is checked (each paragraph is one segment, also when its text is split over
differently formatted runs):
  body text, tables, text boxes, headers/footers, footnotes/endnotes, document
  properties (title, subject, …), image alt text and hyperlink targets.

Hidden data handled before detection, following the run's options:
  tracked_changes  → all changes accepted (deleted text is gone, not just hidden)
  comments         → comments removed (with their anchors, authors and reply data)
  metadata         → author / last modified by / company / manager emptied,
                     custom properties, thumbnail, template path and document variables removed,
                     comment and revision author names replaced
  hidden_content   → hidden text (w:vanish) removed
Options that are switched off leave that content untouched (and unanonymized).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from lxml import etree

from .base import Adapter, ExtractedDoc, Replacement, apply_replacements
from .ooxml import Package, q, rel_type

W_P = q("w:p")
TEXT_TAGS = {q("w:t")}
FIXED_TAGS = {q("w:tab"): "\t", q("w:ptab"): "\t", q("w:br"): "\n", q("w:cr"): "\n", q("w:noBreakHyphen"): "-"}
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"

CORE_TEXT_FIELDS = ["dc:title", "dc:subject", "dc:description", "cp:keywords", "cp:category"]
CORE_CLEAR_FIELDS = ["dc:creator", "cp:lastModifiedBy"]
APP_CLEAR_FIELDS = ["ep:Company", "ep:Manager", "ep:HyperlinkBase"]


def opt(options: Dict[str, bool], key: str) -> bool:
    return options.get(key, True)  # hidden-data options are on unless switched off


# ------------------------------------------------------------------ segments
@dataclass
class Piece:
    start: int
    end: int
    el: etree._Element
    editable: bool


@dataclass
class ParaSegment:
    pieces: List[Piece] = field(default_factory=list)

    def apply(self, reps: List[Replacement]) -> None:
        for r in sorted(reps, key=lambda r: r.start, reverse=True):
            overlap = [p for p in self.pieces if p.start < r.end and p.end > r.start]
            first = next((p for p in overlap if p.editable), None)
            if first is None:
                continue
            for p in overlap:
                ls, le = max(r.start, p.start) - p.start, min(r.end, p.end) - p.start
                if p.editable:
                    text = p.el.text or ""
                    p.el.text = text[:ls] + (r.text if p is first else "") + text[le:]
                    p.el.set(XML_SPACE, "preserve")
                elif p.el.getparent() is not None:
                    p.el.getparent().remove(p.el)   # e.g. a tab inside a replaced name


@dataclass
class TextSegment:
    """Whole text of one element (document properties)."""
    el: etree._Element

    def apply(self, reps, original: str) -> None:
        self.el.text = apply_replacements(original, reps)


@dataclass
class AttrSegment:
    """One attribute value (alt text, hyperlink target)."""
    el: etree._Element
    attr: str

    def apply(self, reps, original: str) -> None:
        self.el.set(self.attr, apply_replacements(original, reps))


def _owner(el: etree._Element) -> Optional[etree._Element]:
    return next(el.iterancestors(W_P), None)


def paragraph_segment(p: etree._Element) -> Tuple[str, ParaSegment]:
    seg, parts, pos = ParaSegment(), [], 0
    for el in p.iter():
        if el.tag in TEXT_TAGS:
            text, editable = el.text or "", True
        elif el.tag in FIXED_TAGS:
            text, editable = FIXED_TAGS[el.tag], False
        else:
            continue
        if _owner(el) is not p:   # belongs to a nested paragraph (text box)
            continue
        seg.pieces.append(Piece(pos, pos + len(text), el, editable))
        parts.append(text)
        pos += len(text)
    return "".join(parts), seg


def _where(p: etree._Element, base: str) -> str:
    tags = {a.tag for a in p.iterancestors()}
    if q("w:txbxContent") in tags:
        return f"{base} · text box"
    if q("w:tbl") in tags:
        return f"{base} · table"
    return base


# ------------------------------------------------------------------ cleaning
def _unwrap(el: etree._Element) -> None:
    parent = el.getparent()
    idx = parent.index(el)
    for child in list(el):
        parent.insert(idx, child)
        idx += 1
    parent.remove(el)


def _remove(el: etree._Element) -> None:
    if el.getparent() is not None:
        el.getparent().remove(el)


def accept_tracked_changes(root: etree._Element) -> int:
    n = 0
    for tr in list(root.iter(q("w:tr"))):  # deleted table rows
        trpr = tr.find(q("w:trPr"))
        if trpr is not None and trpr.find(q("w:del")) is not None:
            _remove(tr)
            n += 1
    for tag in ("w:del", "w:moveFrom"):
        for el in list(root.iter(q(tag))):
            _remove(el)   # deleted content (or a deletion marker on a paragraph mark)
            n += 1
    for tag in ("w:ins", "w:moveTo"):
        for el in list(root.iter(q(tag))):
            parent = el.getparent()
            if parent is not None and parent.tag in (q("w:rPr"), q("w:trPr"), q("w:tcPr")):
                _remove(el)
            else:
                _unwrap(el)
            n += 1
    for tag in ("w:rPrChange", "w:pPrChange", "w:sectPrChange", "w:tblPrChange", "w:tcPrChange",
                "w:trPrChange", "w:tblGridChange", "w:numberingChange", "w:cellIns", "w:cellDel",
                "w:moveFromRangeStart", "w:moveFromRangeEnd", "w:moveToRangeStart", "w:moveToRangeEnd"):
        for el in list(root.iter(q(tag))):
            _remove(el)
            n += 1
    return n


def remove_comment_anchors(root: etree._Element) -> int:
    n = 0
    for tag in ("w:commentRangeStart", "w:commentRangeEnd"):
        for el in list(root.iter(q(tag))):
            _remove(el)
    for ref in list(root.iter(q("w:commentReference"))):
        run = ref.getparent()
        _remove(ref)
        n += 1
        if run is not None and run.tag == q("w:r") and all(c.tag == q("w:rPr") for c in run):
            _remove(run)
    return n


def remove_hidden_text(root: etree._Element) -> int:
    n = 0
    for vanish in list(root.iter(q("w:vanish"))):
        rpr = vanish.getparent()
        run = rpr.getparent() if rpr is not None else None
        if rpr is not None and rpr.tag == q("w:rPr") and run is not None and run.tag == q("w:r"):
            _remove(run)
            n += 1
    return n


GENERIC_AUTHORS = {"", "author", "unknown", "user", "gebruiker", "auteur", "administrator", "admin",
                   "microsoft office user", "windows user", "microsoft-gebruiker", "office"}


def author_names(pkg: Package, parts: List[str]) -> List[str]:
    """Real names found in authorship metadata (properties, comments, revisions)."""
    names = []
    core = pkg.xml("docProps/core.xml")
    if core is not None:
        names += [el.text or "" for f in CORE_CLEAR_FIELDS for el in core.findall(q(f))]
    for part in parts:
        root = pkg.xml(part)
        if root is not None:
            names += [el.get(q("w:author")) or "" for el in root.iter() if el.get(q("w:author"))]
    cleaned = [" ".join(n.split()) for n in names]
    return [n for n in dict.fromkeys(cleaned) if n.lower() not in GENERIC_AUTHORS and len(n) >= 3]


def anonymize_authors(root: etree._Element) -> None:
    for el in root.iter():
        if el.get(q("w:author")) is not None:
            el.set(q("w:author"), "Author")
        if el.get(q("w:initials")) is not None:
            el.set(q("w:initials"), "A")


# ------------------------------------------------------------------ adapter
class DocxAdapter(Adapter):
    name = "docx"
    extensions = (".docx",)

    def extract(self, path: Path, options: Dict[str, bool] | None = None) -> ExtractedDoc:
        options = options or {}
        pkg = Package(path)
        main = pkg.main_part()
        notes: List[str] = []
        segments: List[str] = []
        labels: List[str] = []
        locators: list = []

        def add(text: str, locator, label: str) -> None:
            if text.strip():
                segments.append(text)
                labels.append(label)
                locators.append(locator)

        # Which parts hold text, and which to skip / remove.
        text_parts: List[Tuple[str, str]] = [(main, "body")]
        for kind, option, label in (("header", "headers_footers", "header"), ("footer", "headers_footers", "footer"),
                                    ("footnotes", "footnotes", "footnote"), ("endnotes", "footnotes", "endnote")):
            for part in pkg.related(main, kind):
                if opt(options, option):
                    text_parts.append((part, label))
        skipped = [k for k, o in (("headers/footers", "headers_footers"), ("footnotes", "footnotes")) if not opt(options, o)]
        if skipped:
            notes.append(f"not checked (option off): {', '.join(skipped)}")
        for part in pkg.related(main, "glossaryDocument"):
            text_parts.append((part, "building blocks"))

        comment_parts = pkg.related(main, "comments")
        hints = author_names(pkg, [p for p, _ in text_parts] + comment_parts)
        if opt(options, "comments"):
            n = sum(remove_comment_anchors(pkg.xml(p)) for p, _ in text_parts)
            for part in comment_parts + pkg.related(main, "commentsExtended", "commentsIds",
                                                    "commentsExtensible", "people"):
                pkg.remove_part(part)
            if n:
                notes.append(f"removed {n} comment{'s' if n != 1 else ''}")
        else:
            text_parts += [(p, "comment") for p in comment_parts]

        changes = 0
        for part, _ in text_parts:
            root = pkg.xml(part)
            if opt(options, "tracked_changes"):
                changes += accept_tracked_changes(root)
            if opt(options, "hidden_content"):
                hidden = remove_hidden_text(root)
                if hidden:
                    notes.append(f"removed {hidden} hidden text runs")
            if opt(options, "metadata"):
                anonymize_authors(root)
            for binding in list(root.iter(q("w:dataBinding"))):  # content controls re-filled from customXml
                _remove(binding)
        if changes:
            notes.append(f"accepted {changes} tracked changes")
        if not opt(options, "tracked_changes") and any(next(pkg.xml(p).iter(q("w:delText")), None) is not None
                                                      for p, _ in text_parts):
            notes.append("WARNING tracked deletions kept and not checked (option off)")
        settings = pkg.related(main, "settings")
        for part in settings:
            root = pkg.xml(part)
            if opt(options, "tracked_changes"):
                for el in list(root.iter(q("w:trackRevisions"))):
                    _remove(el)
            if opt(options, "metadata"):
                for tag in ("w:attachedTemplate", "w:docVars"):
                    for el in list(root.iter(q(tag))):
                        _remove(el)

        # Paragraphs
        for part, label in text_parts:
            for p in pkg.xml(part).iter(W_P):
                text, seg = paragraph_segment(p)
                add(text, ("para", seg), _where(p, label))
            for el in pkg.xml(part).iter(q("wp:docPr"), q("pic:cNvPr")):  # image alt text
                for attr in ("descr", "title"):
                    if el.get(attr):
                        add(el.get(attr), ("attr", AttrSegment(el, attr)), "image alt text")
            for rel in pkg.rels(part):  # hyperlink targets (e.g. mailto:…)
                if rel_type(rel) == "hyperlink" and rel.get("Target"):
                    add(rel.get("Target"), ("attr", AttrSegment(rel, "Target")), "link target")

        # Document properties
        if opt(options, "metadata"):
            core = pkg.xml("docProps/core.xml")
            if core is not None:
                for f in CORE_CLEAR_FIELDS:
                    for el in core.findall(q(f)):
                        el.text = ""
                for f in CORE_TEXT_FIELDS:
                    for el in core.findall(q(f)):
                        add(el.text or "", ("text", TextSegment(el)), f"properties · {f.split(':')[1]}")
            app = pkg.xml("docProps/app.xml")
            if app is not None:
                for f in APP_CLEAR_FIELDS:
                    for el in app.findall(q(f)):
                        el.text = ""
                for f in ("ep:TitlesOfParts", "ep:HeadingPairs"):  # may repeat the title
                    for el in app.findall(q(f)):
                        app.remove(el)
            for part in pkg.names(r"^docProps/custom\.xml$") + pkg.names(r"^docProps/thumbnail\."):
                pkg.remove_part(part)
            notes.append("cleared document properties")
        else:
            notes.append("document properties kept (option off)")

        images = len(pkg.names(r"^word/media/"))
        if images:
            notes.append(f"WARNING {images} image{'s' if images != 1 else ''} not checked (text in images needs OCR)")
        embedded = len(pkg.names(r"^word/embeddings/"))
        if embedded:
            notes.append(f"WARNING {embedded} embedded object{'s' if embedded != 1 else ''} not checked")

        return ExtractedDoc(segments=segments, labels=labels, notes=notes, hints=hints,
                            state={"package": pkg, "locators": locators, "text_parts": [p for p, _ in text_parts]})

    def write(self, doc: ExtractedDoc, target: Path, replacements: Dict[int, List[Replacement]],
              options: Dict[str, bool]) -> List[str]:
        pkg: Package = doc.state["package"]
        mapping: Dict[str, str] = {}
        for idx, reps in replacements.items():
            original = doc.segments[idx]
            for r in reps:
                mapping.setdefault(original[r.start:r.end], r.text)
            kind, loc = doc.state["locators"][idx]
            if kind == "para":
                loc.apply(reps)
            else:
                loc.apply(reps, original)
        swept = self._sweep(pkg, doc.state["text_parts"], mapping)
        pkg.save(target)
        return [f"field codes cleaned: {swept}"] if swept else []

    @staticmethod
    def _sweep(pkg: Package, text_parts: List[str], mapping: Dict[str, str]) -> int:
        """Safety net: replace approved values inside field codes and bound data,
        which are not visible text (e.g. HYPERLINK "mailto:…" field instructions)."""
        if not mapping:
            return 0
        keys = sorted(mapping, key=len, reverse=True)
        rx = re.compile("|".join(re.escape(k) for k in keys), re.IGNORECASE)
        lower = {k.lower(): v for k, v in mapping.items()}
        sub = lambda s: rx.subn(lambda m: lower.get(m.group(0).lower(), m.group(0)), s)  # noqa: E731
        count = 0
        for part in text_parts:
            root = pkg.xml(part)
            for el in root.iter(q("w:instrText")):
                if el.text:
                    el.text, n = sub(el.text)
                    count += n
            for el in root.iter(q("w:fldSimple")):
                if el.get(q("w:instr")):
                    new, n = sub(el.get(q("w:instr")))
                    el.set(q("w:instr"), new)
                    count += n
        for part in pkg.names(r"^customXml/item\d+\.xml$"):
            root = pkg.xml(part)
            for el in root.iter():
                if isinstance(el.tag, str) and el.text:
                    el.text, n = sub(el.text)
                    count += n
        return count

