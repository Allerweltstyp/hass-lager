import os
import sys
from pathlib import Path

os.environ.setdefault("LAGER_TRUSTED", "*")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lager"))

import pytest
from fastapi.testclient import TestClient

from app import db, main


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "lager.db")
    monkeypatch.setattr(db, "PHOTO_DIR", tmp_path / "photos")
    monkeypatch.setattr(db, "BACKUP_DIR", tmp_path / "backups")
    with TestClient(main.app, headers={"X-Remote-User-Display-Name": "Testnutzer"}) as c:
        yield c
