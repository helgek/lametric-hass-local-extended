"""Sensor platform for LaMetric device diagnostics."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import probatio as vol
from homeassistant.components.sensor import (
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.entity_platform import (
    AddConfigEntryEntitiesCallback,
    async_get_current_platform,
)
from lametric import DeviceModels, DeviceState

from .const import CONF_EFFECT_WIDGETS
from .coordinator import LaMetricConfigEntry, LaMetricCoordinator
from .device_settings import device_setting_entities
from .effect_entities import (
    SkyDisplayedImages,
    build_effect_entities,
    effect_settings_enabled,
    sky_effect_names,
)
from .entity import LaMetricEntity, async_cleanup_stale_entities
from .options_flow import effect_choices
from .picture_library import picture_library_entities
from .stream_device import StreamActiveOutputSensor, StreamSourceSensor

DMX_STATE = "DMX input"
SERVICE_ADD_GIF = "add_gif"
SERVICE_REMOVE_GIF = "remove_gif"


@dataclass(frozen=True, kw_only=True)
class LaMetricSensorEntityDescription(SensorEntityDescription):
    """Description for a LaMetric sensor, including its value accessor."""

    get_value: Callable[[DeviceState], int | None]


SENSORS = [
    LaMetricSensorEntityDescription(
        icon="mdi:wifi",
        key="rssi",
        translation_key="rssi",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=False,
        entity_category=EntityCategory.DIAGNOSTIC,
        get_value=lambda state: state.wifi.signal_strength,
    ),
]


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: LaMetricConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up LaMetric sensor entities for a config entry."""
    coordinator = config_entry.runtime_data
    serial_number = coordinator.data.serial_number
    known = {f"{serial_number}-{description.key}" for description in SENSORS}
    async_cleanup_stale_entities(
        hass,
        config_entry,
        Platform.SENSOR,
        known,
        {f"{serial_number}-{description.key}" for description in SENSORS},
    )

    async_add_entities(
        LaMetricSensorEntity(
            coordinator=coordinator,
            description=description,
        )
        for description in SENSORS
    )

    if coordinator.data.model == DeviceModels.SKY:
        async_add_entities(
            [
                LaMetricActiveEffectSensor(coordinator),
                LaMetricEffectOrderSensor(coordinator),
                LaMetricChosenEffectsSensor(coordinator, config_entry),
                StreamSourceSensor(hass, coordinator),
                StreamActiveOutputSensor(hass, coordinator),
                *picture_library_entities(hass, coordinator, "sensor"),
            ]
        )

    if not effect_settings_enabled(config_entry):
        return

    if coordinator.app_settings is not None:  # SKY: its settings page
        async_add_entities(
            device_setting_entities(coordinator, coordinator.app_settings, "sensor")
        )
        async_add_entities([SkyDisplayedImages(coordinator)])

    async_add_entities(build_effect_entities(hass, config_entry, "sensor"))

    platform = async_get_current_platform()
    platform.async_register_entity_service(
        SERVICE_ADD_GIF,
        {
            vol.Optional("file"): cv.string,
            vol.Optional("url"): cv.url,
            vol.Optional("name"): cv.string,
            vol.Optional("icon_id"): vol.All(vol.Coerce(int), vol.Range(min=1)),
        },
        "async_add_gif",
    )
    platform.async_register_entity_service(
        SERVICE_REMOVE_GIF,
        {
            vol.Optional("name"): cv.string,
            vol.Optional("position"): vol.All(vol.Coerce(int), vol.Range(min=1)),
        },
        "async_remove_gif",
    )


CHOOSE_EFFECTS_PATH = (
    "Settings > Devices & services > LaMetric Local Extended > Configure"
)


class LaMetricChosenEffectsSensor(LaMetricEntity, SensorEntity):
    """How many of the SKY's effects have a device in Home Assistant.

    Says where to choose them while none are chosen.
    """

    _attr_icon = "mdi:playlist-check"

    def __init__(
        self, coordinator: LaMetricCoordinator, config_entry: LaMetricConfigEntry
    ) -> None:
        """Initialise the sensor."""
        super().__init__(coordinator)
        self._entry = config_entry
        self.entity_description = SensorEntityDescription(
            key="chosen_effects",
            translation_key="chosen_effects",
            name="Apps / effects in Home Assistant",
        )
        self._attr_unique_id = f"{coordinator.data.serial_number}-chosen_effects"

    def _available(self) -> dict[str, str]:
        return effect_choices(self.coordinator.apps)

    @property
    def native_value(self) -> str:
        """ "3 of 37 · choose in ...", always saying where they are chosen."""
        chosen = [
            ref
            for ref in self._entry.options.get(CONF_EFFECT_WIDGETS) or []
            if ref in self._available()
        ]
        count = (
            f"{len(chosen)} of {len(self._available())}" if chosen else "None chosen"
        )
        return f"{count} · choose in {CHOOSE_EFFECTS_PATH}"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Where effects are chosen."""
        return {
            "how_to_choose": (
                f"{CHOOSE_EFFECTS_PATH} (or the repair under Settings > Repairs)"
            )
        }


class LaMetricEffectOrderSensor(LaMetricEntity, SensorEntity):
    """Order in which the SKY shows its effects (Auto mode cycles in it)."""

    _attr_icon = "mdi:format-list-numbered"

    def __init__(self, coordinator: LaMetricCoordinator) -> None:
        """Initialise the sensor."""
        super().__init__(coordinator)
        self.entity_description = SensorEntityDescription(
            key="effect_order",
            translation_key="effect_order",
            name="App / effect order",
        )
        self._attr_unique_id = f"{coordinator.data.serial_number}-effect_order"

    def _ordered(self) -> list[tuple[int, str]]:
        names = sky_effect_names(self.coordinator)
        return sorted(
            (widget.index, names.get(f"{app.id}|{widget_id}", app.title or app.id))
            for app in self.coordinator.apps.values()
            for widget_id, widget in app.widgets.items()
            if widget.index is not None and widget.index >= 0
        )

    @property
    def native_value(self) -> str:
        """Number of effects; the order itself is in the attributes."""
        return f"{len(self._ordered())} · more info → Details"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Effects in display order ("1. Spring", ...)."""
        return {
            "order": [
                f"{position}. {name}"
                for position, (_, name) in enumerate(self._ordered(), start=1)
            ]
        }


class LaMetricActiveEffectSensor(LaMetricEntity, SensorEntity):
    """The effect (app widget) currently shown on the SKY."""

    _attr_icon = "mdi:auto-fix"

    def __init__(self, coordinator: LaMetricCoordinator) -> None:
        """Initialise the sensor."""
        super().__init__(coordinator)
        # Translated name with an English fallback
        self.entity_description = SensorEntityDescription(
            key="active_effect",
            translation_key="active_effect",
            name="Active app / effect (more info → Details)",
        )
        self._attr_unique_id = f"{coordinator.data.serial_number}-active_effect"

    def _visible(self) -> tuple[str, str] | None:
        for app in self.coordinator.apps.values():
            for widget_id, widget in app.widgets.items():
                if widget.visible:
                    return app.id, widget_id
        return None

    @property
    def native_value(self) -> str | None:
        """Name of the visible effect (clones numbered like the effect devices)."""
        if self.coordinator.dmx_active:
            return DMX_STATE
        if self.coordinator.streaming:
            template = self.coordinator.stream_template
            return f"Stream: {template}" if template else "Stream"
        visible = self._visible()
        if visible is None:
            return None
        names = sky_effect_names(self.coordinator)
        return names.get(f"{visible[0]}|{visible[1]}", visible[0])

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Package and widget of the visible effect."""
        if self.coordinator.dmx_active:
            return {}
        if self.coordinator.streaming:
            return {
                "stream_source": self.coordinator.stream_source,
                "stream_template": self.coordinator.stream_template,
            }
        visible = self._visible()
        return {"package": visible[0], "widget": visible[1]} if visible else {}


class LaMetricSensorEntity(LaMetricEntity, SensorEntity):
    """Sensor entity that exposes a single value from the LaMetric device state."""

    entity_description: LaMetricSensorEntityDescription

    def __init__(
        self,
        coordinator: LaMetricCoordinator,
        description: LaMetricSensorEntityDescription,
    ) -> None:
        """Initialize the sensor entity."""

        super().__init__(coordinator)

        self.entity_description = description
        self._attr_unique_id = f"{coordinator.data.serial_number}-{description.key}"

    @property
    def native_value(self) -> int | None:
        """Return the current sensor value from the coordinator data."""
        return self.entity_description.get_value(self.coordinator.data)
