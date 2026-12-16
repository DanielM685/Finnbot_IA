import json
import shutil
from pathlib import Path

import pytest

import transactions
import user_context
from data_access.cache import SimpleCache


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"


def _load_demo_users():
    return json.loads((DATA_DIR / "demo_users.json").read_text(encoding="utf-8"))["usuarios"]


def _ctx_path(entry):
    return DATA_DIR / Path(entry["archivo_contexto"]).name


def _txn_path(entry):
    return DATA_DIR / Path(entry["archivo_transacciones"]).name


def _make_sqlite_data_dir(tmp_path):
    tmp_data = tmp_path / "data"
    tmp_data.mkdir()
    for p in DATA_DIR.glob("*.json"):
        shutil.copy2(p, tmp_data / p.name)
    return tmp_data


@pytest.fixture(autouse=True)
def reset_compat_state():
    """Keep global compat-layer state isolated across tests."""
    transactions._active_data_dir = None
    transactions._active_backend = None
    transactions._active_user.set((None, None))
    transactions._cache.clear()

    user_context._active_data_dir = None
    user_context._active_backend = None
    user_context._active_user.set((None, None))
    user_context._cache.clear()

    yield

    transactions._active_data_dir = None
    transactions._active_backend = None
    transactions._active_user.set((None, None))
    transactions._cache.clear()

    user_context._active_data_dir = None
    user_context._active_backend = None
    user_context._active_user.set((None, None))
    user_context._cache.clear()


@pytest.mark.parametrize("backend", ["json", "sqlite"])
def test_set_user_switches_profile_and_transactions(backend, tmp_path):
    data_dir = DATA_DIR if backend == "json" else _make_sqlite_data_dir(tmp_path)
    transactions.set_data_dir(data_dir)
    transactions.set_backend(backend)
    user_context.set_data_dir(data_dir)
    user_context.set_backend(backend)

    for entry in _load_demo_users():
        ctx = str(_ctx_path(entry))
        txn = str(_txn_path(entry))
        transactions.set_user(context_file=ctx, transactions_file=txn)
        user_context.set_user(context_file=ctx, transactions_file=txn)

        loaded_ctx = user_context.load_context()
        loaded_txns = transactions.load_transactions()

        assert loaded_ctx["usuario"]["nombre"] == entry["nombre"]
        assert len(loaded_txns) == 30
        # ensure we are not stuck on the default Laura profile
        if "Valentina" in entry["nombre"]:
            assert loaded_ctx["usuario"]["nombre"] != "Laura Camila Ríos Herrera"


@pytest.mark.parametrize("backend", ["json", "sqlite"])
def test_compat_layer_default_user_still_works(backend, tmp_path):
    data_dir = DATA_DIR if backend == "json" else _make_sqlite_data_dir(tmp_path)
    transactions.set_data_dir(data_dir)
    transactions.set_backend(backend)
    user_context.set_data_dir(data_dir)
    user_context.set_backend(backend)

    # No set_user call: should use default files.
    ctx = user_context.load_context()
    txns = transactions.load_transactions()

    assert ctx["usuario"]["nombre"] == "Laura Camila Ríos Herrera"
    assert len(txns) == 30


def test_transactions_cache_ttl_expires(monkeypatch):
    cache = SimpleCache(ttl_seconds=60)
    calls = {"count": 0}

    def loader():
        calls["count"] += 1
        return [{"id": "TXN-1"}]

    now = {"t": 1000.0}
    monkeypatch.setattr("data_access.cache.time.monotonic", lambda: now["t"])

    assert cache.get_or_set("transactions", loader) == [{"id": "TXN-1"}]
    assert cache.get_or_set("transactions", loader) == [{"id": "TXN-1"}]
    assert calls["count"] == 1

    # Advance past TTL: loader must be called again.
    now["t"] = 1061.0
    assert cache.get_or_set("transactions", loader) == [{"id": "TXN-1"}]
    assert calls["count"] == 2


def test_transactions_repository_cache_invalidation_reload(monkeypatch, tmp_path):
    # Validate the repository-level cache contract used by the app: after
    # invalidate(), the next read reflects new disk content.
    from data_access.json_repositories import JsonTransactionsRepository

    data_dir = tmp_path / "data"
    data_dir.mkdir()
    txn_file = data_dir / "transactions.json"
    txn_file.write_text(json.dumps([{"id": "A", "fecha": "2026-05-01"}]), encoding="utf-8")

    repo = JsonTransactionsRepository(data_dir, filename=txn_file, cache_ttl=60)
    assert [t["id"] for t in repo.list_all()] == ["A"]

    txn_file.write_text(json.dumps([{"id": "B", "fecha": "2026-05-02"}]), encoding="utf-8")
    # Still cached.
    assert [t["id"] for t in repo.list_all()] == ["A"]

    repo.invalidate()
    assert [t["id"] for t in repo.list_all()] == ["B"]


@pytest.mark.parametrize("backend", ["json", "sqlite"])
def test_set_data_dir_and_backend_are_respected(backend, tmp_path):
    data_dir = DATA_DIR if backend == "json" else _make_sqlite_data_dir(tmp_path)
    transactions.set_backend(backend)
    transactions.set_data_dir(data_dir)
    user_context.set_backend(backend)
    user_context.set_data_dir(data_dir)

    assert transactions.get_backend() == backend
    assert user_context.get_backend() == backend
    assert transactions._active_data_dir == data_dir
    assert user_context._active_data_dir == data_dir
