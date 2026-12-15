"""Coordinator logic for LaMetric device state updates."""

import asyncio
import re
from collections.abc import Callable
from datetime import timedelta
from time import monotonic
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_API_KEY, CONF_HOST
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from lametric import (
    App,
    DeviceModels,
    DeviceState,
    LaMetricApiError,
    LaMetricAuthenticationError,
    LaMetricConnectionError,
    StreamState,
)
from mashumaro.exceptions import InvalidFieldValue, MissingField

from .clients import StreamingDevice as LaMetricDevice
from .clients import StreamingPrivateDevice as LaMetricPrivateDevice
from .clients import require_idle
from .const import (
    APPS_REFRESH_INTERVAL,
    CONF_PORTAL_KEY,
    CONF_PORTAL_PASSWORD,
    DOMAIN,
    HOST_UNREACHABLE_ISSUE_THRESHOLD,
    ISSUE_HOST_UNREACHABLE,
    ISSUE_INVALID_API_KEY,
    LOGGER,
    PRIVATE_API_REFRESH_INTERVAL,
    STREAM_MASK_NONE,
    STREAM_STATUS_RECEIVING,
    STREAMING_POLL_INTERVAL,
    UPDATE_INTERVAL,
)
from .dmx_takeover import DmxTakeover
from .polling import Polling
from .sacn import SacnSender
from .sky_layout import Grid, SkyLayout, parse_layout, stream_grid
from .sky_mask import rasterize_mask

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

# Remember device state so an active stream can always serve cached data.
STATE_CACHE_KEY = f"{DOMAIN}_state_cache"


def forget_cached_state(hass: HomeAssistant, entry_id: str) -> None:
    """Drop the remembered device state of a removed entry."""
    hass.data.get(STATE_CACHE_KEY, {}).pop(entry_id, None)


def sky_mask_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, str | None]]:
    """Create the per-entry store for the streaming mask choice."""
    return Store(hass, 1, f"{DOMAIN}.sky_mask.{entry_id}", atomic_writes=True)


class LaMetricCoordinator(DataUpdateCoordinator[DeviceState]):
    """Coordinator for polling a LaMetric device."""

    config_entry: LaMetricConfigEntry
    stream_state: StreamState | None
    apps: dict[str, App]
    _last_apps_refresh: float | None
    _consecutive_connection_failures: int
    sky_layout: SkyLayout | None
    _last_layout_refresh: float | None
    # Settings of selected SKY effects (private API); None when not configured.
    app_settings: SkyAppSettingsCoordinator | None = None
    # sACN output (matrix mode), created on first use
    sacn_sender: SacnSender | None = None

    def __init__(self, hass: HomeAssistant, config_entry: LaMetricConfigEntry) -> None:
        """Set up the LaMetric device client and coordinator."""
        self.stream_active = False
        # the frame streamed last, for the stream preview: returns
        # (rgb888 data, width, height, triangle mode) or None
        self.stream_frame: Callable[[], tuple[bytes, int, int, bool] | None] | None = (
            None
        )
        # the frame of the running sACN effect: (rgb888 data, width, height,
        # triangle mode, the panels in matrix coordinates) or None
        self.sacn_frame: (
            Callable[[], tuple[bytes, int, int, bool, Any] | None] | None
        ) = None
        # the "SKY Effects" device: the light that streams, what started the
        # stream (template / script / music / night / ...), the template and
        # the renderer's current settings (clock, waves, ...)
        self.stream_light: Any = None
        self.stream_source: str | None = None
        self.stream_template: str | None = None
        self._last_stream_poll = 0.0
        self._stream_gone_polls = 0
        # where the running effect is shown: "stream", "sacn" or None
        self.effect_output: str | None = None
        self.dmx_takeover = DmxTakeover(hass, config_entry.entry_id)
        self.stream_controls: dict[str, Any] = {}
        # changes made with the SKY Effects device, per template (kept)
        self.stream_custom: dict[str, dict[str, Any]] = {}
        self._stream_custom_store: Store[dict[str, Any]] = Store(
            hass, 1, f"{DOMAIN}.stream_custom.{config_entry.entry_id}"
        )
        self.device = LaMetricDevice(
            host=config_entry.data[CONF_HOST],
            api_key=config_entry.data[CONF_API_KEY],
            session=async_get_clientsession(hass),
            is_streaming=lambda: self.streaming,
        )
        # lametric-py's private API client, for the SKY layout and the masks
        # of the stream renderer; the web portal login when there is one
        data = config_entry.data
        self.private_device = LaMetricPrivateDevice(
            host=data[CONF_HOST],
            key=data.get(CONF_PORTAL_KEY) or data[CONF_API_KEY],
            password=data.get(CONF_PORTAL_PASSWORD) or "",
            session=async_get_clientsession(hass),
            is_streaming=lambda: self.streaming,
            # the device API key when the web portal login is rejected
            fallback=(data[CONF_API_KEY], "") if data.get(CONF_PORTAL_KEY) else None,
        )
        self._consecutive_connection_failures = 0
        self.sky_layout = None
        self._last_layout_refresh = None
        self._mask_catalog: dict[str, tuple[str, str]] = {}
        self._last_mask_refresh: float | None = None
        self._mask_rasters: dict[tuple[str, Grid, int, int], bytes] = {}
        self._mask_images: dict[str, bytes] = {}
        self._mask_failed: set[str] = set()  # not loadable: not asked again
        self._last_prefetch_try = 0.0
        self.mask_catalog_revision = 0
        self.selected_mask_id: str | None = None
        self._mask_store = sky_mask_store(hass, config_entry.entry_id)
        self._prefetching_masks = False
        self._mask_selection_lock = asyncio.Lock()
        self._mask_catalog_lock = asyncio.Lock()
        self._layout_lock = asyncio.Lock()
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
        self._first_stream_check = True  # a stream left over from before?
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

        During a local stream all reads, including stream status, stay cached.
        """
        if self.streaming:
            if (
                self.data is not None
                and monotonic() - self._last_stream_poll
                >= STREAMING_POLL_INTERVAL.total_seconds()
            ):
                return await self._async_poll_during_stream(self.data)
            if self.data is not None:
                return self.data
            if (cached := self._cached_state) is not None:
                return cached
            raise UpdateFailed("Device state is unavailable during an active stream")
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
            self._count_connection_failure(last_error)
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
        self._device_state_ok()
        self._cache_state(device_state)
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
        if (
            device_state.model == DeviceModels.SKY
            and not self._prefetching_masks
            and not self.streaming
            and self.masks_incomplete
            and monotonic() - self._last_prefetch_try >= 60
        ):
            # until every mask is here (one failed attempt waited for the
            # next occasion before; a stream started then lacked them)
            self.async_schedule_mask_prefetch()
        await lab.async_tick(monotonic() - started)

        return device_state

    async def _async_poll_during_stream(self, last: DeviceState) -> DeviceState:
        """Read the stream status now and then during a stream.

        So a stream ended elsewhere (the LaMetric app, another program) is
        noticed: when the SKY no longer receives on two reads in a row, the
        stream is cleaned up here (and the device state read again). The
        device state itself is kept as it was until then.
        """
        self._last_stream_poll = monotonic()
        device = self.device
        device.reads_allowed = True
        try:
            # only the light stream status: the full device state is slow to
            # answer while the SKY is busy with frames (timeouts); it is read
            # again right after the stream ends
            stream = await device.stream_state
        except (
            UpdateFailed,
            LaMetricApiError,
            TimeoutError,
            aiohttp.ClientError,
        ) as error:
            LOGGER.debug(
                "Keeping the last state of %s while it streams: %s", device.host, error
            )
            return last
        finally:
            device.reads_allowed = False
        if getattr(stream, "status", None) == STREAM_STATUS_RECEIVING:
            self._stream_gone_polls = 0
        else:
            self._stream_gone_polls += 1
            if self._stream_gone_polls >= 2:
                self._stream_gone_polls = 0
                LOGGER.info(
                    "%s no longer receives the stream; cleaning up", device.host
                )
                self.config_entry.async_create_background_task(
                    self.hass, self._async_stream_ended(), f"{DOMAIN} stream ended"
                )
        return last

    async def _async_stream_ended(self) -> None:
        light = self.stream_light
        stop = getattr(light, "_async_stop_stream", None)
        if stop is None:
            await self.async_set_stream_active(False)
            return
        try:
            await stop()
        except HomeAssistantError as error:
            LOGGER.debug("Ended stream not stopped cleanly: %s", error)

    @property
    def effect_active(self) -> bool:
        """Whether an effect (or a stream) is shown, by stream or by sACN."""
        return self.streaming or self.effect_output == "sacn"

    @property
    def streaming(self) -> bool:
        """Return the local stream flag, without querying the device."""
        return self.stream_active

    @property
    def _cached_state(self) -> DeviceState | None:
        """Return the remembered state, but only for a device that can stream."""
        state = self.hass.data.get(STATE_CACHE_KEY, {}).get(self.config_entry.entry_id)
        return state if state is not None and state.model == DeviceModels.SKY else None

    def _cache_state(self, state: DeviceState) -> None:
        self.hass.data.setdefault(STATE_CACHE_KEY, {})[self.config_entry.entry_id] = (
            state
        )

    async def async_set_stream_active(self, active: bool) -> None:
        """Mark a stream started or ended independently of device status.

        Entities stay available when this switches on: a poll that failed while
        the stream started must not keep them unavailable until the next check.
        Switching off resumes normal polling immediately.
        """
        if active == self.stream_active:
            return
        self.stream_active = active
        self._last_stream_poll = monotonic()  # first slow poll in a while
        self._stream_gone_polls = 0
        if active:
            self.device.cached_stream_state = self.stream_state
            if not self.last_update_success and self.data is not None:
                self.async_set_updated_data(self.data)
            return
        self.device.cached_stream_state = None
        self.stream_frame = None
        self.stream_source = None
        self.stream_template = None
        self.stream_controls = {}
        if self.effect_output == "stream":
            self.effect_output = None
        await self.async_request_refresh()
        if self.data is not None and self.data.model == DeviceModels.SKY:
            self.async_schedule_mask_prefetch()

    async def async_refresh_stream_state(self) -> None:
        """Refresh the stream state without failing; keep the old one on errors."""
        if self.streaming:
            return
        try:
            self.stream_state = await self.device.stream_state
        except (LaMetricApiError, TimeoutError, aiohttp.ClientError) as error:
            LOGGER.debug(
                "Failed to refresh stream state for %s: %s", self.device.host, error
            )

    async def async_refresh_sky_layout(self) -> SkyLayout:
        """The layout read now (panels moved, added or removed), unless streaming.

        Effects start with it, so the panels, the sACN matrix, masks and the
        clock follow a changed arrangement right away.
        """
        if not self.streaming:
            async with self._layout_lock:
                self._last_layout_refresh = None
        return await self.async_get_sky_layout()

    async def async_get_sky_layout(self) -> SkyLayout:
        """Return a recent validated layout, fetching it on demand."""
        async with self._layout_lock:
            if (
                self.sky_layout is not None
                and self._last_layout_refresh is not None
                and (
                    self.streaming
                    or monotonic() - self._last_layout_refresh
                    < PRIVATE_API_REFRESH_INTERVAL.total_seconds()
                )
            ):
                return self.sky_layout

            require_idle(self.streaming)
            self.sky_layout = None
            self._last_layout_refresh = None
            try:
                layout = parse_layout(await self.private_device.get_layout())
            except ValueError as error:
                raise HomeAssistantError(f"Invalid SKY layout: {error}") from error
            self.sky_layout = layout
            self._last_layout_refresh = monotonic()
            return layout

    async def async_load_mask_selection(self) -> None:
        """Restore the selected streaming mask before entities become available."""
        data = await self._mask_store.async_load()
        if data is None:
            return
        if (
            not isinstance(data, dict)
            or "mask_id" not in data
            or (
                data["mask_id"] is not None
                and (
                    not isinstance(data["mask_id"], str)
                    or not data["mask_id"]
                    or data["mask_id"] == STREAM_MASK_NONE
                )
            )
        ):
            raise HomeAssistantError("Invalid stored SKY streaming mask selection")
        self.selected_mask_id = data["mask_id"]

    async def async_set_mask_selection(self, identifier: str | None) -> None:
        """Persist a valid mask selection and notify dependent entities."""
        async with self._mask_selection_lock:
            if identifier is not None:
                await self.async_get_sky_masks()
                if identifier not in self._mask_catalog:
                    raise HomeAssistantError(f"Unknown SKY mask: {identifier}")
            await self._mask_store.async_save({"mask_id": identifier})
            self.selected_mask_id = identifier
            self.async_update_listeners()

    async def async_get_sky_masks(self) -> list[dict[str, str]]:
        """Return the device's mask identifiers and names, without resource URLs."""
        async with self._mask_catalog_lock:
            return await self._async_get_sky_masks_locked()

    async def _async_get_sky_masks_locked(self) -> list[dict[str, str]]:
        """Refresh the catalog at most once while concurrent consumers wait."""
        if self._last_mask_refresh is None or (
            not self.streaming
            and monotonic() - self._last_mask_refresh
            >= PRIVATE_API_REFRESH_INTERVAL.total_seconds()
        ):
            require_idle(self.streaming)
            masks: dict[str, tuple[str, str]] = {}
            for item in await self.private_device.get_panel_masks():
                if not isinstance(item, dict):
                    raise HomeAssistantError("Invalid SKY mask catalog")
                identifier, name, image = (
                    item.get("id"),
                    item.get("name"),
                    item.get("image"),
                )
                if identifier == STREAM_MASK_NONE:
                    continue
                if (
                    not isinstance(identifier, str)
                    or not identifier
                    or identifier in masks
                    or not isinstance(name, str)
                    or not isinstance(image, str)
                ):
                    raise HomeAssistantError("Invalid SKY mask catalog")
                try:
                    url = urlsplit(image)
                except ValueError as error:
                    raise HomeAssistantError(
                        "Invalid SKY mask resource path"
                    ) from error
                if (
                    url.query
                    or url.fragment
                    or not re.fullmatch(
                        r"/api/v1/resources/panel-masks/res/images/[A-Za-z0-9._-]+\.svg",
                        url.path,
                    )
                ):
                    raise HomeAssistantError("Invalid SKY mask resource path")
                masks[identifier] = (name, url.path)
            self._mask_catalog = masks
            self._mask_rasters.clear()
            self._mask_images.clear()
            self._mask_failed.clear()
            self.mask_catalog_revision += 1
            self._last_mask_refresh = monotonic()
            if not self._prefetching_masks:
                self.async_schedule_mask_prefetch()
        return [
            {"id": identifier, "name": name}
            for identifier, (name, _) in self._mask_catalog.items()
        ]

    @property
    def masks_incomplete(self) -> bool:
        """Whether masks still have to be loaded before a stream."""
        return not self._mask_catalog or any(
            identifier not in self._mask_images and identifier not in self._mask_failed
            for identifier in self._mask_catalog
        )

    async def async_prefetch_sky_masks(self) -> None:
        """Download every mask while no stream runs (in the background).

        Nothing can be read from the SKY during a stream, so a mask chosen
        while one runs must already be here.
        """
        if self._prefetching_masks or self.streaming:
            return
        self._prefetching_masks = True
        self._last_prefetch_try = monotonic()
        try:
            await self.async_get_sky_masks()
            for identifier in list(self._mask_catalog):
                if self.streaming:
                    return  # the next idle time continues
                if identifier in self._mask_images:
                    continue
                try:
                    await self.async_get_sky_mask_image(identifier)
                except HomeAssistantError as error:
                    self._mask_failed.add(identifier)
                    LOGGER.debug("SKY mask %s not loaded: %s", identifier, error)
                await asyncio.sleep(0.2)
        except HomeAssistantError as error:
            LOGGER.debug("SKY masks not loaded: %s", error)
        finally:
            self._prefetching_masks = False

    @callback
    def async_schedule_mask_prefetch(self) -> None:
        """Load the masks soon, without waiting for it."""
        self.hass.async_create_background_task(
            self.async_prefetch_sky_masks(), "lametric sky masks"
        )

    async def async_get_sky_mask(
        self,
        identifier: str,
        layout: SkyLayout,
        width: int,
        height: int,
        *,
        grid: Grid | None = None,
    ) -> bytes:
        """Download and rasterize a mask from this device only.

        ``grid``: the panels to lay it on (default: the stream canvas grid).
        """
        await self.async_get_sky_masks()
        if identifier not in self._mask_catalog:
            raise HomeAssistantError(f"Unknown SKY mask: {identifier}")
        grid = grid or stream_grid(layout)
        cache_key = (identifier, grid, width, height)
        if cache_key in self._mask_rasters:
            return self._mask_rasters[cache_key]

        body = await self.async_get_sky_mask_image(identifier)
        revision = self.mask_catalog_revision
        try:
            mask = await self.hass.async_add_executor_job(
                rasterize_mask, body, grid, width, height
            )
        except ValueError as error:
            raise HomeAssistantError(f"Invalid SKY mask: {error}") from error
        if revision != self.mask_catalog_revision:
            return await self.async_get_sky_mask(
                identifier, layout, width, height, grid=grid
            )
        self._mask_rasters[cache_key] = mask
        return mask

    async def async_get_sky_mask_image(self, identifier: str) -> bytes:
        """Download a size-limited mask only from the configured device."""
        await self.async_get_sky_masks()
        if identifier not in self._mask_catalog:
            raise HomeAssistantError(f"Unknown SKY mask: {identifier}")
        if identifier in self._mask_images:
            return self._mask_images[identifier]
        require_idle(self.streaming)
        path = self._mask_catalog[identifier][1]
        revision = self.mask_catalog_revision
        # Do not follow redirects: the private API cookie must stay on this device.
        session = async_get_clientsession(self.hass)
        try:
            async with (
                asyncio.timeout(self.private_device.request_timeout),
                session.get(
                    f"http://{self.private_device.host}{path}",
                    headers=self.private_device._headers(True),
                    allow_redirects=False,
                ) as response,
            ):
                if response.status != 200:
                    raise HomeAssistantError("Failed to download SKY mask")
                body = bytearray()
                async for chunk in response.content.iter_chunked(65536):
                    body.extend(chunk)
                    if len(body) > 512 * 1024:
                        raise HomeAssistantError("SKY mask exceeds the size limit")
        except (aiohttp.ClientError, TimeoutError) as error:
            raise HomeAssistantError("Failed to download SKY mask") from error
        image = bytes(body)
        if revision != self.mask_catalog_revision:
            return await self.async_get_sky_mask_image(identifier)
        self._mask_images[identifier] = image
        return image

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
            self._async_set_issue(
                ISSUE_INVALID_API_KEY, translation_key="invalid_api_key"
            )
            raise ConfigEntryAuthFailed from error

        except LaMetricApiError as error:
            # Network or device error (counted per poll, see _poll_failed)
            raise UpdateFailed(
                f"Failed to fetch data from LaMetric device at {self.device.host}: "
                f"{failure_reason(error)}"
            ) from error

    def _count_connection_failure(self, error: UpdateFailed) -> None:
        """A poll the device did not answer; several in a row: repair issue."""
        if not isinstance(error.__cause__, LaMetricConnectionError):
            return
        self._consecutive_connection_failures += 1
        if self._consecutive_connection_failures >= HOST_UNREACHABLE_ISSUE_THRESHOLD:
            self._async_set_issue(
                ISSUE_HOST_UNREACHABLE, translation_key="host_unreachable"
            )

    def _device_state_ok(self) -> None:
        """A good answer: clear the failure count and the repair issues."""
        self._consecutive_connection_failures = 0
        self._async_delete_issue(ISSUE_INVALID_API_KEY)
        self._async_delete_issue(ISSUE_HOST_UNREACHABLE)

    def _async_set_issue(self, issue_type: str, *, translation_key: str) -> None:
        """Create or refresh a fixable repair issue for this config entry."""
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            f"{issue_type}_{self.config_entry.entry_id}",
            is_fixable=True,
            severity=ir.IssueSeverity.ERROR,
            translation_key=translation_key,
            config_entry_id=self.config_entry.entry_id,
            data={"entry_id": self.config_entry.entry_id},
        )

    def _async_delete_issue(self, issue_type: str) -> None:
        """Delete a repair issue for this config entry, if it exists."""
        ir.async_delete_issue(
            self.hass, DOMAIN, f"{issue_type}_{self.config_entry.entry_id}"
        )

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

    async def async_load_stream_custom(self) -> None:
        """Load the template changes made with the SKY Effects device."""
        stored = await self._stream_custom_store.async_load()
        self.stream_custom = {
            key: value
            for key, value in (stored or {}).items()
            if isinstance(value, dict)
        }

    def save_stream_custom(self) -> None:
        """Keep the template changes (written shortly after)."""
        self._stream_custom_store.async_delay_save(lambda: self.stream_custom, 2)

    async def async_read_visible_ref(self) -> str | None:
        """Read which effect is on screen now (not from the last poll)."""
        if self.streaming:
            return None
        self.apps = await self.device.installed_apps
        return self.visible_ref()

    async def async_show_ref(self, ref: str) -> None:
        """Bring an effect ('package|widget') back to the screen."""
        if self.streaming:
            return
        app_id, _, widget_id = ref.partition("|")
        await self.device.activate_widget(app_id=app_id, widget_id=widget_id)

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
        if self.streaming:
            return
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

    async def _async_stop_leftover_stream(self) -> None:
        """A stream from before Home Assistant started: stop it.

        After a restart nothing feeds the SKY any more, but it can still
        report receiving (and show the last frame). Only at the first stream
        check, and only while this integration sends nothing itself.
        """
        if (
            getattr(self.stream_state, "status", None) != STREAM_STATUS_RECEIVING
            or self.streaming
            or self.effect_output == "sacn"
        ):
            return
        LOGGER.info(
            "%s still receives a stream from before; stopping it", self.device.host
        )
        try:
            await self.device.stop_stream()
            self.stream_state = await self.device.stream_state
        except (LaMetricApiError, TimeoutError, aiohttp.ClientError) as error:
            LOGGER.debug("Leftover stream not stopped: %s", error)

    async def _async_refresh_stream_state(self, device_state: DeviceState) -> None:
        """Refresh SKY stream state without failing the primary coordinator poll."""
        self._stream_error = None
        if self.streaming:
            return
        if device_state.model != DeviceModels.SKY:
            self.stream_state = None
            return

        try:
            self.stream_state = await self.device.stream_state
            if self._first_stream_check:
                self._first_stream_check = False
                await self._async_stop_leftover_stream()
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
