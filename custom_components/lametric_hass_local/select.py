"""Select platform for LaMetric device configuration options."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

try:
    import probatio as vol
except ImportError:  # Home Assistant before 2026.11
    import voluptuous as vol
from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import (
    AddConfigEntryEntitiesCallback,
    async_get_current_platform,
)
from lametric import (
    BrightnessMode,
    DeviceModels,
    DeviceModes,
    DeviceState,
    LaMetricApiError,
    LaMetricDevice,
    ScreensaverConfig,
    ScreensaverConfigParams,
    ScreensaverModes,
)

from .const import (
    CONF_SCREENSAVER_ENABLED,
    CONF_SCREENSAVER_MODE,
    CONF_SCREENSAVER_MODE_PARAMS,
    SERVICE_SET_SCREENSAVER,
)
from .coordinator import LaMetricConfigEntry, LaMetricCoordinator
from .device_settings import device_setting_entities
from .effect_entities import (
    build_effect_entities,
    effect_devices,
    effect_settings_enabled,
)
from .entity import LaMetricEntity
from .helpers import lametric_api_exception_handler


@dataclass(frozen=True, kw_only=True)
class LaMetricSelectEntityDescription(SelectEntityDescription):
    """Description for a LaMetric select, including get/set accessors."""

    available: Callable[[DeviceState], bool]
    get_current: Callable[[DeviceState], str]
    set_current: Callable[[LaMetricDevice, str], Awaitable[Any]]


SELECTS = [
    LaMetricSelectEntityDescription(
        icon="mdi:brightness-auto",
        key="brightness_mode",
        translation_key="brightness_mode",
        entity_category=EntityCategory.CONFIG,
        options=[mode.value for mode in BrightnessMode],
        available=lambda state: state.model != DeviceModels.SKY,
        get_current=lambda state: state.display.brightness_mode.value,
        set_current=lambda device, option: device.set_display(
            brightness_mode=BrightnessMode(option)
        ),
    ),
    LaMetricSelectEntityDescription(
        icon="mdi:play-box-multiple",
        key="mode",
        translation_key="mode",
        name="Device Mode",
        options=[mode.value for mode in DeviceModes],
        available=lambda state: state.mode is not None,
        get_current=lambda state: state.mode.value,
        # PUT /api/v2/device {"mode": ...}; lametric-py has no public setter yet
        set_current=lambda device, option: device._handle_api_request(
            "/api/v2/device", "PUT", {"mode": option}
        ),
    ),
]


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: LaMetricConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up LaMetric select entities for a config entry."""
    coordinator = config_entry.runtime_data

    async_add_entities(
        LaMetricSelectEntity(
            coordinator=coordinator,
            description=description,
        )
        for description in SELECTS
        if description.available(coordinator.data)
    )

    platform = async_get_current_platform()

    platform.async_register_entity_service(
        SERVICE_SET_SCREENSAVER,
        {
            vol.Required(CONF_SCREENSAVER_ENABLED): bool,
            vol.Optional(
                CONF_SCREENSAVER_MODE, default=ScreensaverModes.WHEN_DARK
            ): vol.Coerce(ScreensaverModes),
            vol.Optional(CONF_SCREENSAVER_MODE_PARAMS): dict,
        },
        "_async_set_screensaver",
    )

    if not effect_settings_enabled(config_entry):
        return

    if coordinator.app_settings is not None:  # SKY: its settings page
        async_add_entities(
            device_setting_entities(coordinator, coordinator.app_settings, "select")
        )

    async_add_entities(build_effect_entities(hass, config_entry, "select"))
    mode = next(d for d in SELECTS if d.key == "mode")
    async_add_entities(
        EffectModeSelect(coordinator, mode, ref, info)
        for ref, info in effect_devices(hass, config_entry)
    )

    platform.async_register_entity_service(
        "set_clock_face_icon",
        {
            vol.Optional("file"): str,
            vol.Optional("url"): str,
            vol.Optional("name"): str,
            vol.Optional("icon_id"): vol.All(vol.Coerce(int), vol.Range(min=1)),
        },
        "async_set_clock_face_icon",
    )


class LaMetricSelectEntity(LaMetricEntity, SelectEntity):
    """Select entity for choosing a configuration option on the LaMetric device."""

    entity_description: LaMetricSelectEntityDescription

    def __init__(
        self,
        coordinator: LaMetricCoordinator,
        description: LaMetricSelectEntityDescription,
    ) -> None:
        """Initialize the select entity."""
        super().__init__(coordinator)

        self.entity_description = description
        self._attr_unique_id = f"{coordinator.data.serial_number}-{description.key}"

    @property
    def available(self) -> bool:
        """Return True when the coordinator is available and feature is supported."""
        return super().available and self.entity_description.available(
            self.coordinator.data
        )

    @property
    def current_option(self) -> str | None:
        """Return the currently active option."""
        return self.entity_description.get_current(self.coordinator.data)

    @lametric_api_exception_handler
    async def async_select_option(self, option: str) -> None:
        """Apply the selected option on the device."""
        await self.entity_description.set_current(self.coordinator.device, option)

        await self.coordinator.async_request_refresh()

    async def _async_set_screensaver(
        self,
        enabled: bool,
        mode: ScreensaverModes = ScreensaverModes.WHEN_DARK,
        mode_params: dict[str, Any] | None = None,
    ) -> None:
        """Configure the screensaver on the device."""
        params = (
            ScreensaverConfigParams.from_dict(mode_params)
            if isinstance(mode_params, dict)
            else ScreensaverConfigParams(enabled=False)
        )

        config = ScreensaverConfig(
            enabled=enabled,
            mode=mode,
            mode_params=params,
        )

        try:
            await self.coordinator.device.set_display(screensaver_config=config)
        except LaMetricApiError as error:
            raise HomeAssistantError(
                f"Failed to configure screensaver on LaMetric device at "
                f"{self.coordinator.device.host}."
            ) from error

        await self.coordinator.async_request_refresh()


class EffectModeSelect(LaMetricSelectEntity):
    """The SKY's mode, repeated on every effect device (Controls)."""

    def __init__(
        self,
        coordinator: LaMetricCoordinator,
        description: LaMetricSelectEntityDescription,
        ref: str,
        device_info: DeviceInfo,
    ) -> None:
        """Attach a copy of the mode select to an effect device."""
        super().__init__(coordinator, description)
        self._attr_unique_id = f"{coordinator.data.serial_number}-{ref}-mode"
        self._attr_device_info = device_info
