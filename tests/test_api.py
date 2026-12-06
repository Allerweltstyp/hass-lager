import io

from PIL import Image

from app import db, main


def make_loc(client, name, parent=None):
    r = client.post("/api/locations", json={"name": name, "parent_id": parent})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_nested_locations_and_search(client):
    haus = make_loc(client, "Haus")
    keller = make_loc(client, "Keller", haus)
    regal = make_loc(client, "Regal 2", keller)
    kiste = make_loc(client, "Kiste Elektro", regal)

    r = client.post("/api/items", json={"name": "Bohrmaschine", "location_id": kiste,
                                         "tags": ["Werkzeug", "Elektro"]})
    assert r.status_code == 201
    item = r.json()
    assert [p["name"] for p in item["location_path"]] == ["Haus", "Keller", "Regal 2", "Kiste Elektro"]
    assert item["code"].startswith("G-")
    assert item["created_by"] == "Testnutzer"

    # Wortteil, Groß/Klein, Tag und Ort durchsuchbar
    for q in ["maschine", "BOHR", "werkzeug", "regal", "bohr keller"]:
        assert client.get("/api/items", params={"q": q}).json()["total"] == 1, q
    assert client.get("/api/items", params={"q": "säge"}).json()["total"] == 0
    # Filter über Teilbaum
    assert client.get("/api/items", params={"location": keller}).json()["total"] == 1
    assert client.get("/api/items", params={"tag": "Werkzeug"}).json()["total"] == 1

    # Umbenennen eines Ortes aktualisiert den Suchindex
    client.patch(f"/api/locations/{keller}", json={"name": "Werkstatt"})
    assert client.get("/api/items", params={"q": "werkstatt"}).json()["total"] == 1

    loc = client.get(f"/api/locations/{haus}").json()
    assert loc["total_items"] == 1 and loc["children"][0]["name"] == "Werkstatt"


def test_location_cycle_and_delete(client):
    a = make_loc(client, "A")
    b = make_loc(client, "B", a)
    r = client.patch(f"/api/locations/{a}", json={"move": True, "parent_id": b})
    assert r.status_code == 400
    assert client.delete(f"/api/locations/{a}").status_code == 409
    assert client.delete(f"/api/locations/{b}").status_code == 204
    assert client.delete(f"/api/locations/{a}").status_code == 204


def test_update_quantity_history(client):
    loc1, loc2 = make_loc(client, "Schublade"), make_loc(client, "Schrank")
    item = client.post("/api/items", json={"name": "Batterien AA", "quantity": 4,
                                            "min_quantity": 2, "location_id": loc1}).json()
    r = client.post(f"/api/items/{item['id']}/quantity", json={"delta": -3})
    assert r.json()["quantity"] == 1
    assert client.get("/api/items", params={"low_stock": True}).json()["total"] == 1
    r = client.patch(f"/api/items/{item['id']}", json={"location_id": loc2, "lent_to": "Thomas"})
    data = r.json()
    assert data["location_id"] == loc2 and data["lent_to"] == "Thomas" and data["lent_at"]
    actions = [h["action"] for h in data["history"]]
    assert "verschoben" in actions and "verliehen" in actions and "Menge" in actions
    assert client.patch(f"/api/items/{item['id']}", json={"bogus": 1}).status_code == 400
    assert client.patch(f"/api/items/{item['id']}", json={"quantity": -1}).status_code == 422
    assert client.get("/api/stats").json()["lent"] == 1


def test_tags_rename_merge(client):
    a = client.post("/api/items", json={"name": "Kabel", "tags": ["Elektrik"]}).json()
    client.post("/api/items", json={"name": "Lampe", "tags": ["Elektro"]})
    tags = {t["name"]: t["id"] for t in client.get("/api/tags").json()}
    client.patch(f"/api/tags/{tags['Elektrik']}", json={"name": "Elektro"})
    tags = client.get("/api/tags").json()
    assert [(t["name"], t["item_count"]) for t in tags] == [("Elektro", 2)]
    assert client.get(f"/api/items/{a['id']}").json()["tags"] == ["Elektro"]


def test_photos(client):
    item = client.post("/api/items", json={"name": "Kamera"}).json()
    buf = io.BytesIO()
    Image.new("RGB", (3000, 2000), "red").save(buf, "JPEG")
    r = client.post(f"/api/items/{item['id']}/photos",
                    files={"file": ("a.jpg", buf.getvalue(), "image/jpeg")})
    assert r.status_code == 201
    pid = r.json()["id"]
    full = Image.open(io.BytesIO(client.get(f"/api/photos/{pid}").content))
    assert max(full.size) == 1600
    thumb = Image.open(io.BytesIO(client.get(f"/api/photos/{pid}?thumb=true").content))
    assert max(thumb.size) == 400
    bad = client.post(f"/api/items/{item['id']}/photos", files={"file": ("x.jpg", b"nope", "image/jpeg")})
    assert bad.status_code == 400
    assert client.delete(f"/api/items/{item['id']}").status_code == 204
    assert list(db.PHOTO_DIR.iterdir()) == []


def test_only_ingress_allowed(client, monkeypatch):
    monkeypatch.setattr(main, "TRUSTED", {"172.30.32.2"})
    assert client.get("/api/me").status_code == 403


def test_backup(client):
    path = db.backup("test")
    assert path.exists()
