"""Time entities: start and end of the SKY's time-based sleep mode."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import LaMetricConfigEntry
from .device_settings import device_setting_entities


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: LaMetricConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Sleep start and end on the SKY device."""
    coordinator = config_entry.runtime_data
    app_settings = coordinator.app_settings
    if app_settings is None:
        return
    async_add_entities(device_setting_entities(coordinator, app_settings, "time"))
