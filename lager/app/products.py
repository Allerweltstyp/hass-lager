"""Produktdaten zu einem Barcode (EAN/UPC) aus offenen Datenbanken holen.

Reihenfolge: Open Food Facts, Open Products Facts, Open Beauty Facts, UPCitemdb (Testzugang).
Ergebnisse (auch "nicht gefunden") werden zwischengespeichert, damit derselbe Code
nicht ständig abgefragt wird.
"""
from __future__ import annotations

import ipaddress
import json
import socket
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request

USER_AGENT = "Lager-HomeAssistant-Addon/0.2 (private home inventory)"
TIMEOUT = 8
CACHE_HIT_DAYS = 180
CACHE_MISS_DAYS = 7
MAX_IMAGE = 10 * 1024 * 1024


def is_product_code(code: str) -> bool:
    return code.isdigit() and len(code) in (8, 12, 13, 14)


def _get_json(url: str) -> dict | None:
    """JSON holen; None heißt „gibt es dort nicht“ (404). Andere Fehler werden weitergereicht."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as res:  # noqa: S310 - feste https-URLs
            return json.loads(res.read(2_000_000))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def _open_facts(host: str, code: str) -> dict | None:
    data = _get_json(
        f"https://{host}/api/v2/product/{code}.json"
        "?fields=product_name,product_name_de,generic_name_de,brands,quantity,categories,image_front_url,image_url"
    )
    if not data or data.get("status") != 1:
        return None
    p = data.get("product") or {}
    name = p.get("product_name_de") or p.get("product_name") or p.get("generic_name_de") or ""
    if not name:
        return None
    return {
        "name": name.strip(),
        "brand": (p.get("brands") or "").split(",")[0].strip(),
        "quantity": (p.get("quantity") or "").strip(),
        "category": (p.get("categories") or "").split(",")[-1].strip(),
        "image_url": p.get("image_front_url") or p.get("image_url") or "",
        "source": host.split(".")[1],
    }


def _upcitemdb(code: str) -> dict | None:
    data = _get_json("https://api.upcitemdb.com/prod/trial/lookup?upc=" + urllib.parse.quote(code))
    items = (data or {}).get("items") or []
    if not items:
        return None
    p = items[0]
    images = [u for u in p.get("images") or [] if u.startswith("https://")]
    return {
        "name": (p.get("title") or "").strip(),
        "brand": (p.get("brand") or "").strip(),
        "quantity": "",
        "category": (p.get("category") or "").split(">")[-1].strip(),
        "image_url": images[0] if images else "",
        "source": "upcitemdb",
    }


SOURCES = [
    lambda c: _open_facts("world.openfoodfacts.org", c),
    lambda c: _open_facts("world.openproductsfacts.org", c),
    lambda c: _open_facts("world.openbeautyfacts.org", c),
    _upcitemdb,
]


def fetch(code: str) -> tuple[dict | None, bool]:
    """Fragt die Quellen nacheinander ab.

    Gibt (Produkt, sicher) zurück. „sicher“ ist False, wenn eine Quelle nicht erreichbar war –
    ein „nicht gefunden“ ist dann nur vorläufig und wird nicht zwischengespeichert.
    """
    certain = True
    for source in SOURCES:
        try:
            result = source(code)
        except Exception:  # noqa: BLE001 - offline, Zeitüberschreitung, Limit, kaputte Antwort …
            certain = False
            continue
        if result and result.get("name"):
            return result, True
    return None, certain


def lookup(conn: sqlite3.Connection, code: str, enabled: bool = True) -> dict | None:
    if not is_product_code(code):
        return None
    row = conn.execute("SELECT data, fetched_at FROM barcode_cache WHERE code = ?", (code,)).fetchone()
    if row is not None:
        data = json.loads(row["data"]) if row["data"] else None
        max_age = (CACHE_HIT_DAYS if data else CACHE_MISS_DAYS) * 86400
        if time.time() - row["fetched_at"] < max_age:
            return data
    if not enabled:
        return None
    data, certain = fetch(code)
    if data or certain:
        conn.execute(
            "INSERT OR REPLACE INTO barcode_cache (code, data, fetched_at) VALUES (?, ?, ?)",
            (code, json.dumps(data) if data else "", time.time()),
        )
    return data


def _public_host(host: str) -> bool:
    """Schutz davor, dass eine Bild-URL auf Geräte im Heimnetz zeigt (SSRF)."""
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except OSError:
        return False
    return bool(infos) and all(ipaddress.ip_address(i[4][0]).is_global for i in infos)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # Weiterleitungen könnten ins Heimnetz zeigen
        return None


def download_image(url: str) -> bytes | None:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname or not _public_host(parsed.hostname):
        return None
    opener = urllib.request.build_opener(_NoRedirect)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with opener.open(req, timeout=TIMEOUT) as res:
            data = res.read(MAX_IMAGE + 1)
    except Exception:  # noqa: BLE001
        return None
    return data if len(data) <= MAX_IMAGE else None
