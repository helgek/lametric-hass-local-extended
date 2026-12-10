"""Select platform for LaMetric device configuration options."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import probatio as vol
from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.const import EntityCategory, Platform
from homeassistant.core import HomeAssistant, callback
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
    LOGGER,
    SERVICE_SET_SCREENSAVER,
)
from .coordinator import LaMetricConfigEntry, LaMetricCoordinator
from .device_settings import device_setting_entities
from .effect_entities import (
    build_effect_entities,
    effect_devices,
    effect_settings_enabled,
)
from .entity import LaMetricEntity, async_cleanup_stale_entities
from .helpers import lametric_api_exception_handler
from .picture_library import picture_library_entities
from .stream_device import stream_device_info, stream_selects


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
    serial_number = coordinator.data.serial_number
    known = {
        f"{serial_number}-{description.key}"
        for description in SELECTS
        if description.available(coordinator.data)
    }
    sky_mask = {f"{serial_number}-stream_mask"}
    stream_ids = {
        f"{serial_number}-stream_template",
        f"{serial_number}-stream_clock_color",
    }
    if coordinator.data.model == DeviceModels.SKY:
        known |= sky_mask | stream_ids
    async_cleanup_stale_entities(
        hass,
        config_entry,
        Platform.SELECT,
        known,
        {f"{serial_number}-{description.key}" for description in SELECTS}
        | sky_mask
        | stream_ids,
    )

    async_add_entities(
        LaMetricSelectEntity(
            coordinator=coordinator,
            description=description,
        )
        for description in SELECTS
        if description.available(coordinator.data)
    )
    if coordinator.data.model == DeviceModels.SKY:  # the "SKY Effects" device
        async_add_entities(
            [
                LaMetricStreamMaskSelect(coordinator, hass),
                *stream_selects(hass, coordinator),
                *picture_library_entities(hass, coordinator, "select"),
            ]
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


class LaMetricStreamMaskSelect(LaMetricEntity, SelectEntity):
    """Choose the mask used by future streaming frames."""

    _attr_translation_key = "stream_mask"
    _attr_icon = "mdi:shape"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self, coordinator: LaMetricCoordinator, hass: HomeAssistant | None = None
    ) -> None:
        """Initialize the dynamic choices (on the "SKY Effects" device)."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.data.serial_number}-stream_mask"
        if hass is not None:
            self._attr_device_info = stream_device_info(hass, coordinator)
        self._choices: dict[str, str | None] = {"none": None}
        self._catalog_error: str | None = "loading"
        self._refresh_task: asyncio.Task[None] | None = None

    async def async_added_to_hass(self) -> None:
        """Load the catalog without blocking entity properties."""
        await super().async_added_to_hass()
        self._schedule_refresh()

    async def async_will_remove_from_hass(self) -> None:
        """Stop an outstanding catalog refresh."""
        if self._refresh_task is not None:
            self._refresh_task.cancel()
        await super().async_will_remove_from_hass()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._schedule_refresh()
        super()._handle_coordinator_update()

    @callback
    def _schedule_refresh(self) -> None:
        if self._refresh_task is None or self._refresh_task.done():
            self._refresh_task = self.hass.async_create_task(self._async_refresh())

    async def _async_refresh(self) -> None:
        try:
            masks = await self.coordinator.async_get_sky_masks()
        except (LaMetricApiError, HomeAssistantError) as error:
            LOGGER.warning("Could not load SKY mask catalog: %s", error)
            self._choices = {"none": None}
            self._catalog_error = "mask_catalog_unavailable"
        else:
            choices: dict[str, str | None] = {"none": None}
            for mask in masks:
                label = f"{mask['name']} ({mask['id']})"
                base, suffix = label, 2
                while label in choices:
                    label = f"{base} [{suffix}]"
                    suffix += 1
                choices[label] = mask["id"]
            self._choices = choices
            self._catalog_error = None
        self.async_write_ha_state()

    @property
    def options(self) -> list[str]:
        """Return choices from the most recent catalog."""
        return list(self._choices)

    @property
    def current_option(self) -> str | None:
        """Return the option corresponding to the persisted ID."""
        return next(
            (
                option
                for option, identifier in self._choices.items()
                if identifier == self.coordinator.selected_mask_id
            ),
            None,
        )

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose a missing selection or catalog error without hiding it."""
        status = self._catalog_error
        if status is None and self.current_option is None:
            status = "selected_mask_unavailable"
        return {
            "selected_mask_id": self.coordinator.selected_mask_id,
            "mask_status": status,
        }

    async def async_select_option(self, option: str) -> None:
        """Save the choice without changing the device's app settings."""
        if option not in self._choices:
            raise HomeAssistantError(f"Unknown streaming mask option: {option}")
        await self.coordinator.async_set_mask_selection(self._choices[option])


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
