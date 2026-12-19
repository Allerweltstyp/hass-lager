"""NFC-Tags: Ein Tag mit der ID „lager-<Code>“ zeigt den Inhalt als Benachrichtigung.

Die Home-Assistant-App meldet jeden gescannten Tag als Ereignis ``tag_scanned`` (mit dem
Gerät, das gescannt hat). Gehört der Tag zum Lager, holen wir den Inhalt und schicken ihn
genau an dieses Handy. Ein Tipp auf die Benachrichtigung öffnet die Lager-App an der Stelle.
"""
from __future__ import annotations

import logging
import re

from homeassistant.components import persistent_notification
from homeassistant.core import Event, HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.util import slugify

from .api import LagerError
from .const import CONF_NFC_NOTIFY, CONF_NOTIFY_SERVICE, EVENT_TAG, TAG_PREFIX

_LOGGER = logging.getLogger(__name__)
CODE = re.compile(r"^[LG]-[A-HJ-NP-Z2-9]{6}$")
MAX_LINES = 12


def code_from_tag(tag_id: str | None) -> str | None:
    if not tag_id or not tag_id.lower().startswith(TAG_PREFIX):
        return None
    code = tag_id[len(TAG_PREFIX):].strip().upper()
    return code if CODE.match(code) else None


def _qty(entry: dict) -> str:
    if entry.get("quantity") is None:
        return ""
    return f" ({entry['quantity']}{' ' + entry['unit'] if entry.get('unit') else '×'})"


def compose(info: dict) -> tuple[str, str]:
    """Titel und Text der Benachrichtigung."""
    if info["type"] == "item":
        if info.get("archived"):
            return f"🗄 {info['name']}", "Im Archiv – du hast es nicht mehr. Antippen, um es zurückzuholen."
        lines = [f"Ort: {info['path'] or 'ohne Ort'}"]
        if info.get("quantity") is not None:
            lines.append(f"Menge: {info['quantity']} {info.get('unit') or ''}".rstrip())
        if info.get("lent_to"):
            lines.append(f"Verliehen an {info['lent_to']}")
        return f"🏷 {info['name']}", "\n".join(lines)
    lines = [info["path"]] if info.get("path") else []
    if info["children"]:
        lines.append("Darin: " + ", ".join(info["children"]))
    entries = [e["name"] + _qty(e) + (f" – bei {e['lent_to']}" if e.get("lent_to") else "")
               for e in info["items"]]
    if entries:
        shown = entries[:MAX_LINES]
        lines += [f"• {e}" for e in shown]
        if len(entries) > len(shown):
            lines.append(f"… und {len(entries) - len(shown)} weitere")
    elif not info["children"]:
        lines.append("Leer.")
    if info["total_items"] > len(info["items"]):
        lines.append(f"Insgesamt {info['total_items']} Gegenstände inkl. Unterorte")
    return f"📦 {info['name']}", "\n".join(lines)


def notify_service_for_device(hass: HomeAssistant, device_id: str | None) -> str | None:
    """Benachrichtigungsdienst der Home-Assistant-App auf dem Gerät, das gescannt hat."""
    if not device_id:
        return None
    device = dr.async_get(hass).async_get(device_id)
    if device is None:
        return None
    names = []
    for entry_id in device.config_entries:
        entry = hass.config_entries.async_get_entry(entry_id)
        if entry and entry.domain == "mobile_app" and entry.data.get("device_name"):
            names.append(entry.data["device_name"])
    names += [n for n in (device.name, device.name_by_user) if n]
    for name in names:
        service = f"mobile_app_{slugify(name)}"
        if hass.services.has_service("notify", service):
            return service
    return None


async def async_handle_tag(hass: HomeAssistant, coordinator, event: Event) -> None:
    code = code_from_tag(event.data.get("tag_id"))
    if code is None:
        return
    device_id = event.data.get("device_id")
    try:
        info = await coordinator.api.tag(code)
    except LagerError as exc:
        _LOGGER.info("NFC-Tag %s: %s", code, exc)
        info = None
    hass.bus.async_fire(EVENT_TAG, {
        "code": code, "device_id": device_id,
        "type": info["type"] if info else None, "name": info["name"] if info else None,
    })
    if not coordinator.option(CONF_NFC_NOTIFY, True):
        return
    if info:
        title, message = compose(info)
        data = {"url": info["url_path"], "clickAction": info["url_path"],
                "tag": "lager-nfc", "group": "lager"}
    else:
        title, message, data = "Lager", f"Der NFC-Tag {code} gehört zu keinem Ort oder Gegenstand (mehr).", {}

    service = notify_service_for_device(hass, device_id)
    if service is None and (fallback := coordinator.option(CONF_NOTIFY_SERVICE)):
        service = fallback.removeprefix("notify.")
    if service:
        try:
            await hass.services.async_call(
                "notify", service, {"title": title, "message": message, "data": data}, blocking=True)
            return
        except HomeAssistantError as exc:
            _LOGGER.warning("NFC-Benachrichtigung an %s fehlgeschlagen: %s", service, exc)
    persistent_notification.async_create(hass, message, title=title, notification_id="lager_nfc")
