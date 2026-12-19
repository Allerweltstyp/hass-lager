import sqlite3

from app import db, labels


def test_scan_own_codes(client):
    loc = client.post("/api/locations", json={"name": "Kiste 1"}).json()
    item = client.post("/api/items", json={"name": "Lötkolben", "location_id": loc["id"]}).json()
    r = client.get(f"/api/scan/{loc['code'].lower()}").json()
    assert r["type"] == "location" and r["id"] == loc["id"]
    r = client.get(f"/api/scan/LAGER:{item['code']}").json()
    assert r["type"] == "item" and r["item"]["name"] == "Lötkolben"
    assert client.get("/api/scan/G-ZZZZZZ").json()["type"] == "unknown"


def test_scan_barcode_existing_and_unknown(client):
    client.post("/api/items", json={"name": "Kaffee", "barcode": "4006381333931"})
    r = client.get("/api/scan/4006381333931").json()
    assert r["type"] == "items" and r["items"][0]["name"] == "Kaffee"
    # Unbekannte Barcodes werden nicht im Internet nachgeschlagen
    assert client.get("/api/scan/4011111111111").json() == {"type": "barcode", "code": "4011111111111"}
    assert client.get("/api/products/4011111111111").status_code in (404, 405)


def test_no_product_lookup_left():
    import pathlib as pl
    src = pl.Path(db.__file__).parent
    assert not (src / "products.py").exists()
    for f in src.rglob("*.py"):
        text = f.read_text("utf-8")
        assert "urllib.request" not in text and "openfoodfacts" not in text, f


def test_labels_pdf(client):
    ids = [client.post("/api/locations", json={"name": f"Kiste {n} – Elektro & Kabel (groß)"}).json()["id"]
           for n in range(30)]
    item = client.post("/api/items", json={"name": "Werkzeugkoffer"}).json()
    r = client.get("/api/labels.pdf", params={"l": ",".join(map(str, ids)), "i": str(item["id"]),
                                              "preset": "3474", "skip": 5})
    assert r.status_code == 200 and r.content.startswith(b"%PDF-1.4")
    assert b"/Count 2" in r.content  # 31 Etiketten + 5 übersprungen > 24 pro Seite
    assert client.get("/api/labels.pdf", params={"l": "", "preset": "3474"}).status_code == 400
    assert client.get("/api/labels.pdf", params={"l": "1", "preset": "custom"}).status_code == 400
    r = client.get("/api/labels.pdf", params={"l": str(ids[0]), "preset": "custom", "cols": 2, "rows": 5,
                                              "width": 90, "height": 50, "left": 10, "top": 10})
    assert r.status_code == 200
    assert len(client.get("/api/labels/presets").json()) == len(labels.PRESETS)


def test_migration_from_v1_keeps_data_and_backs_up(client):
    client.post("/api/items", json={"name": "Altbestand"})
    conn = db.connect()
    conn.execute("DROP TABLE reminders")
    conn.execute("DROP INDEX idx_items_archived")
    for col in ("archived_at", "archived_reason", "archived_from", "archived_location_id"):
        conn.execute(f"ALTER TABLE items DROP COLUMN {col}")
    conn.execute("UPDATE schema_version SET version = 1")
    conn.close()
    conn = db.init()
    assert conn.execute("SELECT version FROM schema_version").fetchone()[0] == len(db.MIGRATIONS)
    assert conn.execute("SELECT name FROM items").fetchone()[0] == "Altbestand"
    assert not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'barcode_cache'").fetchone()
    conn.close()
    assert list(db.BACKUP_DIR.glob("lager-*-vor-migration-2.db"))
    old = sqlite3.connect(next(db.BACKUP_DIR.glob("*.db")))
    assert old.execute("SELECT version FROM schema_version").fetchone()[0] == 1
