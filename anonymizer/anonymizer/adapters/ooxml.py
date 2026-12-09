"""Helpers for Office Open XML packages (.docx, later .xlsx/.pptx): a zip of XML parts
linked by relationship files. Parts are edited in memory; untouched parts are copied
byte for byte when the package is saved."""

from __future__ import annotations

import posixpath
import re
import zipfile
from pathlib import Path
from typing import Dict, List, Optional

from lxml import etree

NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
    "ct": "http://schemas.openxmlformats.org/package/2006/content-types",
    "cp": "http://schemas.openxmlformats.org/package/2006/metadata/core-properties",
    "dc": "http://purl.org/dc/elements/1.1/",
    "ep": "http://schemas.openxmlformats.org/officeDocument/2006/extended-properties",
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
    "pic": "http://schemas.openxmlformats.org/drawingml/2006/picture",
}
REL_BASE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"

# Hardened parser: no network access, no entity expansion.
PARSER = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=True, remove_blank_text=False)


def q(prefixed: str) -> str:
    """'w:t' -> '{namespace}t'"""
    prefix, local = prefixed.split(":")
    return f"{{{NS[prefix]}}}{local}"


def rel_type(rel: etree._Element) -> str:
    """Last part of a relationship type URI, e.g. 'comments', 'hyperlink'."""
    return rel.get("Type", "").rsplit("/", 1)[-1]


def rels_path(part: str) -> str:
    d, name = posixpath.split(part)
    return posixpath.join(d, "_rels", name + ".rels")


def resolve(source_part: str, target: str) -> str:
    if target.startswith("/"):
        return target.lstrip("/")
    return posixpath.normpath(posixpath.join(posixpath.dirname(source_part), target))


class Package:
    """An OOXML zip package with lazily parsed XML parts."""

    def __init__(self, path: Path):
        with zipfile.ZipFile(path) as zf:
            self.infos = zf.infolist()
            self.raw: Dict[str, bytes] = {i.filename: zf.read(i.filename) for i in self.infos}
        self.trees: Dict[str, etree._ElementTree] = {}
        self.removed: set = set()

    # --------------------------------------------------------------- access
    def has(self, name: str) -> bool:
        return name in self.raw and name not in self.removed

    def xml(self, name: str) -> Optional[etree._Element]:
        if not self.has(name):
            return None
        if name not in self.trees:
            self.trees[name] = etree.ElementTree(etree.fromstring(self.raw[name], PARSER))
        return self.trees[name].getroot()

    def rels(self, part: str) -> List[etree._Element]:
        root = self.xml(rels_path(part))
        return [] if root is None else list(root.findall(q("rel:Relationship")))

    def related(self, part: str, *types: str) -> List[str]:
        """Internal parts related to `part` with the given relationship types."""
        out = []
        for rel in self.rels(part):
            if rel_type(rel) in types and rel.get("TargetMode") != "External":
                target = resolve(part, rel.get("Target", ""))
                if self.has(target):
                    out.append(target)
        return out

    def main_part(self) -> str:
        for rel in self.rels(""):  # package-level rels live in _rels/.rels
            if rel_type(rel) == "officeDocument":
                return resolve("", rel.get("Target", ""))
        raise ValueError("Not an Office document (no main part)")

    def names(self, pattern: str) -> List[str]:
        rx = re.compile(pattern)
        return [n for n in self.raw if n not in self.removed and rx.match(n)]

    # --------------------------------------------------------------- changes
    def remove_part(self, part: str) -> None:
        """Remove a part, its own rels, every relationship pointing at it and its content-type override."""
        if part not in self.raw:
            return
        self.removed.add(part)
        self.removed.add(rels_path(part))
        for rels_name in [n for n in self.raw if n.endswith(".rels") and n not in self.removed]:
            source = self._source_of(rels_name)
            root = self.xml(rels_name)
            for rel in list(root):
                if rel.get("TargetMode") != "External" and resolve(source, rel.get("Target", "")) == part:
                    root.remove(rel)
        ct = self.xml("[Content_Types].xml")
        if ct is not None:
            for o in ct.findall(q("ct:Override")):
                if o.get("PartName", "").lstrip("/") == part:
                    ct.remove(o)

    @staticmethod
    def _source_of(rels_name: str) -> str:
        d, name = posixpath.split(rels_name)          # word/_rels, document.xml.rels
        return posixpath.join(posixpath.dirname(d), name[: -len(".rels")]) if name != ".rels" else ""

    def save(self, target: Path) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
            for info in self.infos:
                name = info.filename
                if name in self.removed:
                    continue
                if name in self.trees:
                    data = etree.tostring(self.trees[name], xml_declaration=True, encoding="UTF-8", standalone=True)
                else:
                    data = self.raw[name]
                zi = zipfile.ZipInfo(name, date_time=info.date_time)
                zi.compress_type = zipfile.ZIP_STORED if info.compress_type == zipfile.ZIP_STORED else zipfile.ZIP_DEFLATED
                zi.external_attr = info.external_attr
                zf.writestr(zi, data)
