import shutil
import time
from pathlib import Path
from unittest.mock import patch

import pytest
from homeassistant import config_entries
from homeassistant.components import conversation
from homeassistant.core import Context, HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry, async_capture_events, async_mock_service,
)

from custom_components.lager import config_flow, speech
from custom_components.lager.const import DOMAIN

URL = "http://a0d7b954-lager:8099"
TOKEN = "geheim"
BLUEPRINT = Path(__file__).resolve().parents[1] / "lager" / "ha" / "blueprints" / "automation" / "lager" / "wo_ist.yaml"


def summary(**over):
    data = {
        "items": 12, "locations": 4, "tags": 3,
        "lent": [{"id": 1, "name": "Akkuschrauber", "code": "G-AAAAAA", "location": "Haus › Garage",
                  "lent_to": "Thomas", "lent_at": time.time() - 40 * 86400}],
        "low_stock": [{"id": 2, "name": "Batterien AA", "code": "G-BBBBBB", "location": "Haus › Keller",
                       "quantity": 1, "min_quantity": 4, "unit": "Stück"}],
        "warranty": [{"id": 3, "name": "Waschmaschine", "code": "G-CCCCCC", "location": "Haus › Bad",
                      "warranty_until": "2027-01-01"}],
        "reminders": [{"id": 7, "item_id": 4, "name": "Rauchmelder Flur", "code": "G-DDDDDD",
                       "location": "Haus › Flur", "text": "Batterie wechseln", "due": "2026-12-01",
                       "repeat": "yearly"}],
    }
    data.update(over)
    return data


@pytest.fixture
def connection_file(tmp_path, monkeypatch):
    path = tmp_path / "connection.json"
    monkeypatch.setattr(config_flow, "CONNECTION_FILE", path)
    return path


def mock_summary(aioclient_mock, data=None, status=200):
    aioclient_mock.get(f"{URL}/api/ha/summary", json=data or summary(), status=status)


async def test_flow_finds_addon(hass: HomeAssistant, aioclient_mock, connection_file):
    connection_file.write_text(f'{{"url": "{URL}", "token": "{TOKEN}"}}')
    mock_summary(aioclient_mock)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "confirm"
    with patch("custom_components.lager.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"url": URL, "token": TOKEN}
    assert aioclient_mock.mock_calls[0][3]["Authorization"] == f"Bearer {TOKEN}"


async def test_flow_manual_with_errors(hass: HomeAssistant, aioclient_mock, connection_file):
    mock_summary(aioclient_mock, status=403)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["step_id"] == "manual"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"url": URL, "token": "falsch"})
    assert result["errors"] == {"base": "invalid_auth"}
    aioclient_mock.clear_requests()
    mock_summary(aioclient_mock)
    with patch("custom_components.lager.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"url": URL, "token": TOKEN})
    assert result["type"] is FlowResultType.CREATE_ENTRY


@pytest.fixture
async def setup(hass: HomeAssistant, aioclient_mock, connection_file):
    mock_summary(aioclient_mock)
    todo = async_mock_service(hass, "todo", "add_item")
    notify = async_mock_service(hass, "notify", "handy")
    events = async_capture_events(hass, "lager_reminder")
    entry = MockConfigEntry(domain=DOMAIN, data={"url": URL, "token": TOKEN}, options={
        "shopping_list": "todo.einkauf", "lend_days": 28, "warranty_days": 30,
        "persistent_notification": True, "notify_service": "notify.handy"})
    entry.add_to_hass(hass)
    with patch("custom_components.lager.coordinator.persistent_notification.async_create") as pn:
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        yield {"entry": entry, "todo": todo, "notify": notify, "events": events, "pn": pn}


def state(hass, key):
    ent = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{next(iter(hass.config_entries.async_entries(DOMAIN))).entry_id}_{key}")
    return hass.states.get(ent)


async def test_sensors(hass: HomeAssistant, setup):
    assert state(hass, "items").state == "12"
    assert state(hass, "locations").state == "4"
    assert state(hass, "lent").attributes["gegenstaende"][0]["an"] == "Thomas"
    assert state(hass, "low_stock").state == "1"
    assert state(hass, "warranty").attributes["gegenstaende"][0]["garantie_bis"] == "2027-01-01"
    assert state(hass, "reminders").state == "1"
    assert state(hass, "reminders").attributes["gegenstaende"][0]["erinnerung"] == "Batterie wechseln"


async def test_shopping_list_once(hass: HomeAssistant, setup):
    coordinator = setup["entry"].runtime_data
    assert [c.data["item"] for c in setup["todo"]] == ["Batterien AA"]
    assert setup["todo"][0].data["entity_id"] in ("todo.einkauf", ["todo.einkauf"])
    await coordinator.async_refresh()
    assert len(setup["todo"]) == 1  # nicht doppelt
    # aufgefüllt -> später wieder zu wenig -> erneut auf die Liste
    with patch.object(coordinator.api, "summary", return_value=summary(low_stock=[])):
        await coordinator.async_refresh()
    await coordinator.async_refresh()
    assert len(setup["todo"]) == 2


async def test_reminders_once(hass: HomeAssistant, setup):
    coordinator = setup["entry"].runtime_data
    assert len(setup["notify"]) == 1
    msg = setup["notify"][0].data["message"]
    assert "Akkuschrauber ist seit 40 Tagen an Thomas verliehen" in msg
    assert "Garantie für Waschmaschine endet am 01.01.2027" in msg
    assert "Rauchmelder Flur: Batterie wechseln (fällig 01.12.2026)." in msg
    assert setup["pn"].call_count == 1
    assert {e.data["type"] for e in setup["events"]} == {"lent", "warranty", "reminder"}
    await coordinator.async_check_reminders()
    assert len(setup["notify"]) == 1
    # erledigt und neu fällig (neues Datum) -> erneute Erinnerung
    rem = {**summary()["reminders"][0], "due": "2027-12-01"}
    with patch.object(coordinator.api, "summary", return_value=summary(reminders=[rem])):
        await coordinator.async_refresh()
    await coordinator.async_check_reminders()
    assert len(setup["notify"]) == 2 and "fällig 01.12.2027" in setup["notify"][1].data["message"]


async def test_find_and_speech(hass: HomeAssistant, setup, aioclient_mock):
    aioclient_mock.get(f"{URL}/api/items", json={"total": 1, "items": [
        {"id": 5, "name": "Bohrmaschine", "code": "G-DDDDDD", "location": "Haus › Keller › Regal 2",
         "quantity": None, "unit": "", "lent_to": "", "tags": ["Werkzeug"]}]})
    res = await hass.services.async_call(DOMAIN, "find", {"query": "bohrmaschine"}, blocking=True, return_response=True)
    assert res["speech"] == "Bohrmaschine ist in Haus, Keller, Regal 2."
    assert res["items"][0]["code"] == "G-DDDDDD"


async def test_change_quantity(hass: HomeAssistant, setup, aioclient_mock):
    aioclient_mock.get(f"{URL}/api/scan/G-BBBBBB", json={"type": "item", "item": {"id": 2, "name": "Batterien AA"}})
    aioclient_mock.post(f"{URL}/api/items/2/quantity", json={"quantity": 0})
    res = await hass.services.async_call(DOMAIN, "change_quantity", {"code": "G-BBBBBB", "delta": -1},
                                         blocking=True, return_response=True)
    assert res == {"name": "Batterien AA", "quantity": 0}
    aioclient_mock.get(f"{URL}/api/scan/nix", json={"type": "barcode", "code": "nix"})
    with pytest.raises(Exception, match="Kein Gegenstand"):
        await hass.services.async_call(DOMAIN, "change_quantity", {"code": "nix"}, blocking=True)


async def test_assist_blueprint(hass: HomeAssistant, setup, aioclient_mock):
    """„Wo ist der Akkuschrauber?“ über Assist – mit dem mitgelieferten Blueprint."""
    target = Path(hass.config.path("blueprints/automation/lager/wo_ist.yaml"))
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(BLUEPRINT, target)
    aioclient_mock.get(f"{URL}/api/items", json={"total": 1, "items": [
        {"id": 1, "name": "Akkuschrauber", "code": "G-AAAAAA", "location": "Haus › Garage",
         "quantity": None, "unit": "", "lent_to": "Thomas", "tags": []}]})
    assert await async_setup_component(hass, "homeassistant", {})
    assert await async_setup_component(hass, "conversation", {})
    assert await async_setup_component(hass, "automation", {
        "automation": {"use_blueprint": {"path": "lager/wo_ist.yaml", "input": {}}}})
    await hass.async_block_till_done()
    for sentence in ["Wo ist der Akkuschrauber", "wo habe ich den Akkuschrauber hingelegt"]:
        result = await conversation.async_converse(hass, sentence, None, Context(), language="de")
        assert result.response.speech["plain"]["speech"] == "Akkuschrauber ist an Thomas verliehen.", sentence
    query = [c for c in aioclient_mock.mock_calls if "/api/items" in str(c[1])][-1][1].query["q"]
    assert query.lower() == "akkuschrauber"


def test_speech_variants():
    item = {"name": "Kabel", "location": "Keller › Kiste", "quantity": 3, "unit": "", "lent_to": ""}
    assert speech.answer("x", 0, []) == "Zu x habe ich im Lager nichts gefunden."
    assert speech.answer("kabel", 1, [item]) == "Kabel (3 Stück) ist in Keller, Kiste."
    many = speech.answer("k", 5, [item, {**item, "name": "Kiste", "quantity": None, "location": ""}])
    assert many.startswith("Ich habe 5 Treffer: Kabel (3 Stück) ist in Keller, Kiste; Kiste hat keinen Lagerort")
    assert many.endswith("und weitere – schau in der Lager-App nach.")


TAG_INFO = {
    "type": "location", "code": "L-ABCDEF", "name": "Kiste Elektro", "path": "Keller › Regal 2",
    "url_path": "/a0d7b954_lager/code/L-ABCDEF", "children": [],
    "items": [{"name": "Lötkolben", "quantity": None, "unit": "", "lent_to": ""},
              {"name": "Batterien AA", "quantity": 12, "unit": "Stück", "lent_to": ""},
              {"name": "Multimeter", "quantity": None, "unit": "", "lent_to": "Thomas"}],
    "total_items": 3,
}


def nfc_calls(setup):
    """Aufrufe des allgemeinen Dienstes ohne die Erinnerungen beim Einrichten."""
    return [c for c in setup["notify"] if not c.data["title"].startswith("Lager: Erinnerungen")]


def phone(hass):
    """Ein Handy mit der Home-Assistant-App (mobile_app-Eintrag + Gerät)."""
    from homeassistant.helpers import device_registry as dr
    mobile = MockConfigEntry(domain="mobile_app", data={"device_name": "Test Handy", "device_id": "abc"})
    mobile.add_to_hass(hass)
    return dr.async_get(hass).async_get_or_create(
        config_entry_id=mobile.entry_id, identifiers={("mobile_app", "abc")}, name="Test Handy").id


async def test_nfc_tag_notifies_scanning_phone(hass: HomeAssistant, setup, aioclient_mock):
    aioclient_mock.get(f"{URL}/api/ha/tag/L-ABCDEF", json=TAG_INFO)
    sent = async_mock_service(hass, "notify", "mobile_app_test_handy")
    events = async_capture_events(hass, "lager_tag_scanned")
    device_id = phone(hass)

    hass.bus.async_fire("tag_scanned", {"tag_id": "lager-L-ABCDEF", "device_id": device_id})
    hass.bus.async_fire("tag_scanned", {"tag_id": "garagentor", "device_id": device_id})  # nicht unserer
    await hass.async_block_till_done()

    assert len(sent) == 1
    data = sent[0].data
    assert data["title"] == "📦 Kiste Elektro"
    assert data["message"].splitlines() == [
        "Keller › Regal 2", "• Lötkolben", "• Batterien AA (12 Stück)", "• Multimeter – bei Thomas"]
    assert data["data"]["url"] == "/a0d7b954_lager/code/L-ABCDEF"
    assert data["data"]["clickAction"] == data["data"]["url"]
    assert not nfc_calls(setup)  # nicht an den allgemeinen Dienst
    assert [e.data for e in events] == [
        {"code": "L-ABCDEF", "device_id": device_id, "type": "location", "name": "Kiste Elektro"}]


async def test_nfc_unknown_tag_and_fallback(hass: HomeAssistant, setup, aioclient_mock):
    aioclient_mock.get(f"{URL}/api/ha/tag/L-ZZZZZZ", status=404, json={"detail": "weg"})
    hass.bus.async_fire("tag_scanned", {"tag_id": "lager-l-zzzzzz", "device_id": None})
    await hass.async_block_till_done()
    # Kein bekanntes Handy -> eingestellter Benachrichtigungsdienst
    assert len(nfc_calls(setup)) == 1
    assert "gehört zu keinem" in nfc_calls(setup)[0].data["message"]


async def test_nfc_notification_can_be_disabled(hass: HomeAssistant, setup, aioclient_mock):
    entry = setup["entry"]
    aioclient_mock.get(f"{URL}/api/ha/tag/L-ABCDEF", json=TAG_INFO)
    hass.config_entries.async_update_entry(entry, options={**entry.options, "nfc_notify": False})
    await hass.async_block_till_done()
    events = async_capture_events(hass, "lager_tag_scanned")
    hass.bus.async_fire("tag_scanned", {"tag_id": "lager-L-ABCDEF"})
    await hass.async_block_till_done()
    assert not nfc_calls(setup) and len(events) == 1


def test_nfc_compose_long_and_item():
    from custom_components.lager import nfc
    info = {**TAG_INFO, "items": [{"name": f"Teil {i}", "quantity": None, "unit": "", "lent_to": ""}
                                  for i in range(20)], "total_items": 25, "children": ["Fach A"]}
    title, msg = nfc.compose(info)
    lines = msg.splitlines()
    assert lines[1] == "Darin: Fach A" and "… und 8 weitere" in lines
    assert lines[-1] == "Insgesamt 25 Gegenstände inkl. Unterorte"
    title, msg = nfc.compose({"type": "item", "name": "Bohrer", "path": "Keller", "quantity": 2,
                              "unit": "", "lent_to": ""})
    assert title == "🏷 Bohrer" and msg == "Ort: Keller\nMenge: 2"
    title, msg = nfc.compose({"type": "item", "name": "Kaffee", "path": "", "quantity": 0, "unit": "",
                              "lent_to": "", "archived": True})
    assert title == "🗄 Kaffee" and "Archiv" in msg
    assert nfc.code_from_tag("LAGER-g-abcdef") == "G-ABCDEF" and nfc.code_from_tag("lager-xyz") is None
