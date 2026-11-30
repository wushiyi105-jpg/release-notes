import os
import tempfile
from pathlib import Path

import pytest
from cryptography.fernet import Fernet

_TMP = Path(tempfile.mkdtemp(prefix="release-notes-tests-"))
os.environ["RELEASE_NOTES_DB"] = str(_TMP / "test.db")
os.environ["RELEASE_NOTES_SETTINGS"] = str(_TMP / "settings.json")
os.environ["RELEASE_NOTES_SECRET"] = Fernet.generate_key().decode()


@pytest.fixture(autouse=True)
def seeded_database():
    from release_notes.adapters.db import init_db, store

    init_db()
    store.seed(reset=True)
    yield
