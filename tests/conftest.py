from collections.abc import Generator
from pathlib import Path
import sys

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.config import get_settings
from backend.app.database.init_db import init_db
from backend.app.database.session import get_session_factory, reset_db_state
from backend.app.main import create_app
from scripts.seed_data import seed_database


@pytest.fixture()
def test_db_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db_file = tmp_path / "orderpilot_test.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("LLM_MODE", "mock")
    monkeypatch.setenv("LLM_API_KEY", "")
    monkeypatch.setenv("DEMO_OPERATOR_TOKEN", "operator-demo-token")
    monkeypatch.setenv("DEMO_APPROVER_TOKEN", "approver-demo-token")
    get_settings.cache_clear()

    engine = reset_db_state(f"sqlite:///{db_file.as_posix()}")
    init_db(engine)
    with get_session_factory()() as db:
        seed_database(db)
    yield db_file
    get_settings.cache_clear()


@pytest.fixture()
def db_session(test_db_path: Path) -> Generator[Session, None, None]:
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(test_db_path: Path) -> Generator[TestClient, None, None]:
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client


OPERATOR_HEADERS = {
    "X-User-Role": "operator",
    "X-Auth-Token": "operator-demo-token",
    "X-User-Id": "op_tester",
}

APPROVER_HEADERS = {
    "X-User-Role": "approver",
    "X-Auth-Token": "approver-demo-token",
    "X-User-Id": "mgr_tester",
}
