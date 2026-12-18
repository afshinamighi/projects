"""Saved lists and rules applied in a real run (needs spaCy models)."""

from pathlib import Path

import pytest

from anonymizer.engine.analyzer import installed_models
from anonymizer.engine.run import Run, RunConfig
from anonymizer.store import get_store

pytestmark = pytest.mark.skipif(not all(installed_models().values()), reason="needs English and Dutch models")

TEXT = """Dossier ZK2024-117 en ZK2024-118.
Mail info@example.org of jan.devries@example.nl.
Rekening NL91ABNA0417164300. Afspraak aan de Oudegracht.
Website https://example.nl/dossier.
"""
ENTITIES = ["PERSON", "LOCATION", "EMAIL_ADDRESS", "IBAN_CODE", "URL"]


def make_run(tmp_path: Path, **kw) -> Run:
    src = tmp_path / "src"
    src.mkdir(exist_ok=True)
    (src / "dossier.txt").write_text(TEXT, encoding="utf-8")
    cfg = RunConfig(source=str(src), target=str(tmp_path / "out"), languages=["nl"], entities=ENTITIES,
                    threshold=0.35, **kw)
    run = Run(cfg)
    run.scan_and_analyze()
    assert run.state == "review", run.log.since(0)
    return run


def by_value(run):
    return {g.value: g for g in run.groups.values()}


def test_start_states(tmp_path):
    assert {g.status for g in make_run(tmp_path, start_state="approve").groups.values()} == {"approve"}
    assert {g.status for g in make_run(tmp_path, start_state="pending").groups.values()} == {"pending"}


def test_lists_rules_and_thresholds(tmp_path):
    s = get_store()
    s.add("allow", "NL91ABNA0417164300", "IBAN_CODE")               # never replace
    s.add("deny", "Oudegracht", "LOCATION")                          # always replace (model may miss it)
    s.add_rule("Zaaknummer", r"ZK\d{4}-\d{3}", "CASE_ID", "replace", False)
    s.add_rule("Algemeen adres", r"info@example\.org", "", "ignore", True)
    s.set_threshold("URL", 0.99)                                     # URLs score 0.5 → dropped
    run = make_run(tmp_path, start_state="pending")
    groups = by_value(run)

    assert groups["NL91ABNA0417164300"].status == "reject"
    assert groups["NL91ABNA0417164300"].auto == "never-replace list"
    assert groups["Oudegracht"].status == "approve" and groups["Oudegracht"].auto == "always-replace list"
    assert groups["ZK2024-117"].entity_type == "CASE_ID" and groups["ZK2024-118"].auto == "rule: Zaaknummer"
    assert groups["info@example.org"].status == "reject" and groups["info@example.org"].auto.startswith("ignore rule")
    assert groups["jan.devries@example.nl"].status == "pending"      # not covered by lists or rules
    assert not any(g.entity_type == "URL" for g in run.groups.values())


def test_use_saved_off_ignores_everything(tmp_path):
    s = get_store()
    s.add("allow", "NL91ABNA0417164300", "IBAN_CODE")
    s.add_rule("Zaaknummer", r"ZK\d{4}-\d{3}", "CASE_ID", "replace", False)
    groups = by_value(make_run(tmp_path, use_saved=False))
    assert not any(g.auto for g in groups.values())
    assert "ZK2024-117" not in groups


def test_remember_and_learn_on_apply(tmp_path):
    run = make_run(tmp_path, start_state="approve", default_mode="numbered")
    groups = by_value(run)
    decisions = []
    for g in run.groups.values():
        d = {"id": g.id, "status": "approve", "remember": False}
        if g.value == "info@example.org":
            d.update(status="reject", remember=True)
        if g.value == "jan.devries@example.nl":
            d["remember"] = True
        decisions.append(d)
    run.set_decisions(decisions, [])
    run.apply()
    assert run.state == "done"
    s = get_store()
    s.reload()
    assert s.find("allow", "info@example.org", "EMAIL_ADDRESS")
    assert s.find("deny", "jan.devries@example.nl", "EMAIL_ADDRESS")
    assert sum(sum(b["approved"]) + sum(b["rejected"]) for b in s.data.stats.values()) >= 3
    out = (tmp_path / "out" / "anonym_dossier.txt").read_text(encoding="utf-8")
    assert "info@example.org" in out and "jan.devries" not in out
    assert groups["info@example.org"].value in out

    # Next run: remembered decisions are applied automatically
    run2 = make_run(tmp_path, start_state="pending")
    g2 = by_value(run2)
    assert g2["info@example.org"].auto == "never-replace list" and g2["info@example.org"].status == "reject"
    assert g2["jan.devries@example.nl"].auto == "always-replace list"
