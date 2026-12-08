"""Tests der Lager-Integration mit echtem Home Assistant (pytest-homeassistant-custom-component)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lager" / "ha"))

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield
