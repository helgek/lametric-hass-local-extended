"""Areas of the SKY's apps / effects.

- One area for a new device and its apps / effects, chosen at setup.
- Apps / effects follow the SKY's area: give the SKY an area (also in the
  dialog Home Assistant shows after setup) and its apps / effects without an
  area of their own get it too. Apps / effects you put elsewhere stay there.
"""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr

from .const import CONF_AREA


@callback
def async_apply_setup_area(hass: HomeAssistant, entry: ConfigEntry) -> CALLBACK_TYPE:
    """Give the entry's devices without an area the area chosen at setup.

    Applies to the devices there now and to those added while this start
    lasts (apps / effects appear one after another). The choice is used once:
    it is removed from the entry, so areas changed later are kept.
    Returns the function that stops following new devices.
    """
    area_id = entry.data.get(CONF_AREA)
    if not area_id:
        return lambda: None
    hass.config_entries.async_update_entry(
        entry, data={k: v for k, v in entry.data.items() if k != CONF_AREA}
    )
    if ar.async_get(hass).async_get_area(str(area_id)) is None:
        return lambda: None  # deleted meanwhile
    registry = dr.async_get(hass)

    @callback
    def _set(device: dr.DeviceEntry | dr.ChildDeviceEntry | None) -> None:
        if (
            device is not None
            and device.config_entry_id == entry.entry_id
            and device.area_id is None
        ):
            registry.async_update_device(device.id, area_id=str(area_id))

    for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
        _set(device)

    @callback
    def _created(event: Event[dr.EventDeviceRegistryUpdatedData]) -> None:
        if event.data["action"] == "create":
            _set(registry.async_get(event.data["device_id"]))

    return hass.bus.async_listen(dr.EVENT_DEVICE_REGISTRY_UPDATED, _created)


@callback
def async_follow_parent_area(hass: HomeAssistant, entry: ConfigEntry) -> CALLBACK_TYPE:
    """Move the entry's child devices along when their parent's area changes.

    A child follows when it has no area or had the parent's previous area.
    Returns the function that stops following.
    """
    registry = dr.async_get(hass)

    @callback
    def _updated(event: Event[dr.EventDeviceRegistryUpdatedData]) -> None:
        data = event.data
        if data["action"] != "update" or "area_id" not in data["changes"]:
            return
        parent = registry.async_get(data["device_id"])
        if parent is None or parent.config_entry_id != entry.entry_id:
            return
        before = data["changes"]["area_id"]
        for child in dr.async_entries_for_config_entry(registry, entry.entry_id):
            if (
                child.via_device_id == parent.id
                and child.area_id in (None, before)
                and child.area_id != parent.area_id
            ):
                registry.async_update_device(child.id, area_id=parent.area_id)

    return hass.bus.async_listen(dr.EVENT_DEVICE_REGISTRY_UPDATED, _updated)
