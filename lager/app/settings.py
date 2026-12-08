"""Add-on-Optionen (von Home Assistant in /data/options.json abgelegt)."""
from __future__ import annotations

import json

from . import db

DEFAULTS = {
    "barcode_lookup": True,
    "install_integration": True,
}


def get() -> dict:
    try:
        data = json.loads((db.DATA_DIR / "options.json").read_text("utf-8"))
    except (OSError, ValueError):
        data = {}
    return {**DEFAULTS, **{k: v for k, v in data.items() if v is not None}}
