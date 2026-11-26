"""Shared fixtures: a throwaway SQLite database with the full schema and demo corpus."""
import os
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

# Settings capture the environment at import time; point them at scratch storage.
_TMP = Path(os.environ.get("TEST_TMP", "/tmp/sign-reshoot-tests"))
_TMP.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_TMP / 'test.sqlite3'}")
os.environ.setdefault("REDIS_URL", "redis://127.0.0.1:6379/0")
os.environ.setdefault("JWT_SECRET", "x" * 40)
os.environ.setdefault("ARTIFACTS_DIR", str(_TMP / "artifacts"))
os.environ.setdefault("SEED_DEMO", "false")
(_TMP / "artifacts").mkdir(parents=True, exist_ok=True)


@pytest.fixture()
def seeded():
    """Reset the schema and seed cameras, accounts, the dataset and one run."""
    import scripts.seed_demo as seed_module
    from migrations.bootstrap import SCHEMA, migrate
    from src.config.settings import engine

    for model in reversed(SCHEMA):
        model.__table__.drop(engine, checkfirst=True)
    migrate(engine)
    seed_module.seed()
    return engine
