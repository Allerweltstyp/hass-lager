"""Sensoren: Anzahl Gegenstände/Orte, verliehen, nachkaufen, Garantie läuft ab."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import SensorEntity, SensorEntityDescription, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import LagerCoordinator

MAX_LIST = 50


@dataclass(frozen=True, kw_only=True)
class LagerSensorDescription(SensorEntityDescription):
    value: Callable[[dict], int]
    items: Callable[[dict], list[dict]] | None = None


def _lent(i):
    return {"name": i["name"], "an": i["lent_to"], "ort": i["location"]}


def _low(i):
    return {"name": i["name"], "menge": i["quantity"], "mindestens": i["min_quantity"], "ort": i["location"]}


def _warranty(i):
    return {"name": i["name"], "garantie_bis": i["warranty_until"], "ort": i["location"]}


SENSORS = [
    LagerSensorDescription(key="items", translation_key="items", value=lambda d: d["items"],
                           state_class=SensorStateClass.MEASUREMENT),
    LagerSensorDescription(key="locations", translation_key="locations", value=lambda d: d["locations"],
                           state_class=SensorStateClass.MEASUREMENT),
    LagerSensorDescription(key="lent", translation_key="lent", value=lambda d: len(d["lent"]),
                           items=lambda d: [_lent(i) for i in d["lent"]]),
    LagerSensorDescription(key="low_stock", translation_key="low_stock", value=lambda d: len(d["low_stock"]),
                           items=lambda d: [_low(i) for i in d["low_stock"]]),
    LagerSensorDescription(key="warranty", translation_key="warranty", value=lambda d: len(d["warranty"]),
                           items=lambda d: [_warranty(i) for i in d["warranty"]]),
    LagerSensorDescription(key="reminders", translation_key="reminders",
                           value=lambda d: len(d.get("reminders", [])),
                           items=lambda d: [{"name": r["name"], "erinnerung": r["text"], "faellig": r["due"],
                                             "ort": r["location"]} for r in d.get("reminders", [])]),
]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback) -> None:
    coordinator: LagerCoordinator = entry.runtime_data
    add(LagerSensor(coordinator, d) for d in SENSORS)


class LagerSensor(CoordinatorEntity[LagerCoordinator], SensorEntity):
    _attr_has_entity_name = True
    _unrecorded_attributes = frozenset({"gegenstaende"})
    entity_description: LagerSensorDescription

    def __init__(self, coordinator: LagerCoordinator, description: LagerSensorDescription) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)}, name="Lager", manufacturer="Lager-App",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def native_value(self) -> int:
        return self.entity_description.value(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict | None:
        if self.entity_description.items is None:
            return None
        return {"gegenstaende": self.entity_description.items(self.coordinator.data)[:MAX_LIST]}
