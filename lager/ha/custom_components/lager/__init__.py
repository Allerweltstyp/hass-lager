"""Lager – Home-Assistant-Integration für die Lager-App."""
from __future__ import annotations

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import Event, HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.typing import ConfigType

from . import nfc, speech
from .api import LagerApi, LagerError
from .config_flow import read_connection
from .const import CONF_TOKEN, CONF_URL, DOMAIN, REMINDER_HOUR
from .coordinator import LagerCoordinator

PLATFORMS = [Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

FIND_SCHEMA = vol.Schema({
    vol.Required("query"): cv.string,
    vol.Optional("limit", default=5): vol.All(vol.Coerce(int), vol.Range(min=1, max=50)),
})
QUANTITY_SCHEMA = vol.Schema({
    vol.Required("code"): cv.string,
    vol.Optional("delta", default=-1): vol.Coerce(int),
})


def _coordinator(hass: HomeAssistant) -> LagerCoordinator:
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is ConfigEntryState.LOADED:
            return entry.runtime_data
    raise ServiceValidationError("Die Lager-Integration ist nicht eingerichtet oder nicht erreichbar.")


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    async def find(call: ServiceCall) -> ServiceResponse:
        coordinator = _coordinator(hass)
        query = call.data["query"].strip()
        try:
            result = await coordinator.api.search(query, call.data["limit"])
        except LagerError as exc:
            raise ServiceValidationError(f"Suche fehlgeschlagen: {exc}") from exc
        items = [
            {k: i.get(k) for k in ("id", "name", "code", "location", "quantity", "unit", "lent_to", "tags")}
            for i in result["items"]
        ]
        return {"total": result["total"], "items": items,
                "speech": speech.answer(query, result["total"], items)}

    async def change_quantity(call: ServiceCall) -> ServiceResponse:
        coordinator = _coordinator(hass)
        try:
            found = await coordinator.api.scan(call.data["code"])
        except LagerError as exc:
            raise ServiceValidationError(f"Lager nicht erreichbar: {exc}") from exc
        if found["type"] == "item":
            item = found["item"]
        elif found["type"] == "items" and len(found["items"]) == 1:
            item = found["items"][0]
        elif found["type"] == "items":
            raise ServiceValidationError(f"Mehrere Gegenstände haben den Code {call.data['code']}.")
        else:
            raise ServiceValidationError(f"Kein Gegenstand mit dem Code {call.data['code']} gefunden.")
        result = await coordinator.api.change_quantity(item["id"], call.data["delta"])
        await coordinator.async_request_refresh()
        return {"name": item["name"], "quantity": result["quantity"]}

    hass.services.async_register(DOMAIN, "find", find, schema=FIND_SCHEMA,
                                 supports_response=SupportsResponse.ONLY)
    hass.services.async_register(DOMAIN, "change_quantity", change_quantity, schema=QUANTITY_SCHEMA,
                                 supports_response=SupportsResponse.OPTIONAL)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    # Hat die App neue Zugangsdaten hinterlegt (z. B. neu installiert), übernehmen
    conn = await hass.async_add_executor_job(read_connection)
    if conn and conn != {CONF_URL: entry.data.get(CONF_URL), CONF_TOKEN: entry.data.get(CONF_TOKEN)}:
        hass.config_entries.async_update_entry(entry, data=conn)

    api = LagerApi(async_get_clientsession(hass), entry.data[CONF_URL], entry.data[CONF_TOKEN])
    coordinator = LagerCoordinator(hass, entry, api)
    await coordinator.async_load_state()
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(async_track_time_change(
        hass, coordinator.async_check_reminders, hour=REMINDER_HOUR, minute=0, second=0))
    entry.async_on_unload(entry.add_update_listener(_options_updated))

    async def tag_scanned(event: Event) -> None:
        await nfc.async_handle_tag(hass, coordinator, event)

    entry.async_on_unload(hass.bus.async_listen("tag_scanned", tag_scanned))
    hass.async_create_task(coordinator.async_check_reminders())
    return True


async def _options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
