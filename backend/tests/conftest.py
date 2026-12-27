"""Shared pytest fixtures for Twiggy Genie backend tests."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import reset_settings_cache
from app.db import Base, reconfigure_database, SessionLocal
from scripts.seed_database import seed_database


@pytest.fixture(scope="session")
def test_db_path(tmp_path_factory):
    db_file = tmp_path_factory.mktemp("twiggy_db") / "test_twiggy.db"
    url = f"sqlite:///{db_file.as_posix()}"
    os.environ["DATABASE_URL"] = url
    os.environ["ENABLE_ORDER_SIMULATOR"] = "false"
    os.environ["ENFORCE_OPEN_HOURS"] = "false"
    os.environ["EVAL_TOKEN_RATE_LIMIT_PER_MINUTE"] = "1000"
    reset_settings_cache()
    reconfigure_database(url)

    from app import db as db_mod
    Base.metadata.drop_all(bind=db_mod.engine)
    Base.metadata.create_all(bind=db_mod.engine)

    with db_mod.SessionLocal() as db:
        seed_database(db)

    yield db_file

    db_mod.engine.dispose()


@pytest.fixture
def db_session(test_db_path):
    from app import db as db_mod
    session = db_mod.SessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()
