"""Daten regelmäßig abholen; Einkaufsliste und Erinnerungen pflegen."""
from __future__ import annotations

import logging
import time
from datetime import timedelta

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import LagerApi, LagerAuthError, LagerError
from .const import (
    CONF_LEND_DAYS, CONF_NOTIFY_SERVICE, CONF_PERSISTENT, CONF_SHOPPING_LIST, CONF_WARRANTY_DAYS,
    DEFAULT_LEND_DAYS, DEFAULT_WARRANTY_DAYS, DOMAIN, EVENT_REMINDER, UPDATE_SECONDS,
)

_LOGGER = logging.getLogger(__name__)
STORE_VERSION = 1


class LagerCoordinator(DataUpdateCoordinator[dict]):
    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, api: LagerApi) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN,
                         update_interval=timedelta(seconds=UPDATE_SECONDS))
        self.api = api
        self._store: Store[dict] = Store(hass, STORE_VERSION, f"{DOMAIN}.{entry.entry_id}")
        self._state: dict = {"shopping": [], "reminded": []}

    def option(self, key: str, default=None):
        return self.config_entry.options.get(key, default)

    async def async_load_state(self) -> None:
        self._state = {**self._state, **(await self._store.async_load() or {})}

    async def _async_update_data(self) -> dict:
        try:
            data = await self.api.summary(int(self.option(CONF_WARRANTY_DAYS, DEFAULT_WARRANTY_DAYS)))
        except LagerAuthError as exc:
            raise ConfigEntryAuthFailed("Token ungültig") from exc
        except LagerError as exc:
            raise UpdateFailed(f"Lager nicht erreichbar: {exc}") from exc
        await self._sync_shopping_list(data)
        return data

    # ------------------------------------------------------------------ Einkaufsliste
    async def _sync_shopping_list(self, data: dict) -> None:
        target = self.option(CONF_SHOPPING_LIST)
        low = {i["id"]: i for i in data["low_stock"]}
        added = set(self._state["shopping"])
        if target:
            for item_id in sorted(set(low) - added):
                try:
                    await self.hass.services.async_call(
                        "todo", "add_item", {"item": low[item_id]["name"]},
                        target={"entity_id": target}, blocking=True,
                    )
                except HomeAssistantError as exc:
                    _LOGGER.warning("Konnte %s nicht auf %s setzen: %s", low[item_id]["name"], target, exc)
                    continue
                added.add(item_id)
        # Was wieder aufgefüllt ist, darf beim nächsten Unterschreiten erneut auf die Liste
        new_state = sorted(added & set(low))
        if new_state != self._state["shopping"]:
            self._state["shopping"] = new_state
            await self._store.async_save(self._state)

    # ------------------------------------------------------------------ Erinnerungen
    def due_reminders(self, data: dict, now: float | None = None) -> list[dict]:
        now = now or time.time()
        lend_days = int(self.option(CONF_LEND_DAYS, DEFAULT_LEND_DAYS))
        result = []
        for i in data["lent"]:
            if lend_days and i.get("lent_at") and now - i["lent_at"] >= lend_days * 86400:
                days = int((now - i["lent_at"]) // 86400)
                result.append({"key": f"lend:{i['id']}:{int(i['lent_at'])}", "type": "lent", "item_id": i["id"],
                               "name": i["name"], "text": f"{i['name']} ist seit {days} Tagen an {i['lent_to']} verliehen."})
        for i in data["warranty"]:
            date = ".".join(reversed(i["warranty_until"].split("-")))
            result.append({"key": f"warranty:{i['id']}:{i['warranty_until']}", "type": "warranty", "item_id": i["id"],
                           "name": i["name"], "text": f"Die Garantie für {i['name']} endet am {date}."})
        for r in data.get("reminders", []):
            date = ".".join(reversed(r["due"].split("-")))
            result.append({"key": f"custom:{r['id']}:{r['due']}", "type": "reminder", "item_id": r["item_id"],
                           "name": r["name"], "text": f"{r['name']}: {r['text']} (fällig {date})."})
        return result

    async def async_check_reminders(self, *_args) -> None:
        if not self.data:
            return
        due = self.due_reminders(self.data)
        reminded = set(self._state["reminded"])
        new = [r for r in due if r["key"] not in reminded]
        if new:
            message = "\n".join(f"- {r['text']}" for r in new)
            if self.option(CONF_PERSISTENT, True):
                persistent_notification.async_create(
                    self.hass, message, title="Lager: Erinnerungen", notification_id=f"{DOMAIN}_reminders")
            service = (self.option(CONF_NOTIFY_SERVICE) or "").strip()
            if service:
                domain, _, name = service.partition(".")
                try:
                    await self.hass.services.async_call(
                        domain, name, {"title": "Lager: Erinnerungen", "message": message}, blocking=True)
                except HomeAssistantError as exc:
                    _LOGGER.warning("Benachrichtigung über %s fehlgeschlagen: %s", service, exc)
            for r in new:
                self.hass.bus.async_fire(EVENT_REMINDER, {k: r[k] for k in ("type", "item_id", "name", "text")})
        # nur aktuelle Schlüssel behalten (zurückgegeben/verlängert = neu erinnerbar)
        keep = sorted({r["key"] for r in due})
        if keep != self._state["reminded"]:
            self._state["reminded"] = keep
            await self._store.async_save(self._state)
