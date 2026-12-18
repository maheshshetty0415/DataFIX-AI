"""Pytest configuration for isolated DataFix AI integration tests."""
import os
import shutil
import tempfile
import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="session")
def isolated_env():
    """
    Create a completely isolated temporary database and storage directories
    so automated tests NEVER read or modify the user's real database or uploads.
    """
    temp_root = tempfile.mkdtemp(prefix="datafix_test_env_")
    db_path = os.path.join(temp_root, "test_datafix.db")
    uploads_dir = os.path.join(temp_root, "uploads")
    cleaned_dir = os.path.join(temp_root, "cleaned")
    reports_dir = os.path.join(temp_root, "reports")

    os.makedirs(uploads_dir, exist_ok=True)
    os.makedirs(cleaned_dir, exist_ok=True)
    os.makedirs(reports_dir, exist_ok=True)

    os.environ["DATABASE_URL"] = f"sqlite:///{db_path}"
    os.environ["UPLOADS_DIR"] = uploads_dir
    os.environ["CLEANED_DIR"] = cleaned_dir
    os.environ["REPORTS_DIR"] = reports_dir
    os.environ["DATAFIX_REFERENCE_DATE"] = "2026-11-19T23:59:59"

    yield {
        "root": temp_root,
        "db_path": db_path,
        "uploads_dir": uploads_dir,
        "cleaned_dir": cleaned_dir,
        "reports_dir": reports_dir,
    }

    shutil.rmtree(temp_root, ignore_errors=True)


@pytest.fixture(scope="session")
def client(isolated_env):
    """Provide a FastAPI TestClient bound to the isolated test environment."""
    from backend.main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def fixtures_dir():
    """Return path to repository test fixtures."""
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
