"""Binary sensor platform: whether a selected SKY effect is on the display."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import LaMetricConfigEntry
from .device_settings import device_setting_entities
from .effect_entities import build_effect_entities, effect_settings_enabled


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: LaMetricConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the "Active" sensor of each selected effect."""
    if not effect_settings_enabled(config_entry):
        return

    coordinator = config_entry.runtime_data
    if coordinator.app_settings is not None:  # SKY: its settings page
        async_add_entities(
            device_setting_entities(
                coordinator, coordinator.app_settings, "binary_sensor"
            )
        )
    async_add_entities(build_effect_entities(hass, config_entry, "binary_sensor"))
