"""End-to-end tests with real Presidio + spaCy models (skipped when no model is installed)."""

import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from anonymizer.engine.analyzer import installed_models

MODELS = installed_models()
pytestmark = pytest.mark.skipif(not all(MODELS.values()), reason="needs an English and a Dutch spaCy model")

SAMPLES = Path(__file__).parent.parent / "examples" / "sample_docs"
ENTITIES = ["PERSON", "LOCATION", "ORGANIZATION", "EMAIL_ADDRESS", "PHONE_NUMBER", "IBAN_CODE",
            "NL_BSN", "NL_POSTCODE", "NL_KVK", "NL_LICENSE_PLATE", "IP_ADDRESS", "URL"]
H = {"X-Anonymizer": "1"}


@pytest.fixture()
def client():
    from anonymizer.app import app
    return TestClient(app)


def _wait(client, run_id, states, timeout=180):
    import time
    end = time.time() + timeout
    while time.time() < end:
        s = client.get(f"/api/runs/{run_id}").json()
        if s["state"] in states:
            return s
        time.sleep(0.3)
    raise AssertionError(f"timeout, last state {s['state']}")


def test_full_flow(tmp_path: Path, client):
    src = tmp_path / "src"
    shutil.copytree(SAMPLES, src)
    tgt = tmp_path / "out"

    r = client.post("/api/runs", headers=H, json={
        "source": str(src), "target": str(tgt), "languages": ["en", "nl"], "entities": ENTITIES,
        "threshold": 0.35, "default_mode": "numbered", "conflict": "overwrite",
        "start_state": "pending"})
    assert r.status_code == 200, r.text
    run_id = r.json()["id"]
    assert _wait(client, run_id, {"review", "failed"})["state"] == "review"

    groups = client.get(f"/api/runs/{run_id}/groups").json()["groups"]
    by_value = {g["value"]: g for g in groups}
    types = {g["type"] for g in groups}
    assert {"NL_BSN", "IBAN_CODE", "EMAIL_ADDRESS", "NL_POSTCODE", "NL_KVK", "NL_LICENSE_PLATE"} <= types
    assert "Jan de Vries" in by_value
    # Propagation: "Jan de Vries" occurs twice in the Dutch file
    assert by_value["Jan de Vries"]["count"] >= 2

    # Applying with pending decisions is refused
    r = client.post(f"/api/runs/{run_id}/decisions", headers=H, json={"groups": []})
    assert r.status_code == 400

    # Manual entities (the small test models miss these)
    for value, etype in [("Enschede", "LOCATION"), ("Oudegracht", "LOCATION")]:
        r = client.post(f"/api/runs/{run_id}/manual", headers=H, json={"value": value, "entity_type": etype})
        assert r.status_code == 200
    groups = client.get(f"/api/runs/{run_id}/groups").json()["groups"]

    decisions = [{"id": g["id"], "status": "approve", "mode": "default"} for g in groups]
    r = client.post(f"/api/runs/{run_id}/decisions", headers=H, json={"groups": decisions})
    assert r.status_code == 200, r.text
    assert _wait(client, run_id, {"done", "failed"})["state"] == "done"

    nl_out = (tgt / "nl" / "anonym_verslag_intake.md").read_text(encoding="utf-8")
    en_out = (tgt / "en" / "anonym_meeting_notes.txt").read_text(encoding="utf-8")
    for secret in ["Jan de Vries", "123456782", "NL91ABNA0417164300", "jan.devries@example.nl", "3511 AB", "AB-123-C"]:
        assert secret not in nl_out
    for secret in ["Emily Clarke", "mark.thompson@example.com", "192.168.10.24", "Enschede"]:
        assert secret not in en_out
    assert "<PERSON_1>" in nl_out or "<PERSON_1>" in en_out
    # Same value gets the same number everywhere
    assert en_out.count("<PERSON_1>") >= 2

    # Word: nothing of the originals left in any part of the package
    import zipfile
    secrets = ["Jan de Vries", "123456782", "NL91ABNA0417164300", "jan.devries", "3511 AB",
               "Sanne Bakker", "Fatima", "Kerkstraat", "Oudegracht"]
    word_outputs = [tgt / "nl" / "anonym_dossier_intake.docx"]
    from anonymizer.adapters.doc import find_soffice
    if find_soffice():
        word_outputs.append(tgt / "nl" / "anonym_oud_dossier.docx")
    for path in word_outputs:
        with zipfile.ZipFile(path) as z:
            xml = "".join(z.read(n).decode("utf-8", "ignore") for n in z.namelist())
        for secret in secrets:
            assert secret not in xml, f"{secret} left in {path.name}"

    # PDF: page text, form, bookmarks and metadata clean; the protected copy was skipped
    import pymupdf
    for name in ["anonym_projectverslag.pdf", "anonym_dossier_intake.pdf"]:
        d = pymupdf.open(tgt / "nl" / name)
        readable = " ".join(p.get_text() for p in d) + " ".join(e[1] for e in d.get_toc()) + str(d.metadata)
        readable += " ".join(w.field_value or "" for p in d for w in p.widgets())
        for secret in ["Annemarie Visser", "annemarie.visser", "Jan de Vries", "123456782", "NL91ABNA0417164300"]:
            assert secret not in readable, f"{secret} left in {name}"
    assert not (tgt / "nl" / "anonym_projectverslag_beveiligd.pdf").exists()

    # Unsupported file is not copied, report + log exist, log has no original values
    assert not (tgt / "en" / "anonym_not_yet_supported.csv").exists()
    reports = list((tgt / "_anonymizer_reports").iterdir())
    log = next(p for p in reports if p.suffix == ".log").read_text()
    assert "Jan de Vries" not in log and "123456782" not in log
    assert any(p.suffix == ".csv" for p in reports)

    # Originals untouched
    assert (src / "nl" / "verslag_intake.md").read_text(encoding="utf-8") == (SAMPLES / "nl" / "verslag_intake.md").read_text(encoding="utf-8")


def test_post_requires_app_header(client, tmp_path):
    r = client.post("/api/runs", json={"source": str(tmp_path), "target": str(tmp_path / "o"), "entities": ["PERSON"]})
    assert r.status_code == 403


def test_pages_render(client):
    for path in ["/new", "/runs", "/setup", "/instructions"]:
        assert client.get(path).status_code == 200, path
