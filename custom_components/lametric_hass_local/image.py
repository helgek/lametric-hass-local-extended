"""Image entities: the SKY's panel layout and the effects' style previews."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import LaMetricConfigEntry
from .device_settings import device_setting_entities
from .effect_entities import (
    SkyDisplayedImagesPreview,
    build_effect_entities,
    effect_settings_enabled,
)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: LaMetricConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """A picture of the SKY's shape on the SKY device."""
    coordinator = config_entry.runtime_data
    app_settings = coordinator.app_settings
    if app_settings is None or not effect_settings_enabled(config_entry):
        return
    async_add_entities(device_setting_entities(coordinator, app_settings, "image"))
    # preview pictures of the effects' chosen styles
    async_add_entities(build_effect_entities(hass, config_entry, "image"))
    # the GIF(s) of the effect on screen
    async_add_entities([SkyDisplayedImagesPreview(hass, coordinator)])
