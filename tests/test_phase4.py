import csv
import io
import json
import zipfile

from PIL import Image

from app import db, hass


def _photo(color=(200, 80, 40)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (640, 480), color).save(buf, "JPEG")
    return buf.getvalue()


def _setup(client):
    keller = client.post("/api/locations", json={"name": "Keller"}).json()
    regal = client.post("/api/locations", json={"name": "Regal 2", "parent_id": keller["id"]}).json()
    a = client.post("/api/items", json={"name": "Akkuschrauber", "location_id": regal["id"], "price": 89.99,
                                        "tags": ["Werkzeug"], "purchase_date": "2024-03-15"}).json()
    client.post(f"/api/items/{a['id']}/reminders", json={"text": "Akku laden", "due": "2027-01-01",
                                                         "repeat": "monthly"})
    b = client.post("/api/items", json={"name": "Batterien AA", "location_id": regal["id"], "quantity": 12,
                                        "unit": "Stück", "min_quantity": 4, "lent_to": "Thomas"}).json()
    client.post(f"/api/items/{a['id']}/photos", files={"file": ("a.jpg", _photo(), "image/jpeg")})
    return keller, regal, a, b


def _csv(resp) -> list[dict]:
    text = resp.content.decode("utf-8")
    assert text.startswith("\ufeff")
    return list(csv.DictReader(io.StringIO(text[1:]), delimiter=";"))


def test_export_csv(client):
    _, _, a, _ = _setup(client)
    r = client.get("/api/export/items.csv")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    rows = _csv(r)
    akku = next(x for x in rows if x["Name"] == "Akkuschrauber")
    assert akku["Ort"] == "Keller › Regal 2" and akku["Preis"] == "89,99" and akku["Tags"] == "Werkzeug"
    assert akku["Code"] == a["code"] and akku["Fotos"] == "1" and akku["Kaufdatum"] == "2024-03-15"


def test_import_csv_preview_then_apply(client):
    _setup(client)
    data = ("Name;Ort;Tags;Menge;Preis;Kaufdatum\n"
            "Lötkolben;Keller > Regal 2;Werkzeug, Elektro;;1.234,50;01.02.2023\n"
            "Zange;Garage / Werkbank;;3;;\n"
            ";Keller;;;;\n"
            "Säge;Garage;;viele;;\n").encode("cp1252")
    files = {"file": ("liste.csv", data, "text/csv")}
    preview = client.post("/api/import/csv", files=files).json()
    assert preview["applied"] is False and preview["rows"] == 2 and preview["create"] == 2
    assert preview["new_locations"] == ["Garage", "Garage › Werkbank"]
    assert [e["line"] for e in preview["errors"]] == [4, 5]
    assert client.get("/api/stats").json()["items"] == 2  # Vorschau ändert nichts

    done = client.post("/api/import/csv?apply=true", files=files).json()
    assert done["applied"] and done["create"] == 2
    found = client.get("/api/items", params={"q": "Lötkolben"}).json()["items"][0]
    assert found["location"] == "Keller › Regal 2"  # vorhandener Ort wiederverwendet
    item = client.get(f"/api/items/{found['id']}").json()
    assert item["price"] == 1234.5 and item["purchase_date"] == "2023-02-01"
    assert sorted(item["tags"]) == ["Elektro", "Werkzeug"]
    zange = client.get("/api/items", params={"q": "Zange"}).json()["items"][0]
    assert zange["location"] == "Garage › Werkbank" and zange["quantity"] == 3
    assert list((db.BACKUP_DIR).glob("*vor-import*"))


def test_export_import_roundtrip_updates_by_code(client):
    _setup(client)
    rows = _csv(client.get("/api/export/items.csv"))
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=list(rows[0]), delimiter=";")
    w.writeheader()
    for r in rows:
        if r["Name"] == "Batterien AA":
            r["Menge"] = "2"
        w.writerow(r)
    files = {"file": ("export.csv", out.getvalue().encode("utf-8"), "text/csv")}
    preview = client.post("/api/import/csv", files=files).json()
    assert preview["update"] == 2 and preview["create"] == 0 and not preview["new_locations"]
    client.post("/api/import/csv?apply=true", files=files)
    bat = client.get("/api/items", params={"q": "Batterien"}).json()["items"][0]
    assert bat["quantity"] == 2 and bat["lent_to"] == "Thomas"
    assert client.get("/api/stats").json()["items"] == 2


def _import(client, text: str) -> dict:
    files = {"file": ("liste.csv", text.encode("utf-8"), "text/csv")}
    preview = client.post("/api/import/csv", files=files).json()
    done = client.post("/api/import/csv?apply=true", files=files).json()
    assert done["applied"] and done["new_locations"] == preview["new_locations"]
    return done


def _location_of(client, name: str) -> list[str]:
    found = client.get("/api/items", params={"q": name}).json()["items"][0]
    return [p["name"] for p in client.get(f"/api/items/{found['id']}").json()["location_path"]]


def test_roundtrip_keeps_locations_with_separator_in_name(client):
    haus = client.post("/api/locations", json={"name": "Haus"}).json()
    for i, name in enumerate(["Kabel/Adapter", "Kabel / Stecker", "Schrauben > 5 mm", "Links › Rechts", "Netz\\Strom"]):
        inner = client.post("/api/locations", json={"name": name, "parent_id": haus["id"]}).json()
        top = client.post("/api/locations", json={"name": name}).json()
        client.post("/api/items", json={"name": f"Innen{i}", "location_id": inner["id"]})
        client.post("/api/items", json={"name": f"Oben{i}", "location_id": top["id"]})
    before = client.get("/api/items").json()["items"]
    done = _import(client, client.get("/api/export/items.csv").content.decode("utf-8-sig"))
    assert done["update"] == 10 and done["new_locations"] == []
    after = client.get("/api/items").json()["items"]
    assert {i["name"]: i["location"] for i in after} == {i["name"]: i["location"] for i in before}
    assert _location_of(client, "Innen0") == ["Haus", "Kabel/Adapter"]


def test_import_keeps_slash_in_new_location_of_exported_path(client):
    done = _import(client, "Name;Ort\nHDMI-Kabel;Haus › Kabel/Adapter\n")
    assert done["new_locations"] == ["Haus", "Haus › Kabel/Adapter"]
    assert _location_of(client, "HDMI-Kabel") == ["Haus", "Kabel/Adapter"]


def test_import_finds_slash_name_in_handwritten_path(client):
    haus = client.post("/api/locations", json={"name": "Haus"}).json()
    client.post("/api/locations", json={"name": "Kabel/Adapter", "parent_id": haus["id"]})
    done = _import(client, "Name;Ort\nHDMI-Kabel;Haus/kabel/adapter/Fach 1\n")
    assert done["new_locations"] == ["Haus › Kabel/Adapter › Fach 1"]
    assert _location_of(client, "HDMI-Kabel") == ["Haus", "Kabel/Adapter", "Fach 1"]


def test_import_csv_needs_name_column(client):
    r = client.post("/api/import/csv", files={"file": ("x.csv", b"Ort;Menge\nKeller;2\n", "text/csv")})
    assert r.status_code == 400 and "Name" in r.json()["detail"]


def test_full_export_and_restore(client, tmp_path, monkeypatch):
    keller, regal, a, _ = _setup(client)
    # Ort umhängen, damit ein Eltern-Ort eine höhere ID hat als sein Kind
    neu = client.post("/api/locations", json={"name": "Haus"}).json()
    client.patch(f"/api/locations/{keller['id']}", json={"parent_id": neu["id"], "move": True})
    r = client.get("/api/export/full.zip")
    assert r.status_code == 200
    zf = zipfile.ZipFile(io.BytesIO(r.content))
    assert json.loads(zf.read("manifest.json"))["items"] == 2
    assert any(n.startswith("photos/") for n in zf.namelist())
    assert not list(db.DATA_DIR.glob("lager-export-*.zip"))  # temporäre Datei aufgeräumt

    # Nicht in ein volles Lager
    files = {"file": ("paket.zip", r.content, "application/zip")}
    assert client.post("/api/import/full", files=files).status_code == 409

    # Frisches, leeres Lager
    fresh = tmp_path / "fresh"
    fresh.mkdir()
    monkeypatch.setattr(db, "DATA_DIR", fresh)
    monkeypatch.setattr(db, "DB_PATH", fresh / "lager.db")
    monkeypatch.setattr(db, "PHOTO_DIR", fresh / "photos")
    monkeypatch.setattr(db, "BACKUP_DIR", fresh / "backups")
    db.init().close()
    res = client.post("/api/import/full", files=files).json()
    assert res == {"items": 2, "locations": 3, "photos": 1}
    item = client.get(f"/api/items/{a['id']}").json()
    assert item["code"] == a["code"] and item["tags"] == ["Werkzeug"]
    assert [(r["text"], r["repeat"]) for r in item["reminders"]] == [("Akku laden", "monthly")]
    assert [p["name"] for p in item["location_path"]] == ["Haus", "Keller", "Regal 2"]
    assert client.get(f"/api/photos/{item['photos'][0]['id']}?thumb=true").status_code == 200
    assert client.get("/api/items", params={"q": "schrauber"}).json()["total"] == 1  # Suchindex


def test_restore_rejects_garbage(client):
    r = client.post("/api/import/full", files={"file": ("x.zip", b"kein zip", "application/zip")})
    assert r.status_code == 400


def test_ha_tag(client, monkeypatch):
    monkeypatch.setenv("LAGER_PANEL", "abc123_lager")
    keller, regal, a, _ = _setup(client)
    loc_code = client.get(f"/api/locations/{regal['id']}").json()["code"]
    info = client.get(f"/api/ha/tag/{loc_code}").json()
    assert info["type"] == "location" and info["name"] == "Regal 2" and info["path"] == "Keller"
    assert info["url_path"] == f"/abc123_lager/code/{loc_code}"
    assert [i["name"] for i in info["items"]] == ["Akkuschrauber", "Batterien AA"]
    k = client.get(f"/api/ha/tag/{client.get(f'/api/locations/{keller['id']}').json()['code']}").json()
    assert k["children"] == ["Regal 2"] and k["total_items"] == 2 and k["items"] == []
    it = client.get(f"/api/ha/tag/{a['code'].lower()}").json()
    assert it["type"] == "item" and it["path"] == "Keller › Regal 2"
    assert client.get("/api/ha/tag/L-ZZZZZZ").status_code == 404
    assert client.get("/api/ha/tag/quatsch").status_code == 400


def test_panel_path_from_hostname(monkeypatch):
    monkeypatch.delenv("LAGER_PANEL", raising=False)
    monkeypatch.setattr(hass.socket, "gethostname", lambda: "a0d7b954-lager")
    assert hass.panel_path() == "/a0d7b954_lager"


def test_next_due():
    from app.main import next_due
    d = __import__("datetime").date
    assert next_due(d(2026, 1, 31), "monthly", d(2026, 1, 31)) == d(2026, 2, 28)
    assert next_due(d(2026, 1, 31), "monthly", d(2026, 3, 5)) == d(2026, 3, 31)
    assert next_due(d(2024, 2, 29), "yearly", d(2024, 3, 1)) == d(2025, 2, 28)
    assert next_due(d(2026, 12, 1), "quarterly", d(2026, 12, 1)) == d(2027, 3, 1)
    assert next_due(d(2026, 1, 1), "weekly", d(2026, 1, 20)) == d(2026, 1, 22)
    assert next_due(d(2020, 6, 1), "halfyear", d(2026, 12, 18)) == d(2027, 6, 1)


def test_reminders(client):
    import datetime as dt
    today = dt.date.today()
    past = (today - dt.timedelta(days=3)).isoformat()
    soon = (today + dt.timedelta(days=5)).isoformat()
    item = client.post("/api/items", json={"name": "Rauchmelder Flur"}).json()
    r = client.post(f"/api/items/{item['id']}/reminders",
                    json={"text": "Batterie wechseln", "due": past, "repeat": "yearly"})
    assert r.status_code == 201
    client.post(f"/api/items/{item['id']}/reminders", json={"text": "Testknopf drücken", "due": soon})
    assert client.post(f"/api/items/{item['id']}/reminders",
                       json={"text": "x", "due": soon, "repeat": "stündlich"}).status_code == 400
    rems = client.get(f"/api/items/{item['id']}").json()["reminders"]
    assert [x["text"] for x in rems] == ["Batterie wechseln", "Testknopf drücken"]
    assert client.get("/api/stats").json()["reminders"] == 2

    due = client.get("/api/ha/summary").json()["reminders"]
    assert [x["text"] for x in due] == ["Batterie wechseln"] and due[0]["name"] == "Rauchmelder Flur"

    # Erledigt: jährlich -> nächster Termin in der Zukunft; einmalig -> weg
    after = client.post(f"/api/reminders/{rems[0]['id']}/done").json()
    nxt = next(x for x in after if x["text"] == "Batterie wechseln")["due"]
    assert nxt > today.isoformat()
    after = client.post(f"/api/reminders/{rems[1]['id']}/done").json()
    assert [x["text"] for x in after] == ["Batterie wechseln"]
    assert client.get("/api/ha/summary").json()["reminders"] == []

    client.patch(f"/api/reminders/{rems[0]['id']}", json={"text": "Batterie (9V)", "due": soon, "repeat": ""})
    assert client.get("/api/reminders").json()[0]["text"] == "Batterie (9V)"
    history = [h["action"] for h in client.get(f"/api/items/{item['id']}").json()["history"]]
    assert history.count("erledigt") == 2 and "Erinnerung" in history
    client.delete(f"/api/reminders/{rems[0]['id']}")
    assert client.get("/api/reminders").json() == []
    # Löschen des Gegenstands entfernt seine Erinnerungen
    client.post(f"/api/items/{item['id']}/reminders", json={"text": "y", "due": past})
    client.delete(f"/api/items/{item['id']}")
    assert client.get("/api/reminders").json() == []


def test_import_description_and_clearing_dates(client):
    item = client.post("/api/items", json={"name": "Waschmaschine", "description": "alt",
                                           "purchase_date": "2022-05-01", "warranty_until": "2027-05-01",
                                           "price": 499.0}).json()
    new = "Name;Beschreibung;Info\nBohrhammer;SDS-plus, 800 W;x\n".encode()
    r = client.post("/api/import/csv?apply=true", files={"file": ("a.csv", new, "text/csv")}).json()
    assert "Beschreibung" in r["columns"]
    found = client.get("/api/items", params={"q": "Bohrhammer"}).json()["items"][0]
    assert client.get(f"/api/items/{found['id']}").json()["description"] == "SDS-plus, 800 W"
    # Aktualisieren per Code: leere Zelle löscht, fehlende Spalte (Preis) bleibt
    upd = f"Code;Name;Beschreibung;Kaufdatum;Garantie bis\n{item['code']};Waschmaschine;neu;;\n".encode()
    client.post("/api/import/csv?apply=true", files={"file": ("b.csv", upd, "text/csv")})
    after = client.get(f"/api/items/{item['id']}").json()
    assert after["description"] == "neu" and after["purchase_date"] is None
    assert after["warranty_until"] is None and after["price"] == 499.0


def test_clear_dates_via_edit(client):
    item = client.post("/api/items", json={"name": "TV", "purchase_date": "2022-05-01",
                                           "warranty_until": "2027-05-01"}).json()
    after = client.patch(f"/api/items/{item['id']}", json={"purchase_date": None, "warranty_until": None}).json()
    assert after["purchase_date"] is None and after["warranty_until"] is None


def test_index_has_versioned_assets(client):
    from app import main
    html = client.get("/").text
    assert f'src="static/app.js?v={main.ASSET_VERSION}"' in html
    assert f'href="static/style.css?v={main.ASSET_VERSION}"' in html
    assert "no-store" in client.get("/").headers["cache-control"]
    assert client.get(f"/static/app.js?v={main.ASSET_VERSION}").status_code == 200


def test_api_responses_not_cached(client):
    _, _, a, _ = _setup(client)
    r = client.get(f"/api/items/{a['id']}")
    assert r.headers["Cache-Control"] == "no-store"
    assert "default-src 'self'" in client.get("/").headers["Content-Security-Policy"]
    photo = client.get(f"/api/items/{a['id']}").json()["photos"][0]
    r = client.get(f"/api/photos/{photo['id']}?thumb=true")
    assert r.status_code == 200
    assert "immutable" in r.headers["Cache-Control"]
