"""Fast unit tests — no language models needed."""

from pathlib import Path

import pytest

from anonymizer import scanner
from anonymizer.adapters import adapter_for
from anonymizer.adapters.base import Replacement, apply_replacements
from anonymizer.adapters.text import TextAdapter, chunk_lines
from anonymizer.engine.analyzer import Candidate, resolve_overlaps
from anonymizer.engine.recognizers_nl import bsn_is_valid


# ---------------------------------------------------------------- BSN
@pytest.mark.parametrize("bsn,ok", [
    ("123456782", True), ("111222333", True), ("123.456.782", True),
    ("123456789", False), ("000000000", False), ("12345678", False),
])
def test_bsn_checksum(bsn, ok):
    assert bsn_is_valid(bsn) is ok


# ---------------------------------------------------------------- replacements & overlaps
def test_apply_replacements_back_to_front():
    text = "Jan woont in Utrecht."
    out = apply_replacements(text, [Replacement(0, 3, "<PERSON>"), Replacement(13, 20, "<LOCATION>")])
    assert out == "<PERSON> woont in <LOCATION>."


def test_apply_replacements_rejects_overlap():
    with pytest.raises(ValueError):
        apply_replacements("abcdef", [Replacement(0, 4, "x"), Replacement(2, 5, "y")])


def test_pattern_beats_ner_on_overlap():
    email_ner = Candidate(0, 14, "PERSON", 0.85, ner=True)
    email_pat = Candidate(0, 14, "EMAIL_ADDRESS", 1.0, ner=False)
    phone_ner = Candidate(20, 31, "DATE_TIME", 0.85, ner=True)
    phone_pat = Candidate(20, 31, "PHONE_NUMBER", 0.4, ner=False)
    kept = resolve_overlaps([email_ner, email_pat, phone_ner, phone_pat])
    assert [c.entity_type for c in kept] == ["EMAIL_ADDRESS", "PHONE_NUMBER"]


# ---------------------------------------------------------------- text adapter
def test_chunks_rejoin_exactly():
    text = "line\r\n" * 5000 + "end"
    chunks = chunk_lines(text, size=1000)
    assert len(chunks) > 1 and "".join(chunks) == text


def test_text_roundtrip_keeps_encoding_and_crlf(tmp_path: Path):
    src = tmp_path / "in.txt"
    src.write_bytes("Café Müller\r\nBel Jan.\r\n".encode("cp1252"))
    adapter = TextAdapter()
    doc = adapter.extract(src)
    seg = doc.segments[0]
    start = seg.index("Jan")
    out = tmp_path / "out.txt"
    adapter.write(doc, out, {0: [Replacement(start, start + 3, "<PERSON>")]}, {})
    assert out.read_bytes() == "Café Müller\r\nBel <PERSON>.\r\n".encode(doc.state["encoding"])
    assert b"\r\n" in out.read_bytes()


def test_utf8_bom_preserved(tmp_path: Path):
    src = tmp_path / "bom.md"
    src.write_bytes(b"\xef\xbb\xbf# Titel\n")
    adapter = TextAdapter()
    doc = adapter.extract(src)
    adapter.write(doc, tmp_path / "o.md", {}, {})
    assert (tmp_path / "o.md").read_bytes() == src.read_bytes()


# ---------------------------------------------------------------- scanner
def test_scan_mirrors_structure_and_skips_target(tmp_path: Path):
    src = tmp_path / "src"
    (src / "a" / "b").mkdir(parents=True)
    (src / "top.txt").write_text("x")
    (src / "a" / "b" / "deep.md").write_text("x")
    (src / ".hidden.txt").write_text("x")
    (src / ".git").mkdir()
    (src / ".git" / "cfg.txt").write_text("x")
    tgt = src / "out"  # target inside source must be skipped
    tgt.mkdir()
    (tgt / "anonym_top.txt").write_text("x")

    files = list(scanner.scan(src, tgt))
    assert sorted(f.name for f in files) == ["deep.md", "top.txt"]
    deep = next(f for f in files if f.name == "deep.md")
    out = scanner.target_path(src, tgt, deep, adapter_for(deep).output_name(deep))
    assert out == tgt / "a" / "b" / "anonym_deep.md"


def test_conflict_policies(tmp_path: Path):
    p = tmp_path / "anonym_x.txt"
    p.write_text("old")
    assert scanner.resolve_conflict(p, "overwrite") == p
    assert scanner.resolve_conflict(p, "skip") is None
    assert scanner.resolve_conflict(p, "number").name == "anonym_x (2).txt"


def test_validate_folders(tmp_path: Path):
    assert scanner.validate_folders(str(tmp_path), str(tmp_path))  # same folder → error
    assert scanner.validate_folders(str(tmp_path / "nope"), str(tmp_path / "t"))
    assert scanner.validate_folders(str(tmp_path), str(tmp_path / "t")) == []


def test_name_parts():
    from anonymizer.engine.run import name_parts
    assert name_parts("Jan de Vries") == ["de Vries", "Jan", "Vries"]
    assert name_parts("Fatima El Amrani") == ["El Amrani", "Fatima", "Amrani"]
    assert name_parts("Emily") == []
