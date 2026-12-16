import json
import shutil
import time
from pathlib import Path

import pytest

from data_access.cache import SimpleCache
from data_access.repository_factory import get_repositories


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"


def _load_demo_users():
    return json.loads((DATA_DIR / "demo_users.json").read_text(encoding="utf-8"))["usuarios"]


def _ctx_path(entry):
    # demo_users.json stores values like "data/user_context.json"
    return DATA_DIR / Path(entry["archivo_contexto"]).name


def _txn_path(entry):
    return DATA_DIR / Path(entry["archivo_transacciones"]).name


def _make_sqlite_data_dir(tmp_path):
    # Copy only the JSON files needed for seeding; the DB is created in tmp_path.
    tmp_data = tmp_path / "data"
    tmp_data.mkdir()
    for p in DATA_DIR.glob("*.json"):
        shutil.copy2(p, tmp_data / p.name)
    return tmp_data


class TestSimpleCache:
    def test_cache_key_includes_namespace(self):
        cache_a = SimpleCache(ttl_seconds=30, namespace="user_a")
        cache_b = SimpleCache(ttl_seconds=30, namespace="user_b")

        cache_a.set("transactions", [{"id": "A"}])
        cache_b.set("transactions", [{"id": "B"}])

        assert cache_a.get("transactions") == [{"id": "A"}]
        assert cache_b.get("transactions") == [{"id": "B"}]

    def test_ttl_expiration(self):
        cache = SimpleCache(ttl_seconds=0.01)
        cache.set("k", "value")
        assert cache.get("k") == "value"
        time.sleep(0.02)
        assert cache.get("k") is None

    def test_invalidate_and_invalidate_all(self):
        cache = SimpleCache(ttl_seconds=30)
        cache.set("a", 1)
        cache.set("b", 2)
        cache.invalidate("a")
        assert cache.get("a") is None
        assert cache.get("b") == 2
        cache.invalidate_all()
        assert cache.get("b") is None


@pytest.mark.parametrize("backend", ["json", "sqlite"])
def test_repositories_return_correct_profile_for_all_demo_users(backend, tmp_path):
    data_dir = DATA_DIR if backend == "json" else _make_sqlite_data_dir(tmp_path)
    users = _load_demo_users()
    assert len(users) == 3

    seen_names = set()
    for entry in users:
        repos = get_repositories(
            backend=backend,
            data_dir=data_dir,
            context_file=_ctx_path(entry),
            transactions_file=_txn_path(entry),
        )
        ctx = repos.user_context.load()
        txns = repos.transactions.list_all()

        name = ctx["usuario"]["nombre"]
        seen_names.add(name)
        assert name == entry["nombre"]
        assert len(txns) == 30

        # Guard against cross-user mixups (the reported regression).
        if "Valentina" in entry["nombre"]:
            assert name == "Valentina Torres Ospina"
            assert name != "Laura Camila Ríos Herrera"
        if "Carlos" in entry["nombre"]:
            assert ctx["usuario"]["ciudad"] == "Medellín"
        if "Laura" in entry["nombre"]:
            assert ctx["usuario"]["ciudad"] == "Bogotá"

    assert seen_names == {u["nombre"] for u in users}


@pytest.mark.parametrize("backend", ["json", "sqlite"])
def test_repository_parity_between_backends_for_demo_users(backend, tmp_path):
    # Compare each backend against the expected data loaded from the same JSON fixtures.
    data_dir = DATA_DIR if backend == "json" else _make_sqlite_data_dir(tmp_path)
    for entry in _load_demo_users():
        ctx_path = _ctx_path(entry)
        txn_path = _txn_path(entry)
        expected_ctx = json.loads(ctx_path.read_text(encoding="utf-8"))
        expected_txns = json.loads(txn_path.read_text(encoding="utf-8"))

        repos = get_repositories(
            backend=backend,
            data_dir=data_dir,
            context_file=ctx_path,
            transactions_file=txn_path,
        )
        ctx = repos.user_context.load()
        txns = repos.transactions.list_all()

        assert ctx["usuario"]["nombre"] == expected_ctx["usuario"]["nombre"]
        assert ctx["usuario"]["cedula"] == expected_ctx["usuario"]["cedula"]
        assert len(txns) == len(expected_txns) == 30
        # Same transaction ids set (order may differ by backend/query).
        assert {t["id"] for t in txns} == {t["id"] for t in expected_txns}


@pytest.mark.parametrize("backend", ["json", "sqlite"])
def test_sqlite_uses_temp_dir_and_does_not_create_db_in_repo_data(backend, tmp_path):
    # This specifically guards the sqlite case; JSON branch is a no-op assertion.
    repo_db = DATA_DIR / "finnbot.db"
    before_exists = repo_db.exists()
    before_mtime = repo_db.stat().st_mtime_ns if before_exists else None

    data_dir = DATA_DIR if backend == "json" else _make_sqlite_data_dir(tmp_path)
    entry = _load_demo_users()[0]
    repos = get_repositories(
        backend=backend,
        data_dir=data_dir,
        context_file=_ctx_path(entry),
        transactions_file=_txn_path(entry),
    )
    assert repos.user_context.load()["usuario"]["nombre"] == entry["nombre"]

    if backend == "sqlite":
        assert (data_dir / "finnbot.db").exists()
        after_exists = repo_db.exists()
        after_mtime = repo_db.stat().st_mtime_ns if after_exists else None
        assert after_exists == before_exists
        assert after_mtime == before_mtime
