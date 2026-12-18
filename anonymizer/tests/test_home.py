"""Home page and the responsibility statement that unlocks the app."""

import pytest
from fastapi.testclient import TestClient

import anonymizer.app as app_module

H = {"X-Anonymizer": "1"}


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setitem(app_module.ACCEPTANCE, "accepted", False)   # like a fresh start
    return TestClient(app_module.app)


def test_locked_until_accepted(client, tmp_path):
    assert client.get("/", follow_redirects=False).headers["location"] == "/home"
    for path in ["/new", "/lists", "/runs"]:
        r = client.get(path, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/home", path
    for path in ["/home", "/setup", "/instructions"]:
        assert client.get(path).status_code == 200, path
    r = client.post("/api/runs", headers=H, json={"source": str(tmp_path), "target": str(tmp_path / "o"), "entities": ["PERSON"]})
    assert r.status_code == 403 and "Accept" in r.json()["detail"]
    assert client.get("/api/lists").status_code == 403
    home = client.get("/home").text
    assert "not 100% accurate" in home and "accept-box" in home and 'class=" locked"' in home.replace("  ", " ")


def test_accept_unlocks(client):
    assert client.post("/api/accept", headers=H, json={"accepted": False}).status_code == 400
    assert client.post("/api/accept", headers=H, json={"accepted": True}).status_code == 200
    assert client.get("/new").status_code == 200
    home = client.get("/home").text
    assert "Accepted at" in home and "accept-box" not in home


def test_home_shows_components_and_no_paths(client):
    home = client.get("/home").text
    for name in ["Microsoft Presidio", "spaCy", "Dutch model", "English model", "PyMuPDF"]:
        assert name in home
    client.post("/api/accept", headers=H, json={"accepted": True})
    lists = client.get("/api/lists").json()
    assert "path" not in lists
    assert "Library" not in client.get("/lists").text and "/home/" not in client.get("/lists").text
