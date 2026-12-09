"""Image entities: the SKY's panel layout, the stream preview and the effects'
style previews."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Any

from homeassistant.components.image import ImageEntity
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.util import dt as dt_util
from lametric import DeviceModels, LaMetricApiError

from .const import LOGGER
from .coordinator import LaMetricConfigEntry, LaMetricCoordinator
from .device_settings import device_setting_entities
from .effect_entities import (
    SkyDisplayedImagesPreview,
    build_effect_entities,
    effect_settings_enabled,
)
from .entity import LaMetricEntity, async_cleanup_stale_entities
from .sky_layout import SkyLayout
from .sky_mask import render_preview, render_stream_preview
from .stream_device import stream_device_info


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: LaMetricConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """SKY: layout / stream preview, panel shape, style and GIF previews."""
    coordinator = config_entry.runtime_data
    unique_id = f"{coordinator.data.serial_number}-sky_preview"
    stream_id = f"{coordinator.data.serial_number}-stream_preview"
    sky_stream_id = f"{coordinator.data.serial_number}-stream_preview_sky"
    is_sky = coordinator.data.model == DeviceModels.SKY
    async_cleanup_stale_entities(
        hass,
        config_entry,
        Platform.IMAGE,
        {unique_id, stream_id, sky_stream_id} if is_sky else set(),
        {unique_id, stream_id, sky_stream_id},
    )
    if is_sky:
        async_add_entities(
            [
                LaMetricSkyPreview(hass, coordinator),
                LaMetricStreamPreview(hass, coordinator),
                # the same picture on the SKY itself
                LaMetricStreamPreview(hass, coordinator, on_sky=True),
            ]
        )
    app_settings = coordinator.app_settings
    if app_settings is None or not effect_settings_enabled(config_entry):
        return
    async_add_entities(device_setting_entities(coordinator, app_settings, "image"))
    # preview pictures of the effects' chosen styles
    async_add_entities(build_effect_entities(hass, config_entry, "image"))
    # the GIF(s) of the effect on screen
    async_add_entities([SkyDisplayedImagesPreview(hass, coordinator)])


class LaMetricSkyPreview(LaMetricEntity, ImageEntity):
    """Show the SKY layout and selected streaming mask."""

    _attr_translation_key = "sky_preview"
    _attr_content_type = "image/png"

    def __init__(self, hass: HomeAssistant, coordinator: LaMetricCoordinator) -> None:
        """Initialize the image entity and its cached preview."""
        LaMetricEntity.__init__(self, coordinator)
        ImageEntity.__init__(self, hass)
        self._attr_unique_id = f"{coordinator.data.serial_number}-sky_preview"
        # belongs to the stream: panels and the streaming mask
        self._attr_device_info = stream_device_info(hass, coordinator)
        self._image: bytes | None = None
        self._plain_image: bytes | None = None
        self._plain_layout: SkyLayout | None = None
        self._rendered_key: tuple[SkyLayout, str | None, int] | None = None
        self._preview_selection: str | None = None
        self._status: str | None = None
        self._generation = 0
        self._refresh_task: asyncio.Task[None] | None = None

    @property
    def available(self) -> bool:
        """An image requires a usable layout and a reachable coordinator."""
        return super().available and self._image is not None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Explain when the selected mask could not be displayed."""
        return {
            "selected_mask_id": self.coordinator.selected_mask_id,
            "preview_status": self._status,
        }

    async def async_image(self) -> bytes | None:
        """Return the cached PNG without triggering another refresh."""
        return self._image

    async def async_added_to_hass(self) -> None:
        """Start the initial preview refresh."""
        await super().async_added_to_hass()
        self._schedule_refresh()

    async def async_will_remove_from_hass(self) -> None:
        """Cancel an unfinished refresh."""
        if self._refresh_task is not None:
            self._refresh_task.cancel()
        await super().async_will_remove_from_hass()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._generation += 1
        if self._preview_selection != self.coordinator.selected_mask_id:
            self._set_image(self._plain_image)
            self._rendered_key = None
            self._status = "loading"
            self._preview_selection = self.coordinator.selected_mask_id
        self._schedule_refresh()
        super()._handle_coordinator_update()

    @callback
    def _schedule_refresh(self) -> None:
        if self._refresh_task is None or self._refresh_task.done():
            self._refresh_task = self.hass.async_create_task(self._async_refresh())

    @callback
    def _set_image(self, image: bytes | None) -> None:
        if self._image != image:
            self._image = image
            self._attr_image_last_updated = dt_util.utcnow()

    async def _async_refresh(self) -> None:
        while True:
            generation = self._generation
            selected = self.coordinator.selected_mask_id
            status: str | None = None
            try:
                layout = await self.coordinator.async_get_sky_layout()
                if self._plain_layout != layout or self._plain_image is None:
                    plain = await self.hass.async_add_executor_job(
                        render_preview, layout, None
                    )
                else:
                    plain = self._plain_image
            except (LaMetricApiError, HomeAssistantError, ValueError, OSError) as error:
                if generation != self._generation:
                    continue
                LOGGER.warning("Could not render SKY layout preview: %s", error)
                self._plain_image = None
                self._plain_layout = None
                self._rendered_key = None
                self._set_image(None)
                self._status = "layout_unavailable"
                self.async_write_ha_state()
                return

            preview = plain
            key: tuple[SkyLayout, str | None, int] | None
            if selected is not None:
                try:
                    svg = await self.coordinator.async_get_sky_mask_image(selected)
                    key = (layout, selected, self.coordinator.mask_catalog_revision)
                    if self._rendered_key == key and self._image is not None:
                        preview = self._image
                    else:
                        preview = await self.hass.async_add_executor_job(
                            render_preview, layout, svg
                        )
                except (
                    LaMetricApiError,
                    HomeAssistantError,
                    ValueError,
                    OSError,
                ) as error:
                    if generation != self._generation:
                        continue
                    LOGGER.warning("Could not render selected SKY mask: %s", error)
                    status = "mask_unavailable"
                    key = None
            else:
                key = (layout, None, self.coordinator.mask_catalog_revision)
            if generation != self._generation:
                continue
            if key is not None and key[2] != self.coordinator.mask_catalog_revision:
                continue
            self._plain_layout = layout
            self._plain_image = plain
            self._rendered_key = key
            self._preview_selection = selected
            self._status = status
            self._set_image(preview)
            self.async_write_ha_state()
            return


STREAM_PREVIEW_INTERVAL = timedelta(seconds=2)


class LaMetricStreamPreview(LaMetricEntity, ImageEntity):
    """What the SKY streams right now, drawn on its panels (every 2 s).

    Shows frames of the stream renderer and frames sent with
    send_stream_data; without a stream the panels are dark.
    """

    _attr_translation_key = "stream_preview"
    _attr_content_type = "image/png"

    def __init__(
        self,
        hass: HomeAssistant,
        coordinator: LaMetricCoordinator,
        on_sky: bool = False,
    ) -> None:
        """No picture until the layout is known; on the stream device or the SKY."""
        LaMetricEntity.__init__(self, coordinator)
        ImageEntity.__init__(self, hass)
        serial = coordinator.data.serial_number
        if on_sky:
            self._attr_unique_id = f"{serial}-stream_preview_sky"
            self._attr_translation_key = "stream_preview_sky"
        else:
            self._attr_unique_id = f"{serial}-stream_preview"
            self._attr_device_info = stream_device_info(hass, coordinator)
        self._image: bytes | None = None
        self._shown: object = False  # the frame data shown (None: dark panels)
        self._busy = False

    @property
    def available(self) -> bool:
        """Available once the panels could be drawn."""
        return super().available and self._image is not None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Whether a stream is shown."""
        return {"streaming": self._shown not in (None, False)}

    async def async_image(self) -> bytes | None:
        """The picture drawn last."""
        return self._image

    async def async_added_to_hass(self) -> None:
        """Draw the panels, then follow the stream."""
        await super().async_added_to_hass()
        self.async_on_remove(
            async_track_time_interval(
                self.hass, self._async_tick, STREAM_PREVIEW_INTERVAL
            )
        )
        await self._async_tick()

    async def _async_tick(self, _now: Any = None) -> None:
        if self._busy:
            return
        source = self.coordinator.stream_frame if self.coordinator.streaming else None
        frame = source() if source is not None else None
        data = frame[0] if frame is not None else None
        if data is self._shown or (data is None and self._shown is None):
            return
        self._busy = True
        try:
            layout = await self.coordinator.async_get_sky_layout()
            if frame is not None:
                rgb, width, height, triangle = frame
                picture = await self.hass.async_add_executor_job(
                    render_stream_preview, layout, rgb, width, height, triangle
                )
            else:
                picture = await self.hass.async_add_executor_job(
                    render_stream_preview, layout, None, 0, 0
                )
        except (HomeAssistantError, LaMetricApiError, ValueError) as error:
            LOGGER.debug("Stream preview not drawn: %s", error)
            return
        finally:
            self._busy = False
        self._shown = data
        self._image = picture
        self._attr_image_last_updated = dt_util.utcnow()
        self.async_write_ha_state()
