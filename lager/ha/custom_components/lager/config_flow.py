"""Einrichtung: findet das Add-on automatisch (connection.json), sonst manuell."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import LagerApi, LagerAuthError, LagerError
from .const import (
    CONF_LEND_DAYS, CONF_NFC_NOTIFY, CONF_NOTIFY_SERVICE, CONF_PERSISTENT, CONF_SHOPPING_LIST, CONF_TOKEN, CONF_URL,
    CONF_WARRANTY_DAYS, DEFAULT_LEND_DAYS, DEFAULT_WARRANTY_DAYS, DOMAIN,
)

CONNECTION_FILE = Path(__file__).parent / "connection.json"


def read_connection() -> dict | None:
    """Vom Add-on hinterlegte Zugangsdaten (URL + Token)."""
    try:
        data = json.loads(CONNECTION_FILE.read_text("utf-8"))
    except (OSError, ValueError):
        return None
    if isinstance(data, dict) and data.get(CONF_URL) and data.get(CONF_TOKEN):
        return {CONF_URL: data[CONF_URL], CONF_TOKEN: data[CONF_TOKEN]}
    return None


async def validate(hass: HomeAssistant, data: dict) -> str | None:
    api = LagerApi(async_get_clientsession(hass), data[CONF_URL], data[CONF_TOKEN])
    try:
        await api.summary(0)
    except LagerAuthError:
        return "invalid_auth"
    except LagerError:
        return "cannot_connect"
    return None


class LagerConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._conn: dict | None = None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        self._conn = await self.hass.async_add_executor_job(read_connection)
        if self._conn:
            return await self.async_step_confirm()
        return await self.async_step_manual()

    async def async_step_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            if not (err := await validate(self.hass, self._conn)):
                return self.async_create_entry(title="Lager", data=self._conn)
            errors["base"] = err
        return self.async_show_form(step_id="confirm", errors=errors,
                                    description_placeholders={"url": self._conn[CONF_URL]})

    async def async_step_manual(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            if not (err := await validate(self.hass, user_input)):
                return self.async_create_entry(title="Lager", data=user_input)
            errors["base"] = err
        schema = vol.Schema({
            vol.Required(CONF_URL, default=(user_input or {}).get(CONF_URL, "http://")): str,
            vol.Required(CONF_TOKEN): str,
        })
        return self.async_show_form(step_id="manual", data_schema=schema, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return LagerOptionsFlow()


class LagerOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        o = self.config_entry.options
        shopping = {"suggested_value": o.get(CONF_SHOPPING_LIST)}
        notify = {"suggested_value": o.get(CONF_NOTIFY_SERVICE)}
        schema = vol.Schema({
            vol.Optional(CONF_SHOPPING_LIST, description=shopping):
                selector.EntitySelector(selector.EntitySelectorConfig(domain="todo")),
            vol.Required(CONF_LEND_DAYS, default=o.get(CONF_LEND_DAYS, DEFAULT_LEND_DAYS)):
                selector.NumberSelector(selector.NumberSelectorConfig(
                    min=0, max=365, step=1, mode=selector.NumberSelectorMode.BOX, unit_of_measurement="Tage")),
            vol.Required(CONF_WARRANTY_DAYS, default=o.get(CONF_WARRANTY_DAYS, DEFAULT_WARRANTY_DAYS)):
                selector.NumberSelector(selector.NumberSelectorConfig(
                    min=0, max=365, step=1, mode=selector.NumberSelectorMode.BOX, unit_of_measurement="Tage")),
            vol.Required(CONF_PERSISTENT, default=o.get(CONF_PERSISTENT, True)): selector.BooleanSelector(),
            vol.Optional(CONF_NOTIFY_SERVICE, description=notify): selector.TextSelector(),
            vol.Required(CONF_NFC_NOTIFY, default=o.get(CONF_NFC_NOTIFY, True)): selector.BooleanSelector(),
        })
        return self.async_show_form(step_id="init", data_schema=schema)
