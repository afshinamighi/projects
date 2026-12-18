import pytest


@pytest.fixture(autouse=True)
def isolated_store(tmp_path, monkeypatch):
    """Every test gets its own empty lists/rules store, never the user's real one."""
    monkeypatch.setenv("ANONYMIZER_DATA_DIR", str(tmp_path / "appdata"))
    import anonymizer.store as store

    store._store = None
    yield
    store._store = None


@pytest.fixture(autouse=True)
def accepted(monkeypatch):
    """Most tests run as if the Home statement was accepted; test_home checks the lock itself."""
    try:
        import anonymizer.app as app_module
    except ImportError:  # web dependencies missing: nothing to accept
        yield
        return
    monkeypatch.setitem(app_module.ACCEPTANCE, "accepted", True)
    yield
