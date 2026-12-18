"""Saved lists, rules, CSV import and learning — no language models needed."""

import os

import pytest

from anonymizer.store import Store, get_store, validate_pattern


def test_add_dedupe_and_lists_are_exclusive():
    s = get_store()
    assert s.add("deny", "Jan  de Vries", "PERSON")
    assert not s.add("deny", "jan de vries", "PERSON")         # same value, other spacing/case
    assert s.add("allow", "Jan de Vries", "PERSON")              # newest decision wins…
    assert s.data.deny == []                                     # …and removes it from the other list
    assert s.find("allow", "JAN DE VRIES", "PERSON")
    assert not s.find("allow", "Jan de Vries", "ORGANIZATION")   # allow entries are type-specific


def test_any_type_allow_and_deny_ignores_type():
    s = get_store()
    s.add("allow", "Intake")                                     # default: any type
    assert s.find("allow", "intake", "LOCATION") and s.find("allow", "Intake", "PERSON")
    s.add("deny", "Bakkerij Jansen", "ORGANIZATION")
    assert s.find("deny", "bakkerij jansen", "PERSON")           # always replace, whatever the model says


def test_persisted_privately():
    s = get_store()
    s.add("deny", "Sanne Bakker", "PERSON")
    again = Store(s.path)
    assert again.find("deny", "Sanne Bakker", "PERSON")
    if os.name == "posix":
        assert oct(s.path.stat().st_mode & 0o777) == "0o600"


def test_csv_import_semicolon_header_bom_types():
    s = get_store()
    text = "\ufeffnaam;type\nJan de Vries;PERSON\nBakkerij Jansen;organization\nKlant 0042\n;\nJan de Vries;PERSON\n"
    added, skipped = s.import_csv("deny", text, "CUSTOM")
    assert (added, skipped) == (3, 1)
    types = {e.value: e.type for e in s.data.deny}
    assert types == {"Jan de Vries": "PERSON", "Bakkerij Jansen": "ORGANIZATION", "Klant 0042": "CUSTOM"}
    out = s.export_csv("deny")
    assert out.splitlines()[0] == "value,type" and "Klant 0042,CUSTOM" in out


def test_csv_single_column_comma():
    s = get_store()
    assert s.import_csv("allow", "Intake\nIBAN\nVertrouwelijk\n", "") == (3, 0)
    assert all(e.type == "*" for e in s.data.allow)


@pytest.mark.parametrize("pattern,ok", [
    (r"EMP-\d{6}", True), (r"ZK\d{4}-\d{3}", True),
    (r"(", False), (r".*", False), (r"\d*", False), ("x" * 600, False),
])
def test_pattern_validation(pattern, ok):
    if ok:
        validate_pattern(pattern)
    else:
        with pytest.raises(ValueError):
            validate_pattern(pattern)


def test_rules_crud():
    s = get_store()
    r = s.add_rule("Employee", r"EMP-\d{6}", "employee_id", "replace", False)
    assert r.type == "EMPLOYEE_ID" and s.active_rules("replace")
    s.set_rule(r.id, enabled=False)
    assert not s.active_rules("replace")
    s.set_rule(r.id, delete=True)
    assert s.data.rules == []


def test_learning_suggests_threshold_for_noisy_type():
    s = get_store()
    # ORGANIZATION: 18 rejected at low scores, 10 approved at high scores
    s.record([("ORGANIZATION", 0.45, False)] * 18 + [("ORGANIZATION", 0.9, True)] * 10)
    # PERSON: almost always approved
    s.record([("PERSON", 0.85, True)] * 30 + [("PERSON", 0.85, False)] * 2)
    sug = {r["type"]: r for r in s.suggestions(0.35)}
    assert sug["ORGANIZATION"]["suggested"] == 0.5
    assert sug["PERSON"]["suggested"] is None
    # Without an explicit base, ORGANIZATION is compared with the run threshold (0.6): 0.5 is no improvement
    assert {r["type"]: r for r in s.suggestions()}["ORGANIZATION"]["suggested"] is None
    s.set_threshold("ORGANIZATION", 0.5)
    assert Store(s.path).data.thresholds == {"ORGANIZATION": 0.5}
    assert "decisions" not in str(s.data.stats) and "Jan" not in str(s.data.stats)   # counts only
