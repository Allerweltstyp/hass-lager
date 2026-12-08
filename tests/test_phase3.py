import datetime as dt
import json

from app import hass, main


def test_token_access_only_for_api(client, monkeypatch):
    monkeypatch.setattr(main, "TRUSTED", {"172.30.32.2"})  # Testclient ist nicht der Ingress
    token = hass.api_token()
    assert client.get("/api/ha/summary").status_code == 403
    assert client.get("/api/ha/summary", headers={"Authorization": "Bearer falsch"}).status_code == 403
    assert client.get("/api/ha/summary", headers={"Authorization": f"Bearer {token}"}).status_code == 200
    assert client.get("/", headers={"Authorization": f"Bearer {token}"}).status_code == 403
    assert hass.api_token() == token  # bleibt stabil
    assert oct(hass.token_path().stat().st_mode)[-3:] == "600"


def test_summary(client):
    soon = (dt.date.today() + dt.timedelta(days=10)).isoformat()
    later = (dt.date.today() + dt.timedelta(days=100)).isoformat()
    past = (dt.date.today() - dt.timedelta(days=1)).isoformat()
    client.post("/api/items", json={"name": "Akkuschrauber", "lent_to": "Thomas"})
    client.post("/api/items", json={"name": "Batterien", "quantity": 1, "min_quantity": 4})
    client.post("/api/items", json={"name": "Kabel", "quantity": 9, "min_quantity": 4})
    client.post("/api/items", json={"name": "TV", "warranty_until": soon})
    client.post("/api/items", json={"name": "Herd", "warranty_until": later})
    client.post("/api/items", json={"name": "Alt", "warranty_until": past})
    s = client.get("/api/ha/summary").json()
    assert s["items"] == 6
    assert [i["name"] for i in s["lent"]] == ["Akkuschrauber"] and s["lent"][0]["lent_at"]
    assert [i["name"] for i in s["low_stock"]] == ["Batterien"]
    assert [i["name"] for i in s["warranty"]] == ["TV"]
    assert [i["name"] for i in client.get("/api/ha/summary?warranty_days=120").json()["warranty"]] == ["TV", "Herd"]


def test_install_into_ha_config(client, tmp_path, monkeypatch):
    monkeypatch.setattr(hass.socket, "gethostname", lambda: "a0d7b954-lager")
    cfg = tmp_path / "homeassistant"
    cfg.mkdir()
    steps = hass.install(cfg)
    comp = cfg / "custom_components" / "lager"
    assert (comp / "manifest.json").exists() and (comp / "translations" / "de.json").exists()
    assert (cfg / "blueprints" / "automation" / "lager" / "wo_ist.yaml").exists()
    conn = json.loads((comp / "connection.json").read_text())
    assert conn == {"url": "http://a0d7b954-lager:8099", "token": hass.api_token()}
    assert any("neu starten" in s for s in steps)
    # zweiter Start: nichts zu tun, Version gleich
    (comp / "marker").write_text("x")
    assert hass.install(cfg) == []
    assert (comp / "marker").exists()
    # neue Version -> Ordner wird ersetzt, connection.json neu geschrieben
    manifest = json.loads((comp / "manifest.json").read_text())
    manifest["version"] = "0.0.1"
    (comp / "manifest.json").write_text(json.dumps(manifest))
    assert hass.install(cfg)
    assert not (comp / "marker").exists() and (comp / "connection.json").exists()
    # ohne gemappte HA-Konfiguration passiert nichts
    assert hass.install(tmp_path / "fehlt") == []


def test_addon_and_integration_versions_match():
    import yaml  # noqa: PLC0415
    root = hass.BUNDLE_DIR.parent
    addon = yaml.safe_load((root / "config.yaml").read_text())["version"]
    integ = json.loads((hass.BUNDLE_DIR / "custom_components" / "lager" / "manifest.json").read_text())["version"]
    assert addon == integ
