import csv
import io
import json
import zipfile


def _setup(client):
    keller = client.post("/api/locations", json={"name": "Keller"}).json()
    item = client.post("/api/items", json={"name": "Grillkohle", "location_id": keller["id"], "quantity": 0,
                                           "min_quantity": 1, "unit": "Sack", "tags": ["Garten"],
                                           "lent_to": "Nachbar"}).json()
    client.post(f"/api/items/{item['id']}/reminders", json={"text": "Prüfen", "due": "2000-01-01"})
    return keller, item


def test_archive_hides_item_everywhere(client):
    keller, item = _setup(client)
    assert client.get("/api/stats").json()["low_stock"] == 1
    r = client.post(f"/api/items/{item['id']}/archive", json={"reason": "verbraucht"}).json()
    assert r["archived_at"] and r["archived_reason"] == "verbraucht" and r["archived_from"] == "Keller"
    assert r["location_id"] is None and r["lent_to"] == ""
    stats = client.get("/api/stats").json()
    assert stats["items"] == 0 and stats["archived"] == 1 and stats["low_stock"] == 0
    assert stats["lent"] == 0 and stats["reminders"] == 0
    assert client.get("/api/items?q=grill").json()["total"] == 0
    assert client.get("/api/items?q=grill").json()["other"] == 1
    assert client.get(f"/api/locations/{keller['id']}").json()["total_items"] == 0
    assert client.get("/api/tags").json()[0]["item_count"] == 0
    summary = client.get("/api/ha/summary").json()
    assert summary["items"] == 0 and not summary["low_stock"] and not summary["reminders"]
    assert client.get("/api/reminders").json() == []
    # Im Archiv auffindbar – auch über den früheren Ort
    arch = client.get("/api/items?archived=true").json()
    assert arch["total"] == 1 and arch["items"][0]["archived_reason"] == "verbraucht"
    assert client.get("/api/items?archived=true&q=keller").json()["total"] == 1
    # Leerer Ort lässt sich löschen, der Archiv-Eintrag bleibt
    assert client.delete(f"/api/locations/{keller['id']}").status_code in (200, 204)
    assert client.get(f"/api/items/{item['id']}").json()["archived_from"] == "Keller"
    # Doppelt archivieren geht nicht, verschieben auch nicht
    assert client.post(f"/api/items/{item['id']}/archive", json={}).status_code == 409


def test_restore(client):
    keller, item = _setup(client)
    client.post(f"/api/items/{item['id']}/archive", json={"reason": "verbraucht"})
    assert client.patch(f"/api/items/{item['id']}", json={"location_id": keller["id"]}).status_code == 409
    assert client.post(f"/api/items/{item['id']}/restore", json={"location_id": 999}).status_code == 404
    r = client.post(f"/api/items/{item['id']}/restore", json={"location_id": keller["id"], "quantity": 3}).json()
    assert r["archived_at"] is None and r["location_id"] == keller["id"] and r["quantity"] == 3
    assert r["archived_reason"] == "" and r["archived_from"] == ""
    assert [h["action"] for h in r["history"]][:2] == ["aus dem Archiv geholt", "archiviert"]
    assert client.get("/api/items?q=grill").json()["total"] == 1
    assert client.post(f"/api/items/{item['id']}/restore", json={}).status_code == 409


def test_scan_finds_archived_item(client):
    item = client.post("/api/items", json={"name": "Kaffee", "barcode": "4006381333931"}).json()
    client.post(f"/api/items/{item['id']}/archive", json={"reason": "verbraucht"})
    r = client.get("/api/scan/4006381333931").json()
    assert r["type"] == "items" and r["items"][0]["archived_at"]
    assert client.get(f"/api/ha/tag/{item['code']}").json()["archived"] is True


def test_archive_in_exports(client):
    _, item = _setup(client)
    client.post(f"/api/items/{item['id']}/archive", json={"reason": "verkauft"})
    text = client.get("/api/export/items.csv").content.decode("utf-8-sig")
    row = next(csv.DictReader(io.StringIO(text), delimiter=";"))
    assert row["Archiv-Grund"] == "verkauft" and row["Zuletzt in"] == "Keller" and row["Archiviert am"]
    data = zipfile.ZipFile(io.BytesIO(client.get("/api/export/full.zip").content))
    assert json.loads(data.read("data.json"))["items"][0]["archived_reason"] == "verkauft"
