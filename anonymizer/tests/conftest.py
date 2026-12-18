import pytest


@pytest.fixture(autouse=True)
def isolated_store(tmp_path, monkeypatch):
    """Every test gets its own empty lists/rules store, never the user's real one."""
    monkeypatch.setenv("ANONYMIZER_DATA_DIR", str(tmp_path / "appdata"))
    import anonymizer.store as store

    store._store = None
    yield
    store._store = None
