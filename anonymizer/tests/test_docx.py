"""Word adapter tests — no language models needed.

The sample files were made with LibreOffice from tests/fixtures/dossier.fodt and contain
a comment, tracked changes (a deleted old address), a footnote, header/footer, a table,
a mailto link, a name split over a bold and a normal run, and author/title properties."""

import shutil
import zipfile
from pathlib import Path

import pytest
from lxml import etree

from anonymizer.adapters.base import Replacement
from anonymizer.adapters.doc import DocAdapter, find_soffice
from anonymizer.adapters.docx import DocxAdapter

SAMPLES = Path(__file__).parent.parent / "examples" / "sample_docs" / "nl"
DOCX = SAMPLES / "dossier_intake.docx"
DOC = SAMPLES / "oud_dossier.doc"
ALL_ON = {}  # missing key = option on


def all_xml(path: Path) -> str:
    with zipfile.ZipFile(path) as z:
        parts = {n: z.read(n) for n in z.namelist() if n.endswith((".xml", ".rels"))}
    for name, data in parts.items():
        etree.fromstring(data)  # every part must still be well-formed XML
    return "\n".join(d.decode("utf-8") for d in parts.values())


def test_extract_segments_and_cleaning():
    doc = DocxAdapter().extract(DOCX, ALL_ON)
    text = "\n".join(doc.segments)
    labels = set(doc.labels)
    # Split runs read as one sentence
    assert "De cliënt Jan de Vries (BSN 123456782) is doorverwezen door zijn huisarts." in doc.segments
    # Tracked deletion accepted → old address gone; insertion kept
    assert "Kerkstraat" not in text and "Oudegracht 12" in text
    # Comment removed
    assert "Fatima" not in text
    assert {"header", "footer", "footnote", "body · table", "link target", "properties · title"} <= labels
    assert "Sanne Bakker" in doc.hints  # author name to search for in the text
    assert any("removed 1 comment" in n for n in doc.notes)
    assert any("accepted" in n for n in doc.notes)


def test_write_replaces_across_runs_and_cleans_package(tmp_path: Path):
    adapter = DocxAdapter()
    doc = adapter.extract(DOCX, ALL_ON)
    reps = {}
    for i, seg in enumerate(doc.segments):
        for value, tag in [("Jan de Vries", "<PERSON_1>"), ("jan.devries@example.nl", "<EMAIL_1>"),
                           ("123456782", "<BSN_1>"), ("Pieter Jansen", "<PERSON_2>"),
                           ("Sanne Bakker", "<PERSON_3>")]:
            start = seg.find(value)
            if start >= 0:
                reps.setdefault(i, []).append(Replacement(start, start + len(value), tag))
    out = tmp_path / "anonym.docx"
    adapter.write(doc, out, reps, ALL_ON)

    xml = all_xml(out)
    for secret in ["Jan de Vries", "Vries", "jan.devries", "123456782", "Pieter Jansen",
                   "Sanne", "Fatima", "Kerkstraat", "w:commentReference", "w:del ", "w:ins "]:
        assert secret not in xml, secret
    assert "&lt;PERSON_1&gt;" in xml and "mailto:&lt;EMAIL_1&gt;" in xml
    with zipfile.ZipFile(out) as z:
        names = z.namelist()
    assert "word/comments.xml" not in names
    with zipfile.ZipFile(out) as z:
        assert "comments" not in z.read("[Content_Types].xml").decode()
        assert "comments" not in z.read("word/_rels/document.xml.rels").decode()


def test_options_off_keep_content():
    doc = DocxAdapter().extract(DOCX, {"comments": False, "tracked_changes": False, "metadata": False,
                                       "headers_footers": False, "footnotes": False})
    labels = set(doc.labels)
    assert "comment" in labels                      # comments kept → their text is checked
    assert "header" not in labels and "footnote" not in labels
    assert any("not checked" in n for n in doc.notes)
    assert any(n.startswith("WARNING tracked deletions") for n in doc.notes)
    assert not any(label.startswith("properties") for label in labels)


@pytest.mark.skipif(find_soffice() is None, reason="LibreOffice not installed")
def test_doc_is_converted(tmp_path: Path):
    adapter = DocAdapter()
    assert adapter.output_name(DOC) == "anonym_oud_dossier.docx"
    src = tmp_path / "oud dossier.doc"          # spaces in names must work
    shutil.copy(DOC, src)
    doc = adapter.extract(src, ALL_ON)
    assert any("Jan de Vries" in s for s in doc.segments)
    assert doc.notes[0].startswith("converted .doc")
    out = tmp_path / "anonym.docx"
    adapter.write(doc, out, {}, ALL_ON)
    assert "Fatima" not in all_xml(out)
