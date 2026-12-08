"""Entity base classes for the LaMetric integration."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import (
    CONNECTION_BLUETOOTH,
    CONNECTION_NETWORK_MAC,
    DeviceInfo,
    format_mac,
)
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, LOGGER
from .coordinator import LaMetricCoordinator


class DeviceOnlineMixin(Entity):
    """Unavailable whenever the device itself is unreachable.

    For entities fed by the settings page (private API): that can still
    answer, or keep old data, while the device state cannot be read.
    """

    _parent: LaMetricCoordinator
    _was_online: bool | None = None

    @property
    def _device_online(self) -> bool:
        return bool(self._parent.last_update_success)

    async def async_added_to_hass(self) -> None:
        """Also follow the device's reachability."""
        await super().async_added_to_hass()
        self._was_online = self._device_online
        self.async_on_remove(self._parent.async_add_listener(self._online_changed))

    @callback
    def _online_changed(self) -> None:
        # Only on a change: thousands of entities share the device's polls
        online = self._device_online
        if online != self._was_online:
            self._was_online = online
            self.async_write_ha_state()


@callback
def async_cleanup_stale_entities(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    platform_domain: str,
    known_unique_ids: set[str],
    managed_unique_ids: set[str] | None = None,
) -> None:
    """Remove registry entries no longer provided by a platform's setup.

    Entity descriptions are sometimes renamed, removed, or gated behind a
    predicate (e.g. device model, or Private API support) that can change
    between integration versions. Without this, such entities would linger in
    the registry forever, permanently unavailable. Call this once per
    platform, after building the list of entities it is about to add, with
    the unique IDs of that list.

    ``managed_unique_ids`` limits the cleanup to those entities (the
    platform's own descriptions): the SKY's app / effect and settings
    entities on the same platform are managed elsewhere and stay.
    """

    entity_registry = er.async_get(hass)

    for entry in er.async_entries_for_config_entry(
        entity_registry, config_entry.entry_id
    ):
        if (
            entry.domain == platform_domain
            and entry.unique_id not in known_unique_ids
            and (managed_unique_ids is None or entry.unique_id in managed_unique_ids)
        ):
            entity_registry.async_remove(entry.entity_id)


class LaMetricEntity(CoordinatorEntity[LaMetricCoordinator]):
    """Base entity backed by the LaMetric coordinator."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: LaMetricCoordinator) -> None:
        """Build shared device metadata for all LaMetric entities."""

        super().__init__(coordinator)

        LOGGER.debug(
            "Building device info for %s (model=%s, os_version=%s, type=%s)",
            coordinator.data.serial_number,
            coordinator.data.model,
            coordinator.data.os_version,
            type(coordinator.data.os_version).__name__,
        )

        connections: set[tuple[str, str]] = set()
        if coordinator.data.wifi.mac:  # empty while the SKY reports no Wi-Fi
            connections.add(
                (CONNECTION_NETWORK_MAC, format_mac(coordinator.data.wifi.mac))
            )

        if coordinator.data.bluetooth.mac is not None:
            # Add Bluetooth connection when the device reports a Bluetooth MAC
            connections.add(
                (CONNECTION_BLUETOOTH, format_mac(coordinator.data.bluetooth.mac))
            )

        self._attr_device_info = DeviceInfo(
            connections=connections,
            identifiers={(DOMAIN, coordinator.data.serial_number)},
            manufacturer="LaMetric Inc.",
            model_id=coordinator.data.model,
            name=coordinator.data.name,
            sw_version=str(coordinator.data.os_version),
            serial_number=coordinator.data.serial_number,
            configuration_url=f"https://{coordinator.device.host}",
        )
