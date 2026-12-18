"""Verbindung zu Home Assistant: API-Token und Installation der Lager-Integration.

Das Add-on bringt die Integration (custom_components/lager) und eine Assist-Vorlage
(Blueprint) mit und kopiert sie beim Start in die Home-Assistant-Konfiguration.
Abschaltbar über die Add-on-Option ``install_integration``.
"""
from __future__ import annotations

import hmac
import json
import os
import secrets
import shutil
import socket
from pathlib import Path

from . import db

BUNDLE_DIR = Path(__file__).resolve().parent.parent / "ha"
HA_CONFIG = Path(os.environ.get("LAGER_HA_CONFIG", "/homeassistant"))
PORT = 8099


def panel_path() -> str:
    """Adresse der Lager-Seite in Home Assistant, z. B. /a0d7b954_lager.

    Der Supervisor benennt den Container nach dem App-Slug (mit „-“ statt „_“).
    """
    return "/" + os.environ.get("LAGER_PANEL", socket.gethostname().replace("-", "_"))


def token_path() -> Path:
    return db.DATA_DIR / "api_token"


def api_token() -> str:
    path = token_path()
    if path.exists():
        return path.read_text("utf-8").strip()
    token = secrets.token_urlsafe(32)
    path.write_text(token, "utf-8")
    path.chmod(0o600)
    return token


def check_token(header: str | None) -> bool:
    if not header or not header.startswith("Bearer "):
        return False
    return hmac.compare_digest(header[7:].strip().encode(), api_token().encode())


def _version(component_dir: Path) -> str:
    try:
        return json.loads((component_dir / "manifest.json").read_text("utf-8"))["version"]
    except (OSError, ValueError, KeyError):
        return ""


def install(config_dir: Path = HA_CONFIG, bundle: Path = BUNDLE_DIR) -> list[str]:
    """Kopiert Integration + Blueprint nach Home Assistant. Gibt erledigte Schritte zurück."""
    done: list[str] = []
    if not config_dir.is_dir() or not bundle.is_dir():
        return done
    src = bundle / "custom_components" / "lager"
    dst = config_dir / "custom_components" / "lager"
    if _version(dst) != _version(src):
        tmp = dst.with_name("lager.tmp")
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.copytree(src, tmp, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.rmtree(dst, ignore_errors=True)
        tmp.rename(dst)
        done.append(f"Integration {_version(src)} installiert – Home Assistant bitte neu starten")
    # Zugangsdaten für die Einrichtung (liegt in der privaten HA-Konfiguration)
    conn = {"url": f"http://{socket.gethostname()}:{PORT}", "token": api_token()}
    conn_file = dst / "connection.json"
    if not conn_file.exists() or json.loads(conn_file.read_text("utf-8")) != conn:
        conn_file.write_text(json.dumps(conn), "utf-8")
        conn_file.chmod(0o600)
    for bp in (bundle / "blueprints").rglob("*.yaml"):
        target = config_dir / "blueprints" / bp.relative_to(bundle / "blueprints")
        if not target.exists() or target.read_bytes() != bp.read_bytes():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(bp, target)
            done.append(f"Blueprint {target.name} aktualisiert")
    return done
