import sqlite3

from app import db, labels, products


def test_scan_own_codes(client):
    loc = client.post("/api/locations", json={"name": "Kiste 1"}).json()
    item = client.post("/api/items", json={"name": "Lötkolben", "location_id": loc["id"]}).json()
    r = client.get(f"/api/scan/{loc['code'].lower()}").json()
    assert r["type"] == "location" and r["id"] == loc["id"]
    r = client.get(f"/api/scan/LAGER:{item['code']}").json()
    assert r["type"] == "item" and r["item"]["name"] == "Lötkolben"
    assert client.get("/api/scan/G-ZZZZZZ").json()["type"] == "unknown"


def test_scan_barcode_existing_and_product(client, monkeypatch):
    client.post("/api/items", json={"name": "Kaffee", "barcode": "4006381333931"})
    r = client.get("/api/scan/4006381333931").json()
    assert r["type"] == "items" and r["items"][0]["name"] == "Kaffee"

    calls = []

    def fake_fetch(code):
        calls.append(code)
        return {"name": "Akkuschrauber X", "brand": "Bosch", "quantity": "", "category": "",
                "image_url": "", "source": "test"}, True

    monkeypatch.setattr(products, "fetch", fake_fetch)
    r = client.get("/api/scan/4011111111111").json()
    assert r["type"] == "product" and r["product"]["name"] == "Akkuschrauber X"
    client.get("/api/scan/4011111111111")
    assert calls == ["4011111111111"]  # zweiter Scan aus dem Zwischenspeicher
    assert client.get("/api/scan/hallo welt").json()["product"] is None


def test_lookup_can_be_disabled(client, monkeypatch):
    (db.DATA_DIR / "options.json").write_text('{"barcode_lookup": false}')
    monkeypatch.setattr(products, "fetch", lambda c: (_ for _ in ()).throw(AssertionError("kein Abruf!")))
    assert client.get("/api/products/4011111111112").json() is None


def test_open_facts_parsing(monkeypatch):
    monkeypatch.setattr(products, "_get_json", lambda url: {"status": 1, "product": {
        "product_name": "Coffee", "product_name_de": "Kaffee", "brands": "Tchibo, X",
        "image_front_url": "https://images.openfoodfacts.org/a.jpg"}})
    p, certain = products.fetch("4006381333931")
    assert certain and p["name"] == "Kaffee" and p["brand"] == "Tchibo" and p["source"] == "openfoodfacts"


def test_sources_failing_gracefully(monkeypatch):
    def boom(url):
        raise OSError("offline")
    monkeypatch.setattr(products, "_get_json", boom)
    assert products.fetch("4006381333931") == (None, False)


def test_offline_miss_is_not_cached(client, monkeypatch):
    """War eine Datenbank nicht erreichbar, wird beim nächsten Scan erneut gefragt."""
    answers = [(None, False), ({"name": "Kaffee", "brand": "", "quantity": "", "category": "",
                                "image_url": "", "source": "test"}, True)]
    monkeypatch.setattr(products, "fetch", lambda c: answers.pop(0))
    assert client.get("/api/products/4011111111113").json() is None
    assert client.get("/api/products/4011111111113").json()["name"] == "Kaffee"


def test_not_found_everywhere_is_cached(client, monkeypatch):
    calls = []
    monkeypatch.setattr(products, "_get_json", lambda url: calls.append(url))  # überall „404“
    assert client.get("/api/products/4011111111114").json() is None
    n = len(calls)
    assert client.get("/api/products/4011111111114").json() is None
    assert len(calls) == n  # sicheres „nicht gefunden“ kommt aus dem Zwischenspeicher


def test_image_download_blocks_home_network():
    for url in ["http://example.com/a.jpg", "https://127.0.0.1/a.jpg", "https://192.168.1.10/x.jpg",
                "https://localhost/x.jpg", "file:///etc/passwd"]:
        assert products.download_image(url) is None, url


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
    conn.execute("DROP TABLE barcode_cache")
    conn.execute("DROP TABLE reminders")
    conn.execute("UPDATE schema_version SET version = 1")
    conn.close()
    conn = db.init()
    assert conn.execute("SELECT version FROM schema_version").fetchone()[0] == len(db.MIGRATIONS)
    assert conn.execute("SELECT name FROM items").fetchone()[0] == "Altbestand"
    conn.close()
    assert list(db.BACKUP_DIR.glob("lager-*-vor-migration-2.db"))
    old = sqlite3.connect(next(db.BACKUP_DIR.glob("*.db")))
    assert old.execute("SELECT version FROM schema_version").fetchone()[0] == 1
