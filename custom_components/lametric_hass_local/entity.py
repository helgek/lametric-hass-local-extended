"""Entity base classes for the LaMetric integration."""

from homeassistant.core import callback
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
