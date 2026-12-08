"""Coordinator logic for LaMetric device state updates."""

import asyncio
from datetime import timedelta
from time import monotonic
from typing import TYPE_CHECKING, Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_API_KEY, CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from lametric import (
    App,
    DeviceModels,
    DeviceState,
    LaMetricApiError,
    LaMetricAuthenticationError,
    LaMetricDevice,
    StreamState,
)
from mashumaro.exceptions import InvalidFieldValue, MissingField

from .const import APPS_REFRESH_INTERVAL, DOMAIN, LOGGER, UPDATE_INTERVAL
from .polling import Polling

if TYPE_CHECKING:
    from .app_settings import SkyAppSettingsCoordinator


def failure_reason(error: BaseException) -> str:
    """Why a request failed, also when the error carries no text.

    Timeouts and refused connections often arrive with an empty message;
    the underlying cause then says what happened.
    """
    for err in (error, error.__cause__, error.__context__):
        if err is not None and str(err).strip():
            return str(err)
    cause = error.__cause__ or error.__context__ or error
    return type(cause).__name__


type LaMetricConfigEntry = ConfigEntry[LaMetricCoordinator]


class LaMetricCoordinator(DataUpdateCoordinator[DeviceState]):
    """Coordinator for polling a LaMetric device."""

    config_entry: LaMetricConfigEntry
    stream_state: StreamState | None
    apps: dict[str, App]
    _last_apps_refresh: float | None
    # Settings of selected SKY effects (private API); None when not configured.
    app_settings: SkyAppSettingsCoordinator | None = None

    def __init__(self, hass: HomeAssistant, config_entry: LaMetricConfigEntry) -> None:
        """Set up the LaMetric device client and coordinator."""
        self.device = LaMetricDevice(
            host=config_entry.data[CONF_HOST],
            api_key=config_entry.data[CONF_API_KEY],
            session=async_get_clientsession(hass),
        )
        self.stream_state = None
        self.apps = {}
        self._last_apps_refresh = None
        # Display on/off as last seen, kept across restarts: after the SKY was
        # unreachable (it restarts itself then) or after a Home Assistant
        # restart it may come back switched on by itself; it is switched off
        # again when it was off before.
        self._display_store: Store[dict[str, Any]] = Store(
            hass, 1, f"{DOMAIN}.{config_entry.entry_id}.display"
        )
        self._display_store_loaded = False
        self._last_display_on: bool | None = None
        self._maybe_rebooted = True  # first poll: the SKY may have restarted
        self.lab = Polling()
        self._prev_on: bool | None = None
        self._failed_polls = 0
        self._apps_read = False
        self._apps_error: str | None = None
        self._stream_error: str | None = None

        super().__init__(
            hass,
            LOGGER,
            name=DOMAIN,
            config_entry=config_entry,
            update_interval=UPDATE_INTERVAL,
        )

    async def _async_update_data(self) -> DeviceState:
        """Fetch the latest device state from the local API.

        Raises ConfigEntryAuthFailed on authentication errors so Home Assistant
        can prompt the user to re-enter credentials. Maps other API errors to
        UpdateFailed so the coordinator can retry on the next poll interval.
        """
        if not self._display_store_loaded:
            self._display_store_loaded = True
            stored = await self._display_store.async_load()
            if isinstance(stored, dict) and isinstance(stored.get("on"), bool):
                self._last_display_on = stored["on"]
        lab = self.lab
        await lab.async_refresh()
        self.update_interval = timedelta(seconds=max(2, int(lab.get("main_interval"))))
        started = monotonic()
        device_state: DeviceState | None = None
        last_error: UpdateFailed | None = None
        attempts = 1 + max(0, int(lab.get("retries")))
        for attempt in range(attempts):
            begin = monotonic()
            try:
                device_state = await self._async_fetch_device_state()
            except UpdateFailed as error:
                lab.record("v2 device", monotonic() - begin, str(error))
                last_error = error
                if attempt + 1 < attempts:
                    await asyncio.sleep(max(0.0, float(lab.get("retry_delay"))))
                continue
            lab.record("v2 device", monotonic() - begin, None)
            break
        if device_state is None:
            assert last_error is not None
            lab.poll_failed(str(last_error))
            self._maybe_rebooted = True
            self._failed_polls += 1
            await lab.async_tick(monotonic() - started)
            if self.data is not None and self._failed_polls <= int(
                lab.get("tolerate_failures")
            ):
                # short stalls of the SKY: keep the last state instead of
                # showing everything unavailable for one missed answer
                LOGGER.debug(
                    "%s did not answer (%s/%s tolerated): %s",
                    self.device.host,
                    self._failed_polls,
                    lab.get("tolerate_failures"),
                    last_error,
                )
                return self.data
            lab.mark_shown()
            raise last_error
        self._failed_polls = 0
        came_back_on = await self._async_keep_display_off(device_state)
        lab.poll_ok(came_back_on)
        is_on = device_state.display.on
        skip = (
            bool(lab.get("skip_when_off"))
            and is_on is False
            and self._last_apps_refresh is not None  # apps known at least once
        )
        if not skip:
            begin = monotonic()
            await self._async_refresh_apps_if_needed(device_state)
            if self._apps_read:
                lab.record("v2 apps", monotonic() - begin, self._apps_error)
            self._apply_changes_on_show()
            if lab.get("stream_state"):
                begin = monotonic()
                await self._async_refresh_stream_state(device_state)
                lab.record("v2 stream", monotonic() - begin, self._stream_error)
        if (
            lab.get("skip_when_off")
            and is_on is True
            and self._prev_on is False
            and self.app_settings is not None
        ):
            # shown again: read every effect now (skipped while it was off)
            self.app_settings.async_request_full()
        self._prev_on = is_on if isinstance(is_on, bool) else self._prev_on
        await lab.async_tick(monotonic() - started)

        return device_state

    async def _async_keep_display_off(self, device_state: DeviceState) -> bool | None:
        """Switch the SKY off again when it came back on by itself.

        The SKY starts with the display on and its first app after it restarted
        (e.g. after its API stopped answering). Nothing in Home Assistant asked
        for that, so the display state from before is restored.
        """
        rebooted = self._maybe_rebooted
        self._maybe_rebooted = False
        is_on = device_state.display.on
        came_back_on: bool | None = (
            bool(is_on and self._last_display_on is False) if rebooted else None
        )
        if (
            rebooted
            and device_state.model == DeviceModels.SKY
            and self._last_display_on is False
            and is_on is True
        ):
            LOGGER.warning(
                "%s came back switched on by itself after it was unreachable or "
                "Home Assistant restarted; switching it off again as it was before",
                self.device.host,
            )
            try:
                await self.device.set_display(on=False)
            except LaMetricApiError as error:
                LOGGER.warning(
                    "Could not switch %s off again: %s",
                    self.device.host,
                    failure_reason(error),
                )
                self._maybe_rebooted = True  # try again on the next poll
                return came_back_on
            device_state.display.on = False
            is_on = False
        if isinstance(is_on, bool) and is_on != self._last_display_on:
            self._last_display_on = is_on
            self._display_store.async_delay_save(lambda: {"on": is_on}, 2)
        return came_back_on

    async def _async_fetch_device_state(self) -> DeviceState:
        """Fetch the current device state required by all coordinator consumers."""
        try:
            try:
                return await self.device.state
            except InvalidFieldValue, MissingField:
                # Retry with the raw JSON and complete what is missing
                response = await self.device._handle_api_request(  # noqa: SLF001
                    uri="/api/v2/device"
                )
                return self._parse_device_state(response)
        except LaMetricAuthenticationError as error:
            # Invalid or revoked API key - trigger a re-auth flow
            raise ConfigEntryAuthFailed from error

        except LaMetricApiError as error:
            # Network or device error
            raise UpdateFailed(
                f"Failed to fetch data from LaMetric device at {self.device.host}: "
                f"{failure_reason(error)}"
            ) from error

    def _parse_device_state(self, response: Any) -> DeviceState:
        """Parse /api/v2/device, tolerating an incomplete Wi-Fi block.

        Right after a reboot (or without Wi-Fi) the SKY reports only
        {"available": ..., "mode": ...}; lametric-py then rejects the whole
        state. The missing fields are taken from the last good state.
        """
        try:
            return DeviceState.from_dict(response)
        except (InvalidFieldValue, MissingField) as error:
            if not isinstance(response, dict) or "wifi" not in str(error):
                raise UpdateFailed(f"Unexpected device state: {error}") from error
        wifi = dict(response.get("wifi") or {})
        last = self.data.wifi if self.data is not None else None
        wifi.setdefault("available", False)
        wifi.setdefault("active", bool(wifi.get("available")) and last is not None)
        wifi.setdefault("mode", last.ip_address_mode if last else "dhcp")
        wifi.setdefault("ip", str(last.ipv4) if last else self.device.host)
        wifi.setdefault("netmask", str(last.netmask) if last else "0.0.0.0")
        wifi.setdefault("address", last.mac if last else "")
        wifi.setdefault("essid", last.ssid if last else "")
        LOGGER.debug("Incomplete Wi-Fi state from %s completed", self.device.host)
        try:
            return DeviceState.from_dict({**response, "wifi": wifi})
        except (InvalidFieldValue, MissingField) as error:
            raise UpdateFailed(f"Unexpected device state: {error}") from error

    def invalidate_apps(self) -> None:
        """Force the installed apps (and widget visibility) to reload on next poll.

        Call after any action that changes which widget is shown.
        """
        self._last_apps_refresh = None

    @property
    def dmx_active(self) -> bool:
        """Whether the SKY currently shows sACN/DMX input instead of apps."""
        app_settings = self.app_settings
        return bool(
            app_settings is not None
            and app_settings.dmx
            and app_settings.dmx.get("enabled")
        )

    async def async_ensure_on(self) -> None:
        """Turn the SKY on if it is off, before any action that should show.

        Only for the SKY; other models are left as they are.
        """
        state = self.data
        if state is None or state.model != DeviceModels.SKY:
            return
        if state.display.on is True:
            return
        try:
            await self.device.set_display(on=True)
        except LaMetricApiError as error:
            raise HomeAssistantError(f"Could not turn the SKY on: {error}") from error
        state.display.on = True
        self.async_update_listeners()

    async def async_prepare_show(self) -> None:
        """Make an app activation visible: SKY on and DMX input off."""
        await self.async_ensure_on()
        await self.async_leave_dmx()

    async def async_leave_dmx(self) -> None:
        """Switch sACN/DMX input off so an activated app becomes visible.

        While DMX input is on, the SKY only shows the DMX data and ignores
        app changes; activating an app from Home Assistant leaves DMX first.
        """
        if self.app_settings is not None:
            await self.app_settings.async_leave_dmx()

    def _apply_changes_on_show(self) -> None:
        """Settings changed while hidden: write them again once shown."""
        app_settings = self.app_settings
        ref = self.visible_ref()
        if (
            app_settings is None
            or ref is None
            or ref not in app_settings.changed_hidden
        ):
            return
        self.config_entry.async_create_background_task(
            self.hass,
            app_settings.async_apply_on_show(ref),
            f"{DOMAIN} apply settings of {ref}",
        )

    def visible_ref(self) -> str | None:
        """'package|widget' of the effect on screen, if known."""
        for app in self.apps.values():
            for widget_id, widget in app.widgets.items():
                if widget.visible:
                    return f"{app.id}|{widget_id}"
        return None

    def is_widget_visible(self, app_id: str, widget_id: str) -> bool | None:
        """Return whether a widget is on the display; None if it is unknown."""
        app = self.apps.get(app_id)
        if app is None or widget_id not in app.widgets:
            return None
        return bool(app.widgets[widget_id].visible)

    async def _async_refresh_apps_if_needed(self, device_state: DeviceState) -> None:
        """Refresh installed apps on first load and then on a slower cadence.

        On SKY devices the visible widget is the active effect, which entities
        report as state, so apps are refreshed on every poll there.
        """
        self._apps_read = False
        self._apps_error = None
        every_poll = device_state.model == DeviceModels.SKY and self.lab.get(
            "apps_every_poll"
        )
        if (
            not every_poll
            and self._last_apps_refresh is not None
            and monotonic() - self._last_apps_refresh
            < APPS_REFRESH_INTERVAL.total_seconds()
        ):
            return

        self._apps_read = True
        try:
            self.apps = await self.device.installed_apps
            self._last_apps_refresh = monotonic()
        except LaMetricAuthenticationError:
            LOGGER.debug(
                "Skipping installed apps refresh for %s because authentication "
                "failed outside the primary state poll",
                self.device.host,
            )
        except LaMetricApiError as error:
            self._apps_error = failure_reason(error)
            LOGGER.debug(
                "Keeping cached installed apps for %s after refresh error: %s",
                self.device.host,
                error,
            )

    async def _async_refresh_stream_state(self, device_state: DeviceState) -> None:
        """Refresh SKY stream state without failing the primary coordinator poll."""
        self._stream_error = None
        if device_state.model != DeviceModels.SKY:
            self.stream_state = None
            return

        try:
            self.stream_state = await self.device.stream_state
        except LaMetricAuthenticationError:
            self.stream_state = None
            LOGGER.debug(
                "Skipping stream state refresh for %s because authentication "
                "failed outside the primary state poll",
                self.device.host,
            )
        except LaMetricApiError as error:
            self.stream_state = None
            self._stream_error = failure_reason(error)
            LOGGER.debug(
                "Failed to refresh stream state for %s: %s",
                self.device.host,
                error,
            )
