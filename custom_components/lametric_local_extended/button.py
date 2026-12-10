"""Button platform for LaMetric device actions."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, cast

from homeassistant.components import persistent_notification
from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.const import EntityCategory, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from lametric import DeviceModels, LaMetricDevice

from .api_check import async_check_api
from .coordinator import (
    LaMetricConfigEntry,
    LaMetricCoordinator,
)
from .device_settings import async_add_sacn_parts
from .effect_entities import build_effect_entities, effect_settings_enabled
from .entity import LaMetricEntity, async_cleanup_stale_entities
from .helpers import lametric_api_exception_handler
from .picture_library import picture_library_entities
from .stream_device import stream_buttons
from .support_dump import async_create_dump


@dataclass(frozen=True, kw_only=True)
class LaMetricButtonEntityDescription(ButtonEntityDescription):
    """Description for a LaMetric button action."""

    action: Callable[[LaMetricDevice], Awaitable[Any]]


BUTTONS = [
    LaMetricButtonEntityDescription(
        icon="mdi:skip-next",
        key="next_app",
        translation_key="next_app",
        action=lambda device: device.activate_next_app(),
    ),
    LaMetricButtonEntityDescription(
        icon="mdi:skip-previous",
        key="previous_app",
        translation_key="previous_app",
        action=lambda device: device.activate_previous_app(),
    ),
    LaMetricButtonEntityDescription(
        icon="mdi:bell-off",
        key="dismiss_current_notification",
        translation_key="dismiss_current_notification",
        action=lambda device: device.dismiss_current_notification(),
    ),
    LaMetricButtonEntityDescription(
        icon="mdi:bell-remove",
        key="dismiss_all_notifications",
        translation_key="dismiss_all_notifications",
        action=lambda device: device.dismiss_all_notifications(),
    ),
]


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: LaMetricConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up LaMetric button entities for a config entry."""

    coordinator = config_entry.runtime_data
    serial_number = coordinator.data.serial_number
    known = {f"{serial_number}-{description.key}" for description in BUTTONS}
    async_cleanup_stale_entities(
        hass,
        config_entry,
        Platform.BUTTON,
        known,
        {f"{serial_number}-{description.key}" for description in BUTTONS},
    )

    async_add_entities(
        LaMetricButtonEntity(coordinator, description) for description in BUTTONS
    )
    if coordinator.data.model == DeviceModels.SKY:  # the "SKY Effects" device
        async_add_entities(
            [
                *stream_buttons(hass, coordinator),
                *picture_library_entities(hass, coordinator, "button"),
            ]
        )

    if not effect_settings_enabled(config_entry):
        return

    async_add_entities(build_effect_entities(hass, config_entry, "button"))
    async_add_entities(
        [
            LaMetricSupportDumpButton(config_entry.runtime_data),
            LaMetricApiCheckButton(config_entry.runtime_data),
            LaMetricAnalyseAllButton(config_entry.runtime_data),
        ]
    )
    if coordinator.app_settings is not None:  # sACN: Locate per panel
        async_add_sacn_parts(
            config_entry,
            coordinator,
            coordinator.app_settings,
            "button",
            async_add_entities,
        )


class LaMetricButtonEntity(LaMetricEntity, ButtonEntity):
    """Button entity that triggers an action on the LaMetric device."""

    def __init__(
        self,
        coordinator: LaMetricCoordinator,
        description: LaMetricButtonEntityDescription,
    ):
        """Initialize the button entity."""
        super().__init__(coordinator)

        self.entity_description = description
        self._attr_unique_id = f"{coordinator.data.serial_number}-{description.key}"

    @property  # pyright: ignore[reportIncompatibleMethodOverride]
    def available(self) -> bool:
        """Return whether the button is currently available."""
        return bool(self.coordinator.last_update_success)

    @lametric_api_exception_handler
    # pyright: ignore[reportIncompatibleMethodOverride]
    async def async_press(self) -> None:
        """Run the configured button action on the device."""
        description = cast(LaMetricButtonEntityDescription, self.entity_description)

        if description.key in ("next_app", "previous_app"):
            await self.coordinator.async_prepare_show()
        await description.action(self.coordinator.device)

        if description.key in ("next_app", "previous_app"):
            self.coordinator.invalidate_apps()

        await self.coordinator.async_request_refresh()


class LaMetricSupportDumpButton(LaMetricEntity, ButtonEntity):
    """Create a support dump of the SKY's apps (for app detection issues)."""

    _attr_name = "Create dump (for support/troubleshooting)"
    _attr_icon = "mdi:package-down"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: LaMetricCoordinator) -> None:
        """Attach to the SKY device."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.data.serial_number}-support_dump"

    async def async_press(self) -> None:
        """Collect the dump (takes a minute) and tell where it is."""
        target, size_bytes = await async_create_dump(self.hass, self.coordinator)
        size = size_bytes / 1_000_000
        persistent_notification.async_create(
            self.hass,
            (
                f"The support dump of {self.coordinator.data.name} is ready:\n\n"
                f"`{target}` ({size:.1f} MB)\n\n"
                "Download it with the File editor or Samba add-on (folder "
                f"`{target.parent.name}` in your configuration folder) and attach "
                "it to your issue. It contains your apps / effects, their settings and "
                "settings pages - no API key, Wi-Fi or network details."
            ),
            title="LaMetric SKY support dump",
            notification_id=f"lametric_support_dump_{self.coordinator.data.serial_number}",
        )


class LaMetricApiCheckButton(LaMetricEntity, ButtonEntity):
    """Check the private API endpoints lametric-py lacks, for an issue.

    Copies an app / effect and deletes the copy, writes the order back
    unchanged, asks an app for its flag list and switches the Device Mode for
    a few seconds and back; the report goes to the dumps folder.
    """

    _attr_name = "Check API (for support/troubleshooting)"
    _attr_icon = "mdi:clipboard-check-outline"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: LaMetricCoordinator) -> None:
        """Attach to the SKY device."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.data.serial_number}-api_check"

    async def async_press(self) -> None:
        """Run the checks (about 15 s) and tell where the report is."""
        target, checks = await async_check_api(self.hass, self.coordinator)
        summary = "\n".join(f"- {c.title}: **{c.verdict}**" for c in checks)
        persistent_notification.async_create(
            self.hass,
            (
                f"The API check of {self.coordinator.data.name} is done:\n\n"
                f"{summary}\n\n"
                f"Report: `{target}`\n\n"
                "Open it with the File editor or Samba add-on (folder "
                f"`{target.parent.name}` in your configuration folder) and paste "
                "it into the issue. It contains no API key, Wi-Fi or network "
                "details."
            ),
            title="LaMetric SKY API check",
            notification_id=f"lametric_api_check_{self.coordinator.data.serial_number}",
        )


class LaMetricAnalyseAllButton(LaMetricEntity, ButtonEntity):
    """Read the settings pages of all selected effects again.

    For app updates on the SKY the integration has not noticed yet (it
    checks on every start). Runs in the background with a notification; the
    effect entities are rebuilt once at the end.
    """

    _attr_name = "Analyse all apps / effects (after app update)"
    _attr_icon = "mdi:magnify-scan"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: LaMetricCoordinator) -> None:
        """Attach to the SKY device."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.data.serial_number}-analyse_all"

    async def async_press(self) -> None:
        """Start reading all pages (unless a reading is already running)."""
        from . import _async_analyse_in_background  # noqa: PLC0415 - cycle

        app_settings = self.coordinator.app_settings
        entry = self.coordinator.config_entry
        if app_settings is None or entry is None:
            raise HomeAssistantError("App / effect settings are not set up")
        if app_settings.analysing:
            raise HomeAssistantError("The settings pages are being read already")
        app_settings.analysing = True  # until the background run takes over
        entry.async_create_background_task(
            self.hass,
            _async_analyse_in_background(self.hass, entry, app_settings, force=True),
            "lametric_local_extended analyse all apps / effects",
        )
