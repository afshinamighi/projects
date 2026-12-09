"""PDF adapter tests — no language models needed.

projectverslag.pdf is built by tests/fixtures/make_pdf.py: two columns, a name wrapped over
two lines, invisible text, a form field, a mailto link, a sticky note, a rotated page,
a scanned (image-only) page, bookmarks, XMP metadata, an attachment and JavaScript."""

import shutil
from pathlib import Path

import pytest

pymupdf = pytest.importorskip("pymupdf")

from anonymizer.adapters.base import Replacement, SkipFile  # noqa: E402
from anonymizer.adapters.pdf import PdfAdapter, label_fontsize  # noqa: E402

SAMPLES = Path(__file__).parent.parent / "examples" / "sample_docs" / "nl"
PDF = SAMPLES / "projectverslag.pdf"
LOCKED = SAMPLES / "projectverslag_beveiligd.pdf"
VALUES = [("Annemarie Visser", "<PERSON_1>"), ("Willem Hendriks", "<PERSON_2>"),
          ("annemarie.visser@example.nl", "<EMAIL_1>"), ("123456782", "<NL_BSN_1>"),
          ("Groningen", "<LOCATION_1>"), ("NL91ABNA0417164300", "<IBAN_CODE_1>"),
          ("06-98765432", "<PHONE_1>"), ("Annemarie", "<PERSON_3>"), ("Visser", "<PERSON_4>")]


def replacements_for(doc, values=VALUES):
    reps = {}
    for i, seg in enumerate(doc.segments):
        for value, tag in values:
            start = 0
            while (k := seg.find(value, start)) >= 0:
                if not any(r.start < k + len(value) and r.end > k for r in reps.get(i, [])):
                    reps.setdefault(i, []).append(Replacement(k, k + len(value), tag))
                start = k + len(value)
    return reps


def everything_readable(path: Path) -> str:
    d = pymupdf.open(path)
    parts = [p.get_text() for p in d]
    parts += [w.field_value or "" for p in d for w in p.widgets()]
    parts += [link.get("uri") or "" for p in d for link in p.get_links()]
    parts += [a.info.get("content", "") + a.info.get("title", "") for p in d for a in p.annots()]
    parts += [e[1] for e in d.get_toc()] + [str(v) for v in d.metadata.values()]
    parts += [d.get_xml_metadata() or ""] + d.embfile_names()
    parts += [d.xref_object(x, compressed=False) for x in range(1, d.xref_length()) if not d.xref_is_stream(x)]
    return "\n".join(parts)


def test_extract_finds_all_places():
    doc = PdfAdapter().extract(PDF, {})
    by_label = {}
    for seg, label in zip(doc.segments, doc.labels):
        by_label.setdefault(label, []).append(seg)
    assert "Contact: Willem Hendriks" in by_label["page 1"]            # wrapped name read as one
    assert any("123456782" in s for s in by_label["page 1 · invisible text"])
    assert by_label["page 1 · form field"] == ["Annemarie Visser"]
    assert by_label["page 1 · link target"] == ["mailto:annemarie.visser@example.nl"]
    assert "Projectverslag Annemarie Visser" in by_label["bookmark"]
    assert by_label["properties · title"] == ["Verslag Annemarie Visser"]
    assert any("verklaring van Annemarie Visser" in s for s in by_label["page 2"])   # rotated page
    assert not any("Annemarie Visser" == s for s in by_label["page 1"])  # field text not duplicated as page text
    assert any("page 3 looks scanned" in n for n in doc.notes)
    assert any("removed 1 annotation" in n for n in doc.notes)
    assert "Pieter Jansen" in doc.hints                                   # author + annotation author


def test_password_protected_is_skipped():
    with pytest.raises(SkipFile):
        PdfAdapter().extract(LOCKED, {})


def test_write_redacts_everything(tmp_path: Path):
    adapter = PdfAdapter()
    doc = adapter.extract(PDF, {})
    out = tmp_path / "anonym.pdf"
    notes = adapter.write(doc, out, replacements_for(doc), {})
    assert any(n.startswith("self-check OK") for n in notes), notes

    text = everything_readable(out)
    for secret in ["Annemarie", "Visser", "Willem", "Hendriks", "123456782", "NL91ABNA0417164300",
                   "06-98765432", "Groningen", "Pieter Jansen", "contacten.txt", "app.alert", "JavaScript"]:
        assert secret not in text, secret
    assert "<PERSON_1>" in text and "<IBAN_CODE_1>" in text

    d = pymupdf.open(out)
    assert d.embfile_names() == [] and list(d[0].annots()) == []
    assert d[0].widgets() and next(d[0].widgets()).field_value == "<PERSON_1>"      # form stays fillable
    assert d.get_toc()[0][1] == "Projectverslag <PERSON_1>"
    assert d.metadata["author"] == "" and d.metadata["title"] == "Verslag <PERSON_1>"
    assert not d.get_xml_metadata()
    # Line art next to redacted text survives (grey frame around the columns)
    assert any(abs(dr["rect"].width - 499) < 2 for dr in d[0].get_drawings())


def test_rotated_page_box_covers_the_name(tmp_path: Path):
    adapter = PdfAdapter()
    doc = adapter.extract(PDF, {})
    page2 = pymupdf.open(PDF)[1]
    name_rect = page2.search_for("Annemarie Visser")[0]   # PyMuPDF text/drawing coordinates are unrotated
    out = tmp_path / "anonym.pdf"
    adapter.write(doc, out, replacements_for(doc), {})
    boxes = [dr["rect"] for dr in pymupdf.open(out)[1].get_drawings() if dr.get("fill") == (0.0, 0.0, 0.0)]
    assert any(b.intersects(name_rect) and abs(b & name_rect) > 0.5 * abs(name_rect) for b in boxes)


def test_invisible_text_removed_without_box(tmp_path: Path):
    adapter = PdfAdapter()
    doc = adapter.extract(PDF, {})
    src_page = pymupdf.open(PDF)[0]
    hidden = [pymupdf.Rect(b["bbox"]) for b in src_page.get_text("dict")["blocks"]
              if b.get("lines") and "Verborgen" in "".join(s["text"] for l in b["lines"] for s in l["spans"])][0]
    out = tmp_path / "anonym.pdf"
    adapter.write(doc, out, replacements_for(doc), {})
    page = pymupdf.open(out)[0]
    assert "123456782" not in page.get_text()
    assert not any(dr["rect"].intersects(hidden) for dr in page.get_drawings() if dr.get("fill") == (0.0, 0.0, 0.0))


def test_options_off(tmp_path: Path):
    doc = PdfAdapter().extract(PDF, {"comments": False, "annotations": False, "metadata": False})
    labels = set(doc.labels)
    assert "page 1 · annotation" in labels           # comments kept → their text is checked
    assert "bookmark" not in labels and "page 1 · form field" not in labels
    assert not any(label.startswith("properties") for label in labels)
    assert any("not checked (option off)" in n for n in doc.notes)


def test_label_fits_or_is_dropped():
    assert label_fontsize("<PERSON_1>", pymupdf.Rect(0, 0, 80, 12)) > 4
    assert label_fontsize("<PERSON_1>", pymupdf.Rect(0, 0, 12, 12)) < 4   # "Jan"-sized box: no label


def test_spaces_in_file_name(tmp_path: Path):
    src = tmp_path / "project verslag.pdf"
    shutil.copy(PDF, src)
    doc = PdfAdapter().extract(src, {})
    PdfAdapter().write(doc, tmp_path / "anonym project verslag.pdf", {}, {})
    assert (tmp_path / "anonym project verslag.pdf").exists()
