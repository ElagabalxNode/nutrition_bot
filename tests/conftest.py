"""Shared pytest fixtures and path configuration."""

import sys
from pathlib import Path

import pytest
import pytest_asyncio

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from elinanutrition_bot.database.database import Database  # noqa: E402


@pytest_asyncio.fixture
async def db(tmp_path: Path) -> Database:
    """Create and initialize an isolated temporary SQLite database."""
    database = Database(str(tmp_path / "test_users.db"))
    await database.init_db()
    return database


@pytest.fixture
def repo_root() -> Path:
    """Return the repository root path."""
    return REPO_ROOT
