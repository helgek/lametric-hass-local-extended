"""Entities for the settings of selected SKY effects.

Every selected effect widget becomes a device ("SKY My Season") connected via
the SKY, with one entity per setting. Settings are configuration entities.
"""

from __future__ import annotations

import base64
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from time import monotonic
from typing import Any, NamedTuple
from xml.sax.saxutils import escape, quoteattr

import aiohttp
from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.components.button import ButtonEntity
from homeassistant.components.image import ImageEntity
from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_HS_COLOR,
    ATTR_RGB_COLOR,
    ColorMode,
    LightEntity,
)
from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.components.select import SelectEntity
from homeassistant.components.sensor import SensorEntity
from homeassistant.components.switch import SwitchEntity
from homeassistant.components.text import TextEntity
from homeassistant.const import EntityCategory
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util
from homeassistant.util import slugify
from lametric import LaMetricApiError

from .app_settings import (
    NO_MASK,
    SUPPORT_ANALYSED,
    SkyAppSettingsCoordinator,
)
from .color_presets import (
    COLOR_PRESETS,
    COUNTRY_PRESETS,
    GRADIENT_LEFT_OUT,
    MAX_PRESET_COLORS,
    PRESET_CUSTOM,
    THEMES,
    banded,
    evenly,
    fit_colors,
    number_labels,
    preset_for,
)
from .const import CONF_ICON_LIBRARY, DOMAIN, LOGGER
from .coordinator import LaMetricConfigEntry, LaMetricCoordinator
from .effect_metadata import (
    ENABLED_DEBUG_SETTINGS,
    KIND_CHOICE,
    KIND_CLOCK_ICON,
    KIND_COLOR_LIST,
    KIND_FLAG_LIST,
    KIND_GIF_LIST,
    KIND_GRADIENT,
    KIND_HEX_COLOR,
    KIND_HSV_COLOR,
    KIND_LIVE_CHOICE,
    KIND_LIVE_COLOR,
    KIND_LIVE_ITEM,
    KIND_MASK,
    KIND_PERCENT,
    KIND_RAW_NUMBER,
    KIND_SWITCH,
    LIVE_KINDS,
    MAX_GIFS,
    MAX_GRADIENT_STOPS,
    PAGE_DATA_KEY,
    EffectField,
    EffectMeta,
    format_gradient,
    get_path,
    hex_to_rgb,
    make_gradient,
    parse_color_list,
    parse_gradient,
    rgb_to_hex,
    spread_evenly,
)
from .entity import DeviceOnlineMixin
from .gifs import (
    SYNC_MERGE,
    SYNC_MIRROR,
    SYNC_MODES,
    FolderScan,
    InvalidGifError,
    SyncPlan,
    image_data_uri,
    plan_sync,
    scan_folder,
    with_image_id,
)
from .helpers import device_by_identifier
from .icon_library import follower_ids
from .live_page import ControlState
from .options_flow import effect_choices
from .pixel_flags import flag_image, flag_names, still_flags

NO_STYLE = "None"
CUSTOM_GRADIENT = "Custom"
COLOR_LIST_PATTERN = r"^\s*#[0-9a-fA-F]{6}(\s*,\s*#[0-9a-fA-F]{6})*\s*$"
GRADIENT_PATTERN = (
    r"^\s*#[0-9a-fA-F]{6}\s*@?\s*\d{1,3}(\.\d+)?\s*%?"
    r"(\s*,\s*#[0-9a-fA-F]{6}\s*@?\s*\d{1,3}(\.\d+)?\s*%?)+\s*$"
)


def _parent_area_name(
    hass: HomeAssistant, serial: str, entry_id: str | None = None
) -> str | None:
    """Area of the SKY device, so effect devices land in the same area."""
    device = device_by_identifier(hass, (DOMAIN, serial), entry_id)
    if device is None or device.area_id is None:
        return None
    area = ar.async_get(hass).async_get_area(device.area_id)
    return area.name if area else None


def _parent_device_id(
    hass: HomeAssistant, serial: str, entry_id: str | None = None
) -> str | None:
    """Registry id of the SKY device (effect devices link to it)."""
    device = device_by_identifier(hass, (DOMAIN, serial), entry_id)
    return device.id if device is not None else None


# Ids the integration's own per-effect entities use ("<serial>-<ref>-mode" is
# the copy of the SKY's mode select); settings with these keys get a prefix
RESERVED_IDS = frozenset({"mode", "activate", "active", "position", "sky_light"})


def setting_id(key: str) -> str:
    """Unique-id part of a setting ("mode" -> "setting-mode")."""
    return f"setting-{key}" if key in RESERVED_IDS else key


class EffectPlace(NamedTuple):
    """Where effect devices go: the SKY's area and registry id."""

    area: str | None
    parent_device_id: str | None


def effect_device_info(
    parent: LaMetricCoordinator, ref: str, effect_name: str, place: EffectPlace
) -> DeviceInfo:
    """Device of one effect widget, connected via the SKY.

    Uses ``via_device_id``: the older ``via_device`` identifier tuple is
    deprecated and makes Home Assistant 2026.8+ reject some entities.
    """
    serial = parent.data.serial_number
    info = DeviceInfo(
        identifiers={(DOMAIN, f"{serial}-{ref}")},
        name=f"{parent.data.name} {effect_name}",
        manufacturer="LaMetric Inc.",
        model="SKY app / effect",
        model_id=ref.partition("|")[0],
        suggested_area=place.area,
    )
    if place.parent_device_id:
        info.via_device_id = place.parent_device_id
    return info


async def async_read_image(
    hass: HomeAssistant, file: str | None, url: str | None
) -> bytes:
    """Read an image from an allowed file or download it (max 512 KB)."""
    if bool(file) == bool(url):
        raise ServiceValidationError("Give either a file or a url")
    if file:
        if not hass.config.is_allowed_path(file):
            raise ServiceValidationError(
                f"{file} is not in an allowed directory (see allowlist_external_dirs)"
            )

        def _read() -> bytes:
            with open(file, "rb") as handle:
                return handle.read(512 * 1024)

        try:
            return await hass.async_add_executor_job(_read)
        except OSError as error:
            raise ServiceValidationError(f"Cannot read {file}: {error}") from error
    assert url is not None
    session = async_get_clientsession(hass)
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=20)) as resp:
            resp.raise_for_status()
            return await resp.content.read(512 * 1024)
    except (aiohttp.ClientError, TimeoutError) as error:
        raise HomeAssistantError(f"Cannot download {url}: {error}") from error


class LaMetricEffectEntity(
    DeviceOnlineMixin, CoordinatorEntity[SkyAppSettingsCoordinator]
):
    """Base for one setting of one effect widget."""

    _attr_has_entity_name = True
    _attr_entity_category: EntityCategory | None = EntityCategory.CONFIG
    # Added to the name: what this entity's Details (attributes) show
    _details_hint: str | None = None

    def __init__(
        self,
        coordinator: SkyAppSettingsCoordinator,
        parent: LaMetricCoordinator,
        ref: str,
        effect_name: str,
        field: EffectField,
        *,
        area: EffectPlace,
        suffix: str = "",
        name: str | None = None,
    ) -> None:
        """Bind the entity to a widget ("package|widget") and a setting."""
        super().__init__(coordinator)
        serial = parent.data.serial_number
        self._ref = ref
        self._package = ref.partition("|")[0]
        self._field = field
        self._parent = parent
        self._suffix = suffix
        self._attr_unique_id = f"{serial}-{ref}-{setting_id(field.key)}{suffix}"
        self._attr_name = name or field.label
        if self._details_hint:
            self._attr_name = f"{self._attr_name} ({self._details_hint})"
        self._attr_device_info = effect_device_info(parent, ref, effect_name, area)
        # Debug settings (hidden in the LaMetric app) start disabled, except
        # a few that users want at hand (Patchwork Quilts: darker/lighter)
        keep = ENABLED_DEBUG_SETTINGS.get(ref.partition("|")[0], frozenset())
        self._attr_entity_registry_enabled_default = (
            not field.debug or field.key in keep
        )

    def enable_by_default(self, enabled: bool) -> None:
        """Whether the entity starts enabled (debug settings stay disabled)."""
        self._attr_entity_registry_enabled_default = (
            enabled and self._attr_entity_registry_enabled_default
        )

    @property
    def _settings(self) -> dict[str, Any] | None:
        return (self.coordinator.data or {}).get(self._ref)

    @property
    def available(self) -> bool:
        """Available while the widget and the setting exist on the device."""
        settings = self._settings
        if settings is not None and any(
            r.lstrip("!").startswith("@") for r in self._field.requires_all
        ):  # rules on answers the page asked the app for
            answers = self.coordinator.page_answers.get(self._ref, {})
            settings = {**settings, PAGE_DATA_KEY: answers}
        return (
            self._online()
            and settings is not None
            and self._field.available_in(settings)
        )

    def _online(self) -> bool:
        """Device reachable and its settings page read."""
        return bool(self.coordinator.last_update_success) and self._device_online

    def _value(self, key: str | None = None) -> Any:
        value = get_path(self._settings, key or self._field.key)
        if value is None and key in (None, self._field.key):
            return self._field.default
        return value

    async def _async_set(self, changes: dict[str, Any]) -> None:
        await self.coordinator.async_set(self._ref, changes)


class EffectNumber(LaMetricEffectEntity, NumberEntity):
    """Slider setting (0-100 %)."""

    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_mode = NumberMode.SLIDER

    @property
    def native_value(self) -> float | None:
        """Current slider position."""
        try:
            return float(self._value())
        except TypeError, ValueError:
            return None

    async def async_set_native_value(self, value: float) -> None:
        """Write the new slider position."""
        await self._async_set({self._field.key: round(value)})


class EffectRawNumber(LaMetricEffectEntity, NumberEntity):
    """Free number from the app's Debug tab (e.g. a slider's real range).

    The 0-100 % sliders map onto <setting>_min ... <setting>_max; changing
    these changes what the slider does on the SKY.
    """

    _attr_native_min_value = -1_000_000
    _attr_native_max_value = 1_000_000
    _attr_native_step = 0.0001
    _attr_mode = NumberMode.BOX
    _attr_icon = "mdi:bug-outline"

    @property
    def native_value(self) -> float | None:
        """Current value."""
        try:
            return float(self._value())
        except TypeError, ValueError:
            return None

    async def async_set_native_value(self, value: float) -> None:
        """Write the value (stored in the type the SKY uses)."""
        await self._async_set(
            {self._field.key: int(value) if float(value).is_integer() else value}
        )


class EffectSwitch(LaMetricEffectEntity, SwitchEntity):
    """On/off setting."""

    @property
    def is_on(self) -> bool | None:
        """Current state."""
        value = self._value()
        return bool(value) if value is not None else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable the setting."""
        await self._async_set({self._field.key: True})

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable the setting."""
        await self._async_set({self._field.key: False})


class EffectChoice(LaMetricEffectEntity, SelectEntity):
    """Setting with fixed options (e.g. Animation, Shape, Mode)."""

    @property
    def options(self) -> list[str]:
        """Option labels as shown in the LaMetric app."""
        return [o.label for o in self._field.options]

    @property
    def current_option(self) -> str | None:
        """Label of the stored value."""
        value = self._value()
        for option in self._field.options:
            if option.value == value or str(option.value) == str(value):
                return option.label
        return None

    async def async_select_option(self, option: str) -> None:
        """Write the value belonging to the chosen label."""
        for choice in self._field.options:
            if choice.label == option:
                await self._async_set({self._field.key: choice.value})
                return
        raise ServiceValidationError(f"Unknown option {option}")


class EffectStyle(LaMetricEffectEntity, SelectEntity):
    """Surface style (mask) of the effect."""

    _attr_icon = "mdi:texture-box"

    def _labels(self) -> dict[str, str]:
        return app_list_labels(self.coordinator.masks)

    @property
    def options(self) -> list[str]:
        """'None' plus all styles the SKY offers, numbered in its order."""
        return [NO_STYLE, *self._labels().values()]

    @property
    def current_option(self) -> str | None:
        """The current style."""
        mask = self._value()
        if not isinstance(mask, dict) or str(mask.get("id")) == NO_MASK["id"]:
            return NO_STYLE
        # by id (names may differ from the SKY's list), else by name
        known = next(
            (
                m
                for m in self.coordinator.masks
                if str(m.get("id")) == str(mask.get("id"))
            ),
            mask,
        )
        name = str(known.get("name") or mask.get("name"))
        return self._labels().get(name, name)

    async def async_select_option(self, option: str) -> None:
        """Write the chosen style object."""
        if option == NO_STYLE:
            await self._async_set({self._field.key: dict(NO_MASK)})
            return
        labels = self._labels()
        for mask in self.coordinator.masks:
            if labels.get(str(mask.get("name"))) == option:
                await self._async_set(
                    {
                        self._field.key: {
                            "id": mask.get("id"),
                            "image": mask.get("image"),
                            "name": mask.get("name"),
                        }
                    }
                )
                return
        raise ServiceValidationError(f"Unknown style {option}")


class EffectStylePreview(LaMetricEffectEntity, ImageEntity):
    """Preview picture of the chosen surface style, as the LaMetric app shows it."""

    _attr_icon = "mdi:texture-box"
    _attr_entity_category = None

    def __init__(self, hass: HomeAssistant, *args: Any, **kwargs: Any) -> None:
        """Bind to the style setting."""
        LaMetricEffectEntity.__init__(self, *args, **kwargs)
        ImageEntity.__init__(self, hass)
        self._shown: str | None = None
        self._update_shown()

    def _image_url(self) -> str | None:
        mask = self._value()
        if not isinstance(mask, dict) or str(mask.get("id")) == NO_MASK["id"]:
            return None
        image = mask.get("image")
        if not image:  # stored without its picture: the SKY's list has it
            image = next(
                (
                    m.get("image")
                    for m in self.coordinator.masks
                    if str(m.get("id")) == str(mask.get("id"))
                ),
                None,
            )
        return str(image) if image else None

    def _update_shown(self) -> None:
        url = self._image_url()
        if url != self._shown:
            self._shown = url
            self._attr_image_last_updated = dt_util.utcnow()
            self._attr_content_type = (
                "image/svg+xml" if (url or "").lower().endswith(".svg") else "image/png"
            )

    @callback
    def _handle_coordinator_update(self) -> None:
        self._update_shown()
        super()._handle_coordinator_update()

    @property
    def available(self) -> bool:
        """While a style with a picture is chosen."""
        return super().available and self._shown is not None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Name of the style shown."""
        mask = self._value()
        return {"style": mask.get("name") if isinstance(mask, dict) else None}

    async def async_image(self) -> bytes | None:
        """The style's preview picture from the SKY."""
        if self._shown is None:
            return None
        picture: bytes | None = await self.coordinator.async_picture(self._shown)
        return picture


_DATA_IMAGE = re.compile(
    r"^data:image/(gif|png|jpeg|webp|svg\+xml);base64,[A-Za-z0-9+/=]+$"
)
TILE = 96  # pixels per 8x8 image in a preview


def _shorten(name: str, most: int) -> str:
    return name if len(name) <= most else name[: most - 1] + "…"


# Added to the names of presets the integration brings (not the LaMetric app's)
NOT_LAMETRIC = " (extra)"
LAMETRIC = " (LaMetric)"


def setting_label(field: EffectField) -> str:
    """A setting's label saying what its presets set: colours or icons.

    "Gradient" -> "Gradient color", "GIFs" -> "GIFs icon"; "Background
    colors" and "Clock face icon" say so already.
    """
    label = field.label
    word = "icon" if field.kind in (KIND_CLOCK_ICON, KIND_GIF_LIST) else "color"
    return label if word in label.lower() else f"{label} {word}"


def preset_name(setting: str, collection: str | None = None) -> str:
    """Name of a preset dropdown, the source always last.

    "Colors preset: countries (extra)"; without a collection the
    LaMetric app's own: "Gradient preset (LaMetric)".
    """
    if collection is None:
        return f"{setting} preset{LAMETRIC}"
    return f"{setting} preset: {collection}{NOT_LAMETRIC}"


def view_name(name: str, view: str) -> str:
    """Name of a picture: the view before the source.

    "Colors preset: countries overview (extra)", "Style preview".
    """
    for source in (NOT_LAMETRIC, LAMETRIC):
        if name.endswith(source):
            return f"{name.removesuffix(source)} {view}{source}"
    return f"{name} {view}"


def pixel_art_svg(
    images: list[tuple[str, str]],
    *,
    labels: bool,
    pixelated: bool = True,
    selected: str | None = None,
    per_row: int = 5,
    label_max: int = 15,
    caption: str | None = None,
) -> str | None:
    """Preview of 8x8 GIFs/PNGs (or style pictures) in a grid.

    ``caption``: a line of explanation below the grid.

    ``images`` are ``(name, data URI)``; several are laid out in rows of up
    to ``per_row``, with their names below when ``labels``. 8x8 images are
    scaled up with sharp pixels (``pixelated``); animated GIFs keep playing
    (browsers animate images inside a picture). The ``selected`` one gets a
    frame.
    """
    images = [(n, uri) for n, uri in images if _DATA_IMAGE.match(uri)]
    if not images:
        return None
    columns = min(len(images), per_row)
    rows = -(-len(images) // columns)
    gap, label = 12, (22 if labels else 0)
    width = columns * TILE + (columns + 1) * gap
    height = rows * (TILE + label) + (rows + 1) * gap
    left = gap
    if columns == 1 and labels:  # room for a long name below one picture
        wide = round(max(len(n) for n, _ in images[:1]) * 7) + 2 * gap
        left += max(0, wide - width) // 2
        width = max(width, wide)
    parts = []
    for index, (name, uri) in enumerate(images):
        x = left + (index % columns) * (TILE + gap)
        y = gap + (index // columns) * (TILE + label + gap)
        rendering = ' style="image-rendering:pixelated"' if pixelated else ""
        parts.append(
            f'<rect x="{x}" y="{y}" width="{TILE}" height="{TILE}" fill="#000"/>'
            f'<image x="{x}" y="{y}" width="{TILE}" height="{TILE}" '
            f'href={quoteattr(uri)} preserveAspectRatio="xMidYMid meet"'
            f"{rendering}/>"
        )
        chosen = selected is not None and name == selected
        if chosen:
            parts.append(
                f'<rect x="{x - 4}" y="{y - 4}" width="{TILE + 8}" '
                f'height="{TILE + 8}" fill="none" stroke="#4a8fe7" '
                'stroke-width="4" rx="4"/>'
            )
        if labels:
            parts.append(
                f'<text x="{x + TILE / 2}" y="{y + TILE + 16}" '
                f'fill="{"#4a8fe7" if chosen else "#9aa0a6"}" font-size="12" '
                f'font-weight="{"bold" if chosen else "normal"}" '
                'font-family="sans-serif" text-anchor="middle">'
                f"{escape(_shorten(name, label_max))}</text>"
            )
    if caption:
        parts.append(
            f'<text x="{gap}" y="{height + 6}" fill="#9aa0a6" font-size="13" '
            f'font-family="sans-serif">{escape(caption)}</text>'
        )
        width = max(width, round(len(caption) * 7.2) + 2 * gap)
        height += 22
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
        f'height="{height}" viewBox="0 0 {width} {height}">' + "".join(parts) + "</svg>"
    )


def sectioned_svg(
    sections: list[tuple[str | None, list[tuple[str, str]]]],
    *,
    selected: str | None = None,
    per_row: int = 8,
    label_max: int = 15,
) -> str | None:
    """Pictures in sections, each with its title above (a grid per section)."""
    parts: list[str] = []
    width, top = 0, 0
    for title, pictures in sections:
        grid = pixel_art_svg(
            pictures,
            labels=True,
            pixelated=False,
            selected=selected,
            per_row=per_row,
            label_max=label_max,
        )
        if grid is None:
            continue
        size = re.search(r'width="(\d+)" height="(\d+)"', grid)
        assert size is not None
        grid_w, grid_h = int(size.group(1)), int(size.group(2))
        if title:
            parts.append(
                f'<text x="12" y="{top + 24}" fill="#9aa0a6" font-size="16" '
                f'font-weight="bold" font-family="sans-serif">{escape(title)}</text>'
            )
            top += 30
        parts.append(grid.replace("<svg ", f'<svg x="0" y="{top}" ', 1))
        top += grid_h
        width = max(width, grid_w)
    if not parts:
        return None
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{top}" '
        f'viewBox="0 0 {width} {top}">' + "".join(parts) + "</svg>"
    )


class _PixelArtPreview(LaMetricEffectEntity, ImageEntity):
    """Picture of the 8x8 images an effect shows (GIFs, clock face icon)."""

    _attr_entity_category = None
    _attr_content_type = "image/svg+xml"

    def __init__(self, hass: HomeAssistant, *args: Any, **kwargs: Any) -> None:
        """Bind to the image setting."""
        LaMetricEffectEntity.__init__(self, *args, **kwargs)
        ImageEntity.__init__(self, hass)
        self._picture: str | None = None
        self._update_picture()

    def _images(self) -> list[tuple[str, str]]:
        raise NotImplementedError

    def _svg(self) -> str | None:
        return pixel_art_svg(self._images(), labels=False)

    def _update_picture(self) -> None:
        picture = self._svg() if self._settings is not None else None
        if picture != self._picture:
            self._picture = picture
            self._attr_image_last_updated = dt_util.utcnow()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._update_picture()
        super()._handle_coordinator_update()

    @property
    def available(self) -> bool:
        """While there is something to show."""
        return super().available and self._picture is not None

    async def async_image(self) -> bytes | None:
        """The picture (SVG)."""
        return None if self._picture is None else self._picture.encode()


class EffectClockIconPreview(_PixelArtPreview):
    """The custom clock face's icon, scaled up."""

    _attr_icon = "mdi:clock-star-four-points"

    def _images(self) -> list[tuple[str, str]]:
        value = self._value()
        if not isinstance(value, dict) or not value.get("icon"):
            return []
        return [(str(value.get("name") or ""), str(value["icon"]))]


class EffectGifPreview(_PixelArtPreview):
    """All GIFs of the effect in their order, with their names."""

    _attr_icon = "mdi:file-gif-box"

    def _images(self) -> list[tuple[str, str]]:
        value = self._value()
        gifs = (
            [g for g in value if isinstance(g, dict)] if isinstance(value, list) else []
        )
        return [
            (str(g.get("name") or f"GIF {i + 1}"), str(g.get("icon") or ""))
            for i, g in enumerate(gifs)
        ]

    def _svg(self) -> str | None:
        return pixel_art_svg(self._images(), labels=True)


class EffectStyleOverview(LaMetricEffectEntity, ImageEntity):
    """All styles the SKY offers in a grid; the chosen one is framed."""

    _attr_icon = "mdi:texture-box"
    _attr_entity_category = None
    _attr_content_type = "image/svg+xml"

    def __init__(self, hass: HomeAssistant, *args: Any, **kwargs: Any) -> None:
        """Bind to the style setting."""
        LaMetricEffectEntity.__init__(self, *args, **kwargs)
        ImageEntity.__init__(self, hass)
        self._shown: tuple[str | None, tuple[str, ...]] | None = None
        self._update_shown()

    def _chosen(self) -> str | None:
        mask = self._value()
        if not isinstance(mask, dict) or str(mask.get("id")) == NO_MASK["id"]:
            return None
        return str(mask.get("name") or "") or None

    def _styles(self) -> list[dict[str, Any]]:
        return [m for m in self.coordinator.masks if m.get("name") and m.get("image")]

    def _update_shown(self) -> None:
        shown = (self._chosen(), tuple(str(m["name"]) for m in self._styles()))
        if shown != self._shown:
            self._shown = shown
            self._attr_image_last_updated = dt_util.utcnow()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._update_shown()
        super()._handle_coordinator_update()

    @property
    def available(self) -> bool:
        """Once the SKY's styles were read."""
        return super().available and bool(self._styles())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """The style in use and all styles."""
        return {
            "style": self._chosen() or NO_STYLE,
            "styles": [str(m["name"]) for m in self._styles()],
        }

    async def async_image(self) -> bytes | None:
        """The styles' pictures from the SKY (each read once), in a grid,
        numbered like the dropdown."""
        labels = app_list_labels(self.coordinator.masks)
        pictures: list[tuple[str, str]] = []
        for mask in self._styles():
            data = await self.coordinator.async_picture(str(mask["image"]))
            if not data:
                continue
            kind = "svg+xml" if str(mask["image"]).lower().endswith(".svg") else "png"
            encoded = base64.b64encode(data).decode()
            name = str(mask["name"])
            pictures.append(
                (labels.get(name, name), f"data:image/{kind};base64,{encoded}")
            )
        chosen = self._chosen()
        svg = pixel_art_svg(
            pictures,
            labels=True,
            pixelated=False,
            selected=labels.get(chosen, chosen) if chosen else None,
            per_row=6,
            label_max=16,  # long names shortened, the number kept
        )
        return None if svg is None else svg.encode()


def displayed_images(parent: LaMetricCoordinator) -> list[tuple[str, str]] | None:
    """GIFs/PNGs of the effect on screen: its GIF list or clock face icon.

    ``None`` when unknown (sACN, or an effect without a settings device).
    The SKY does not report which of several GIFs is showing at the moment.
    """
    settings_coordinator = parent.app_settings
    if settings_coordinator is None or parent.dmx_active or parent.streaming:
        return None
    ref = parent.visible_ref()
    if ref is None:
        return []
    settings = (settings_coordinator.data or {}).get(ref)
    meta = settings_coordinator.metadata_for(ref)
    if settings is None or meta is None:
        return None
    images: list[tuple[str, str]] = []
    for field in meta.fields:
        if not field.available_in(settings):
            continue
        value = get_path(settings, field.key)
        if field.kind == KIND_GIF_LIST and isinstance(value, list):
            images += [
                (str(g.get("name") or f"GIF {i + 1}"), str(g.get("icon") or ""))
                for i, g in enumerate(value)
                if isinstance(g, dict)
            ]
        elif field.kind == KIND_CLOCK_ICON and isinstance(value, dict):
            if value.get("icon"):
                images.append((str(value.get("name") or ""), str(value["icon"])))
    return [(n, uri) for n, uri in images if _DATA_IMAGE.match(uri)]


class _DisplayedImagesEntity(CoordinatorEntity[LaMetricCoordinator]):
    """On the SKY device: follows the effect on screen and its settings."""

    _attr_has_entity_name = True

    def __init__(self, parent: LaMetricCoordinator, key: str, name: str) -> None:
        super().__init__(parent)
        serial = parent.data.serial_number
        self._attr_unique_id = f"{serial}-{key}"
        self._attr_name = name
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, serial)})

    async def async_added_to_hass(self) -> None:
        """Also follow the effect settings (GIFs added or changed)."""
        await super().async_added_to_hass()
        if self.coordinator.app_settings is not None:
            self.async_on_remove(
                self.coordinator.app_settings.async_add_listener(
                    self._handle_coordinator_update
                )
            )


class SkyDisplayedImages(_DisplayedImagesEntity, SensorEntity):
    """Name of the GIF/PNG on screen (several: how many, names as details)."""

    _attr_icon = "mdi:file-gif-box"

    def __init__(self, parent: LaMetricCoordinator) -> None:
        super().__init__(
            parent,
            "displayed_gif",
            "Displayed GIF (more info → Details)",
        )

    @property
    def native_value(self) -> str | None:
        """The GIF's name, "N GIFs", or "None"."""
        images = displayed_images(self.coordinator)
        if images is None:
            return None
        if not images:
            return "None"
        if len(images) == 1:
            return images[0][0] or "GIF"
        return f"{len(images)} GIFs"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Names of all GIFs of the effect on screen, in order."""
        images = displayed_images(self.coordinator) or []
        return {"gifs": [name for name, _ in images]}


class SkyDisplayedImagesPreview(_DisplayedImagesEntity, ImageEntity):
    """Picture of the GIF(s)/PNG of the effect on screen."""

    _attr_icon = "mdi:file-gif-box"
    _attr_content_type = "image/svg+xml"

    def __init__(self, hass: HomeAssistant, parent: LaMetricCoordinator) -> None:
        _DisplayedImagesEntity.__init__(
            self, parent, "displayed_gif_preview", "Displayed GIF preview"
        )
        ImageEntity.__init__(self, hass)
        self._picture: str | None = None
        self._update_picture()

    def _update_picture(self) -> None:
        images = displayed_images(self.coordinator) or []
        picture = pixel_art_svg(images, labels=len(images) > 1)
        if picture != self._picture:
            self._picture = picture
            self._attr_image_last_updated = dt_util.utcnow()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._update_picture()
        super()._handle_coordinator_update()

    @property
    def available(self) -> bool:
        """While the effect on screen shows GIFs/PNGs."""
        return super().available and self._picture is not None

    async def async_image(self) -> bytes | None:
        """The picture (SVG)."""
        return None if self._picture is None else self._picture.encode()


class EffectColorSlot(LaMetricEffectEntity, LightEntity):
    """One colour of an effect with a fixed number of colours."""

    _attr_supported_color_modes = {ColorMode.RGB}
    _attr_color_mode = ColorMode.RGB

    def __init__(self, *args: Any, index: int, **kwargs: Any) -> None:
        """Bind to the colour at ``index`` of the list."""
        super().__init__(*args, **kwargs)
        self._index = index

    def _colors(self) -> list[str]:
        value = self._value()
        return list(value) if isinstance(value, list) else []

    @property
    def available(self) -> bool:
        """Only while the slot exists."""
        return super().available and len(self._colors()) > self._index

    @property
    def is_on(self) -> bool:
        """Colour slots are always 'on'; switching off is not supported."""
        return True

    @property
    def rgb_color(self) -> tuple[int, int, int] | None:
        """Current colour of the slot."""
        colors = self._colors()
        return hex_to_rgb(colors[self._index]) if len(colors) > self._index else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Set the slot's colour."""
        if ATTR_RGB_COLOR not in kwargs:
            return
        colors = self._colors()
        if len(colors) <= self._index:
            raise ServiceValidationError("This colour does not exist on the device")
        colors[self._index] = rgb_to_hex(kwargs[ATTR_RGB_COLOR])
        await self._async_set({self._field.key: colors})

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Not supported for a colour setting."""


class _KeptSlots(LaMetricEffectEntity):
    """Slots that keep their place when one is switched off.

    The SKY stores a plain list, so a colour switched off is taken out of
    it. Home Assistant remembers which slot it was (and its colour), so the
    other colours stay in their slots and the colour comes back to the same
    place when the slot is switched on again (kept across restarts).
    """

    _index: int

    def _off(self) -> dict[int, Any]:
        """Slots of this setting that are switched off, with their colours."""
        return {
            slot: value
            for (ref, key, slot), value in self.coordinator.switched_off_colors.items()
            if ref == self._ref and key == self._field.key
        }

    def _place(self, off: dict[int, Any]) -> int:
        """Index in the SKY's list for this slot (slots switched off skipped)."""
        return self._index - sum(1 for slot in off if slot < self._index)

    def _forget(self) -> None:
        self.coordinator.forget_switched_off((self._ref, self._field.key, self._index))

    def _remember(self, color: str) -> None:
        self.coordinator.remember_switched_off(
            (self._ref, self._field.key, self._index), color
        )


class EffectListColorSlot(_KeptSlots, LightEntity):
    """One slot of a colour list that can grow and shrink.

    On = the slot holds a colour. Turning a slot off takes its colour out
    (within the effect's minimum); the other colours keep their slots.
    Turning it on brings the colour back to its place; an empty slot adds a
    colour at the end (within the maximum).
    """

    _attr_supported_color_modes = {ColorMode.RGB}
    _attr_color_mode = ColorMode.RGB

    def __init__(self, *args: Any, index: int, **kwargs: Any) -> None:
        """Bind to slot ``index`` (0-based) of the list."""
        super().__init__(*args, **kwargs)
        self._index = index

    def _colors(self) -> list[str]:
        value = self._value()
        return list(value) if isinstance(value, list) else []

    @property
    def is_on(self) -> bool:
        """Whether this slot holds a colour."""
        off = self._off()
        return self._index not in off and self._place(off) < len(self._colors())

    @property
    def rgb_color(self) -> tuple[int, int, int] | None:
        """Colour of the slot (None while off or empty)."""
        if not self.is_on:
            return None
        return hex_to_rgb(self._colors()[self._place(self._off())])

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Change the colour, bring a switched-off colour back, or add one."""
        await self.coordinator.async_request_refresh()
        colors = self._colors()
        rgb = kwargs.get(ATTR_RGB_COLOR)
        off = self._off()
        if self._index not in off and self._place(off) < len(colors):
            if rgb is None:
                return
            colors[self._place(off)] = rgb_to_hex(rgb)
            await self._async_set({self._field.key: colors})
            return
        if len(colors) >= self._field.max_colors:
            raise ServiceValidationError(
                f"This app / effect takes at most {self._field.max_colors} colours"
            )
        if self._index in off:  # back to its place
            color = rgb_to_hex(rgb) if rgb is not None else str(off.pop(self._index))
            colors.insert(min(self._place(off), len(colors)), color)
        else:
            colors.append(rgb_to_hex(rgb) if rgb is not None else "#ffffff")
        await self._async_set({self._field.key: colors})
        self._forget()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Take the slot's colour out; the other colours keep their slots."""
        await self.coordinator.async_request_refresh()
        colors = self._colors()
        off = self._off()
        if self._index in off or self._place(off) >= len(colors):
            return
        if len(colors) <= self._field.min_colors:
            raise ServiceValidationError(
                f"This app / effect needs at least {self._field.min_colors} colour(s)"
            )
        color = colors.pop(self._place(off))
        await self._async_set({self._field.key: colors})
        self._remember(color)


def _slot_name(label: str, index: int) -> str:
    """A colour of a setting, named after it so it sorts with it and its
    presets: 'Colors' -> 'Colors - color 3', 'Background gradient' ->
    'Background gradient color 3'."""
    return f"{_with_color(label)} {index + 1}"


def _with_color(label: str) -> str:
    """'Gradient' -> 'Gradient - color', 'Colors' -> 'Colors - color' (the
    dash separates the setting from the colour)."""
    return f"{label} - color"


def colour_name(field: EffectField) -> str:
    """A single colour setting: 'Time color'; 'Background' -> 'Background -
    color'."""
    label = field.label
    return label if "color" in label.lower() else f"{label} - color"


class EffectHexColor(LaMetricEffectEntity, LightEntity):
    """Single colour stored as "#rrggbb" (always 'on')."""

    _attr_supported_color_modes = {ColorMode.RGB}
    _attr_color_mode = ColorMode.RGB

    @property
    def is_on(self) -> bool:
        """Colour settings are always 'on'."""
        return True

    @property
    def rgb_color(self) -> tuple[int, int, int] | None:
        """Current colour."""
        value = self._value()
        return hex_to_rgb(value) if isinstance(value, str) and value else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Set the colour."""
        if ATTR_RGB_COLOR in kwargs:
            await self._async_set({self._field.key: rgb_to_hex(kwargs[ATTR_RGB_COLOR])})

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Not supported for a colour setting."""


class EffectHsvColor(LaMetricEffectEntity, LightEntity):
    """Single colour stored as hue (0-360), saturation and value (0-255)."""

    _attr_supported_color_modes = {ColorMode.HS}
    _attr_color_mode = ColorMode.HS

    @property
    def is_on(self) -> bool:
        """Off when the colour value (brightness) is 0."""
        try:
            return int(self._value(self._field.keys[2])) > 0
        except TypeError, ValueError:
            return False

    @property
    def hs_color(self) -> tuple[float, float] | None:
        """Hue in degrees, saturation in percent."""
        try:
            hue = float(self._value(self._field.keys[0]))
            sat = float(self._value(self._field.keys[1])) / 255 * 100
        except TypeError, ValueError:
            return None
        return hue, sat

    @property
    def brightness(self) -> int | None:
        """Colour value 0-255."""
        try:
            return int(self._value(self._field.keys[2]))
        except TypeError, ValueError:
            return None

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Set hue/saturation and/or value."""
        h_key, s_key, v_key = self._field.keys
        changes: dict[str, Any] = {}
        if ATTR_HS_COLOR in kwargs:
            hue, sat = kwargs[ATTR_HS_COLOR]
            changes[h_key] = round(hue) % 360
            changes[s_key] = round(sat / 100 * 255)
        if ATTR_BRIGHTNESS in kwargs:
            changes[v_key] = int(kwargs[ATTR_BRIGHTNESS])
        elif not self.is_on:  # back to the brightness it had
            key = (self._ref, v_key, 0)
            changes[v_key] = int(self.coordinator.switched_off_colors.get(key, 255))
        if changes:
            await self._async_set(changes)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Set the colour value to 0 (its brightness is kept for turning on)."""
        v_key = self._field.keys[2]
        if self.is_on and self.brightness:
            self.coordinator.remember_switched_off(
                (self._ref, v_key, 0), self.brightness
            )
        await self._async_set({v_key: 0})


class EffectColorList(LaMetricEffectEntity, TextEntity):
    """Colour list that can grow and shrink: "#ff0000, #00ff00"."""

    _attr_native_max = 255
    _attr_pattern = COLOR_LIST_PATTERN
    _attr_icon = "mdi:palette"
    _details_hint = "more info → Details"

    def _colors(self) -> list[str]:
        value = self._value()
        return list(value) if isinstance(value, list) else []

    @property
    def native_value(self) -> str | None:
        """Comma-separated colours."""
        return ", ".join(c.lower() for c in self._colors())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Limits of this effect's colour list."""
        return {
            "min_colors": self._field.min_colors,
            "max_colors": self._field.max_colors,
            "count": len(self._colors()),
        }

    def _check_count(self, colors: list[str]) -> None:
        if not self._field.min_colors <= len(colors) <= self._field.max_colors:
            raise ServiceValidationError(
                f"This app / effect takes {self._field.min_colors}-"
                f"{self._field.max_colors} colours, got {len(colors)}"
            )

    async def async_set_value(self, value: str) -> None:
        """Replace the whole list (also reorders)."""
        colors = parse_color_list(value)
        if colors is None:
            raise ServiceValidationError(
                'Use hex colours separated by commas, e.g. "#ff0000, #00ff00"'
            )
        self._check_count(colors)
        await self._async_set({self._field.key: colors})

    async def async_add_color(self, rgb_color: list[int]) -> None:
        """Append a colour (service lametric_local_extended.add_color)."""
        await self.coordinator.async_request_refresh()
        colors = [*self._colors(), rgb_to_hex(rgb_color)]
        self._check_count(colors)
        await self._async_set({self._field.key: colors})

    async def async_remove_color(
        self, color: str | None = None, position: int | None = None
    ) -> None:
        """Remove a colour by hex value or 1-based position."""
        await self.coordinator.async_request_refresh()
        colors = self._colors()
        if color:
            wanted = color.strip().lower()
            if wanted not in colors:
                raise ServiceValidationError(f"{color} is not in the colour list")
            colors.remove(wanted)
        elif position is not None and 1 <= position <= len(colors):
            colors.pop(position - 1)
        else:
            raise ServiceValidationError("Give a colour or a valid position")
        self._check_count(colors)
        await self._async_set({self._field.key: colors})


class EffectGradientSlot(_KeptSlots, LightEntity):
    """One colour (stop) of a gradient.

    On = the stop is used. Turning a slot off removes its stop, turning it
    on brings it back to its place (an empty slot adds a colour at the end);
    the stops are then spread evenly again and the other colours keep their
    slots. Changing a colour keeps its position. At least two stops are kept.
    """

    _attr_supported_color_modes = {ColorMode.RGB}
    _attr_color_mode = ColorMode.RGB

    def __init__(self, *args: Any, index: int, **kwargs: Any) -> None:
        """Bind to stop ``index`` (0-based, in position order)."""
        super().__init__(*args, **kwargs)
        self._index = index
        # slots 11-19 start disabled (enable them when needed)
        self._attr_entity_registry_enabled_default = index < 10

    def _stops(self) -> list[dict[str, Any]]:
        value = self._value()
        stops = value.get("values") if isinstance(value, dict) else None
        if not isinstance(stops, list):
            return []
        return sorted(
            (s for s in stops if isinstance(s, dict) and s.get("color")),
            key=lambda s: float(s.get("position") or 0),
        )

    @property
    def is_on(self) -> bool:
        """Whether this stop is used."""
        off = self._off()
        return self._index not in off and self._place(off) < len(self._stops())

    @property
    def rgb_color(self) -> tuple[int, int, int] | None:
        """Colour of the stop (None while unused)."""
        if not self.is_on:
            return None
        return hex_to_rgb(self._stops()[self._place(self._off())]["color"])

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Position of the stop in the gradient."""
        if not self.is_on:
            return {}
        stop = self._stops()[self._place(self._off())]
        return {"position": f"{round(float(stop['position']) * 100)}%"}

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Change the colour, bring a removed stop back, or add a stop."""
        await self.coordinator.async_request_refresh()
        stops = self._stops()
        rgb = kwargs.get(ATTR_RGB_COLOR)
        off = self._off()
        place = self._place(off)
        if self._index not in off and place < len(stops):
            if rgb is None:
                return
            stops[place] = {**stops[place], "color": rgb_to_hex(rgb)}
            await self._async_set({self._field.key: make_gradient(stops)})
            return
        if len(stops) >= MAX_GRADIENT_STOPS:
            raise ServiceValidationError(
                f"A gradient has at most {MAX_GRADIENT_STOPS} colours"
            )
        colors = [s["color"] for s in stops]
        if self._index in off:  # back to its place
            new = rgb_to_hex(rgb) if rgb is not None else str(off.pop(self._index))
            colors.insert(min(self._place(off), len(colors)), new)
        else:
            new = rgb_to_hex(rgb) if rgb is not None else "#ffffff"
            colors.append(new)
        if len(colors) < 2:
            colors.append(new)
        await self._async_set({self._field.key: spread_evenly(colors)})
        self._forget()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Remove the stop; the remaining stops are spread evenly."""
        await self.coordinator.async_request_refresh()
        stops = self._stops()
        off = self._off()
        place = self._place(off)
        if self._index in off or place >= len(stops):
            return
        if len(stops) <= 2:
            raise ServiceValidationError("A gradient needs at least 2 colours")
        colors = [s["color"] for i, s in enumerate(stops) if i != place]
        await self._async_set({self._field.key: spread_evenly(colors)})
        self._remember(stops[place]["color"])


class EffectGradient(LaMetricEffectEntity, TextEntity):
    """Gradient: "#ff0000 0%, #ffff00 50%, #0000ff 100%"."""

    _attr_native_max = 255
    _attr_pattern = GRADIENT_PATTERN
    _attr_icon = "mdi:gradient-horizontal"

    @property
    def native_value(self) -> str | None:
        """Gradient stops as text."""
        value = self._value()
        return format_gradient(value) if isinstance(value, dict) else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Name of the preset the gradient came from."""
        value = self._value()
        return {"preset": value.get("name")} if isinstance(value, dict) else {}

    async def async_set_value(self, value: str) -> None:
        """Write a new gradient."""
        palette = parse_gradient(value)
        if palette is None:
            raise ServiceValidationError(
                'Use at least two stops like "#ff0000 0%, #0000ff 100%"'
            )
        await self._async_set({self._field.key: palette})


def preset_fields(field: EffectField) -> bool:
    """Settings that get colour presets: gradients and lists of 2+ colours."""
    return field.kind == KIND_GRADIENT or (
        field.kind == KIND_COLOR_LIST and field.max_colors > 1
    )


def preset_limits(field: EffectField) -> tuple[int, int]:
    """How many colours a preset gives the setting (least, most)."""
    if field.kind == KIND_GRADIENT:
        return 2, MAX_PRESET_COLORS
    return field.min_colors, field.max_colors


def country_names(field: EffectField) -> list[str]:
    """Flags with no more colours than the setting takes (all from six)."""
    most = preset_limits(field)[1]
    return [n for n, colors in COUNTRY_PRESETS.items() if len(colors) <= most]


class _PresetLogic(LaMetricEffectEntity):
    """Which preset a colour setting shows, and how a preset is written."""

    _table: dict[str, tuple[str, ...]] = COLOR_PRESETS
    _bands = False  # gradient: colours as bands instead of spread evenly

    def use_presets(self, table: dict[str, tuple[str, ...]]) -> None:
        """Offer these presets (a themed dropdown)."""
        self._table = table

    def _limits(self) -> tuple[int, int]:
        """How many colours a preset sets: as many as the slots the page shows
        right now for colours it shows one by one (Patchwork Quilts: two or
        three, after the pattern)."""
        shown = self._shown_slots()
        if shown:
            return shown, shown
        return preset_limits(self._field)

    def _shown_slots(self) -> int | None:
        """Colour slots the page shows right now (None: a plain setting)."""
        known = LIVE_COLOR_LISTS.get(self._package)
        if known is None or known[0] != self._field.key:
            return None
        meta = self.coordinator.metadata_for(self._ref)
        states = self.coordinator.live_states.get(self._ref, {})
        return sum(
            1
            for f in (meta.fields if meta else ())
            if f.kind == KIND_LIVE_COLOR
            and f.key == self._field.key
            and f.locator in states
        )

    def _names(self) -> list[str]:
        """The presets this setting offers: a colour list only those with no
        more colours than it takes (Ray Dance: two)."""
        if self._field.kind == KIND_GRADIENT:
            return [n for n in self._table if n not in GRADIENT_LEFT_OUT]
        most = self._limits()[1]
        return [n for n, colors in self._table.items() if len(colors) <= most]

    def _colors(self, name: str) -> list[str]:
        colors = fit_colors(self._table[name], *self._limits())
        if self._shown_slots():  # every stored slot, so none is lost
            colors = fit_colors(colors, self._field.max_colors, self._field.max_colors)
        return colors

    def _stops(self, name: str) -> list[dict[str, Any]]:
        colors = self._colors(name)
        return banded(colors) if self._bands else evenly(colors)

    @staticmethod
    def _key(stops: Any) -> list[tuple[str, float]] | None:
        if not isinstance(stops, list):
            return None
        try:
            return [
                (str(s["color"]).lower(), round(float(s["position"]), 3)) for s in stops
            ]
        except KeyError, TypeError, ValueError:
            return None

    def _current_colors(self) -> list[str] | None:
        """The setting's colours (a gradient's stop colours)."""
        value = self._value()
        if self._field.kind != KIND_GRADIENT:
            return [str(c).lower() for c in value] if isinstance(value, list) else None
        key = self._key(value.get("values")) if isinstance(value, dict) else None
        return None if key is None else [c for c, _ in key]

    def _current_preset(self) -> str | None:
        """The preset the colours match, 'Custom' otherwise."""
        value = self._value()
        if self._field.kind != KIND_GRADIENT:
            if not isinstance(value, list):
                return None
            colors = [str(c) for c in value]
            if shown := self._shown_slots():  # only the colours shown count
                colors = colors[:shown]
            return preset_for(colors, *self._limits(), self._names(), self._table)
        if not isinstance(value, dict):
            return None
        current = self._key(value.get("values"))
        return next(
            (n for n in self._names() if self._key(self._stops(n)) == current),
            PRESET_CUSTOM,
        )


class _CountryLogic(_PresetLogic):
    """Country flag colours; a gradient shows them as bands."""

    _table = COUNTRY_PRESETS
    _bands = True

    def _names(self) -> list[str]:
        """Flags with no more colours than the setting takes (right now)."""
        most = self._limits()[1]
        return [n for n in country_names(self._field) if len(self._table[n]) <= most]


class EffectColorPreset(_PresetLogic, SelectEntity):
    """Common colour palettes ("Classic rainbow", "Fire", ...) for a colour
    list or a gradient; a gradient gets the colours spread evenly."""

    _attr_icon = "mdi:palette-swatch-variant"

    @property
    def options(self) -> list[str]:
        """The presets plus 'Custom' for colours set otherwise."""
        return [*self._names(), PRESET_CUSTOM]

    @property
    def current_option(self) -> str | None:
        """The preset the colours match, 'Custom' otherwise."""
        return self._current_preset()

    async def async_select_option(self, option: str) -> None:
        """Set the preset's colours."""
        if option == PRESET_CUSTOM:
            if self.current_option == PRESET_CUSTOM:
                return
            raise ServiceValidationError(
                "Change the colours themselves to get custom colours"
            )
        if option not in self._names():
            raise ServiceValidationError(f"Unknown colour preset {option}")
        for key in list(self.coordinator.switched_off_colors):
            if key[0] == self._ref and key[1] == self._field.key:
                self.coordinator.forget_switched_off(key)
        value: Any = (
            make_gradient(self._stops(option))
            if self._field.kind == KIND_GRADIENT
            else self._colors(option)
        )
        await self._async_set({self._field.key: value})


class EffectCountryPreset(_CountryLogic, EffectColorPreset):
    """Country flag colours (the flags whose colours all fit); a gradient shows
    them as bands."""

    _attr_icon = "mdi:flag-variant-outline"


def flags_svg(
    flags: list[tuple[str, list[str]]],
    *,
    selected: str | None = None,
    per_row: int = 8,
    width: int = 96,
) -> str | None:
    """Flags as colour bands (top to bottom) with their names below.

    A preview of the colours a country preset sets, not the flags' designs;
    the ``selected`` one is framed.
    """
    if not flags:
        return None
    height = width * 2 // 3
    columns = min(len(flags), per_row)
    rows = -(-len(flags) // columns)
    gap, label = 14, 30
    total_w = columns * width + (columns + 1) * gap
    total_h = rows * (height + label) + (rows + 1) * gap
    parts: list[str] = []
    for index, (name, colors) in enumerate(flags):
        x = gap + (index % columns) * (width + gap)
        y = gap + (index // columns) * (height + label + gap)
        band = height / max(len(colors), 1)
        parts.extend(
            f'<rect x="{x}" y="{y + i * band:.2f}" width="{width}" '
            f'height="{band + 0.5:.2f}" fill="{color}"/>'
            for i, color in enumerate(colors)
        )
        chosen = name == selected
        parts.append(
            f'<rect x="{x}" y="{y}" width="{width}" height="{height}" fill="none" '
            f'stroke="{"#4a8fe7" if chosen else "#9aa0a6"}" '
            f'stroke-width="{4 if chosen else 1}"/>'
        )
        country = escape(name.partition(" (")[0])
        weight = ' font-weight="bold"' if chosen else ""
        parts.append(
            f'<text x="{x + width / 2}" y="{y + height + 18}" font-size="11" '
            f'text-anchor="middle" fill="{"#4a8fe7" if chosen else "#9aa0a6"}"'
            f'{weight} font-family="sans-serif">{country}</text>'
        )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{total_w}" '
        f'height="{total_h}" viewBox="0 0 {total_w} {total_h}">'
        + "".join(parts)
        + "</svg>"
    )


def palettes_svg(
    presets: list[tuple[str, list[str]]],
    *,
    selected: str | None = None,
    gradient: bool = False,
    positions: dict[str, list[float]] | None = None,
) -> str | None:
    """Presets as rows of colour swatches (a gradient: a bar), name beside.

    The colours are those the setting gets; the ``selected`` one is framed.
    ``positions`` gives a gradient's stop positions (0-1) where they are not
    evenly spread (the LaMetric app's gradients).
    """
    if not presets:
        return None
    swatch, gap, row, bar = 22, 3, 32, 240
    text_x = 12 + bar + 14
    width, height = text_x + 520, 12 + len(presets) * row
    parts: list[str] = []
    defs: list[str] = []
    for index, (name, colors) in enumerate(presets):
        y = 8 + index * row
        chosen = name == selected
        if gradient:
            last = max(len(colors) - 1, 1)
            at = (positions or {}).get(name) or [i / last for i in range(len(colors))]
            stops = "".join(
                f'<stop offset="{float(p):.4f}" stop-color="{c}"/>'
                for p, c in zip(at, colors, strict=False)
            )
            defs.append(f'<linearGradient id="g{index}">{stops}</linearGradient>')
            parts.append(
                f'<rect x="12" y="{y}" width="{bar}" height="{swatch}" rx="3" '
                f'fill="url(#g{index})"/>'
            )
        else:
            parts.extend(
                f'<rect x="{12 + i * (swatch + gap)}" y="{y}" width="{swatch}" '
                f'height="{swatch}" rx="3" fill="{color}"/>'
                for i, color in enumerate(colors)
            )
        if chosen:
            parts.append(
                f'<rect x="6" y="{y - 4}" width="{width - 12}" height="{swatch + 8}" '
                'rx="5" fill="none" stroke="#4a8fe7" stroke-width="3"/>'
            )
        weight = ' font-weight="bold"' if chosen else ""
        parts.append(
            f'<text x="{text_x}" y="{y + 16}" font-size="13" font-family="sans-serif" '
            f'fill="{"#4a8fe7" if chosen else "#9aa0a6"}"{weight}>{escape(name)}</text>'
        )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}"><defs>{"".join(defs)}</defs>'
        + "".join(parts)
        + "</svg>"
    )


class _PresetPicture(_PresetLogic, ImageEntity):
    """Picture of a preset dropdown, updated with the setting's colours.

    Enabled together with its dropdown (see ``_preset_pictures``).
    """

    _attr_icon = "mdi:palette-swatch-variant"
    _attr_entity_category = None
    _attr_content_type = "image/svg+xml"

    def __init__(self, hass: HomeAssistant, *args: Any, **kwargs: Any) -> None:
        """Bind to the colour setting."""
        LaMetricEffectEntity.__init__(self, *args, **kwargs)
        ImageEntity.__init__(self, hass)
        self._shown: Any = None
        self._update_shown()

    def _what(self) -> Any:
        """What the picture depends on."""
        raise NotImplementedError

    def _svg(self) -> str | None:
        raise NotImplementedError

    def _update_shown(self) -> None:
        # also redrawn when the presets that fit change (Patchwork pattern)
        shown = (
            (self._what(), self._shown_slots()) if self._settings is not None else None
        )
        if shown != self._shown:
            self._shown = shown
            self._attr_image_last_updated = dt_util.utcnow()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._update_shown()
        super()._handle_coordinator_update()

    async def async_image(self) -> bytes | None:
        """The picture (SVG)."""
        svg = self._svg()
        return None if svg is None else svg.encode()


class EffectPresetOverview(_PresetPicture):
    """All presets of a dropdown as colour swatches; the chosen one framed."""

    def _what(self) -> Any:
        return self._current_preset()

    def _svg(self) -> str | None:
        return palettes_svg(
            [(n, self._colors(n)) for n in self._names()],
            selected=self._current_preset(),
            gradient=self._field.kind == KIND_GRADIENT,
        )


class EffectCountryPreview(_CountryLogic, _PresetPicture):
    """The chosen flag's colours (or the custom colours) as bands."""

    def _what(self) -> Any:
        return (self._current_preset(), tuple(self._current_colors() or ()))

    def _svg(self) -> str | None:
        preset = self._current_preset()
        if preset is None:
            return None
        if preset == PRESET_CUSTOM:
            colors = self._current_colors() or []
            return flags_svg([(PRESET_CUSTOM, colors)], width=180) if colors else None
        return flags_svg([(preset, self._colors(preset))], selected=None, width=180)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """The country shown."""
        return {"country_preset": self._current_preset()}


class EffectCountryOverview(_CountryLogic, _PresetPicture):
    """All flags the setting offers as colour bands; the chosen one framed."""

    def _what(self) -> Any:
        return self._current_preset()

    def _svg(self) -> str | None:
        return flags_svg(
            [(n, list(COUNTRY_PRESETS[n])) for n in self._names()],
            selected=self._current_preset(),
        )


class EffectAppGradientOverview(LaMetricEffectEntity, ImageEntity):
    """The LaMetric app's gradients as bars; the one in use framed."""

    _attr_icon = "mdi:gradient-vertical"
    _attr_entity_category = None
    _attr_content_type = "image/svg+xml"

    def __init__(self, hass: HomeAssistant, *args: Any, **kwargs: Any) -> None:
        """Bind to the gradient setting."""
        LaMetricEffectEntity.__init__(self, *args, **kwargs)
        ImageEntity.__init__(self, hass)
        self._shown: Any = None
        self._update_shown()

    @property
    def available(self) -> bool:
        """Whenever the app / effect exists, whichever background is chosen."""
        return self._online() and self._settings is not None

    def _presets(self) -> list[dict[str, Any]]:
        return [
            p
            for p in self.coordinator.presets_for(self._package)
            if p.get("name") and isinstance(p.get("values"), list)
        ]

    def _chosen(self) -> str | None:
        value = self._value()
        name = value.get("name") if isinstance(value, dict) else None
        known = {p["name"] for p in self._presets()}
        return name if name in known else None

    def _update_shown(self) -> None:
        shown = (self._chosen(), len(self._presets()))
        if shown != self._shown:
            self._shown = shown
            self._attr_image_last_updated = dt_util.utcnow()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._update_shown()
        super()._handle_coordinator_update()

    async def async_image(self) -> bytes | None:
        """The picture (SVG), numbered like the dropdown."""
        presets = self._presets()
        labels = app_list_labels(self.coordinator.presets_for(self._package))
        chosen = self._chosen()
        svg = palettes_svg(
            [
                (labels[str(p["name"])], [str(s["color"]) for s in p["values"]])
                for p in presets
            ],
            selected=labels.get(chosen) if chosen else None,
            gradient=True,
            positions={
                labels[str(p["name"])]: [float(s["position"]) for s in p["values"]]
                for p in presets
            },
        )
        return None if svg is None else svg.encode()


# Flag pictures for the Clock face icon and the GIFs: key -> (name, images)
PIXEL_PRESETS: dict[str, str] = {"country": "country flags", "pride": "pride flags"}


class _PixelPresetLogic(LaMetricEffectEntity):
    """Which flag picture a Clock face icon / GIF list shows, and writing one."""

    _kind = "country"

    def use_images(self, kind: str) -> None:
        """Offer the "country" or "pride" flags."""
        self._kind = kind

    def _uri(self) -> str | None:
        """The picture in use (a GIF list: its only GIF)."""
        value = self._value()
        if self._field.kind == KIND_GIF_LIST:
            if isinstance(value, list) and len(value) == 1:
                value = value[0]
            else:
                return None
        icon = value.get("icon") if isinstance(value, dict) else None
        return str(icon) if icon else None

    def _current_preset(self) -> str:
        """The option in use (its name is stored with the picture)."""
        value = self._value()
        if self._field.kind == KIND_GIF_LIST:
            value = value[0] if isinstance(value, list) and len(value) == 1 else {}
        name = value.get("name") if isinstance(value, dict) else None
        if (
            name in flag_names(self._kind)
            and flag_image(self._kind, name) == self._uri()
        ):
            return str(name)
        return PRESET_CUSTOM


class EffectPixelPreset(_PixelPresetLogic, SelectEntity):
    """Flag pictures (static PNG or waving GIF) for the Clock face icon or as
    the GIFs (replaces the GIF list)."""

    _attr_icon = "mdi:flag-variant"

    @property
    def options(self) -> list[str]:
        """Every flag twice (static / animated) plus 'Custom'."""
        return [*flag_names(self._kind), PRESET_CUSTOM]

    @property
    def current_option(self) -> str | None:
        """The flag in use, 'Custom' otherwise."""
        return self._current_preset()

    async def async_select_option(self, option: str) -> None:
        """Use the flag."""
        if option == PRESET_CUSTOM:
            if self.current_option == PRESET_CUSTOM:
                return
            raise ServiceValidationError("Choose another picture to get a custom one")
        uri = flag_image(self._kind, option) if option in self.options else None
        if uri is None:
            raise ServiceValidationError(f"Unknown flag {option}")
        entry = with_image_id({"name": option, "icon": uri})
        value: Any = [entry] if self._field.kind == KIND_GIF_LIST else entry
        await self._async_set({self._field.key: value})


class EffectPixelPresetPicture(_PixelPresetLogic, ImageEntity):
    """The chosen flag picture (waving when an animated one is chosen), or all
    of them as still pictures (the chosen one framed)."""

    _attr_icon = "mdi:flag-variant"
    _attr_entity_category = None
    _attr_content_type = "image/svg+xml"
    overview = False

    def __init__(self, hass: HomeAssistant, *args: Any, **kwargs: Any) -> None:
        """Bind to the picture setting."""
        LaMetricEffectEntity.__init__(self, *args, **kwargs)
        ImageEntity.__init__(self, hass)
        self._shown: Any = None
        self._update_shown()

    def _update_shown(self) -> None:
        shown = self._current_preset() if self._settings is not None else None
        if shown != self._shown:
            self._shown = shown
            self._attr_image_last_updated = dt_util.utcnow()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._update_shown()
        super()._handle_coordinator_update()

    async def async_image(self) -> bytes | None:
        """The picture (SVG)."""
        chosen = self._current_preset()
        if self.overview:
            # each flag once, still (no animations in Home Assistant); framed
            # when either version is in use
            images = await self.hass.async_add_executor_job(still_flags, self._kind)
            svg = pixel_art_svg(
                list(images.items()),
                labels=True,
                selected=chosen.rpartition(" (")[0] or None,
                per_row=10,
            )
        elif (image := flag_image(self._kind, chosen)) is not None:
            svg = pixel_art_svg([(chosen, image)], labels=True, label_max=60)
        else:
            svg = None
        return None if svg is None else svg.encode()


class EffectGradientPreset(LaMetricEffectEntity, SelectEntity):
    """Pick one of the LaMetric app's named gradients."""

    _attr_icon = "mdi:gradient-vertical"

    def _labels(self) -> dict[str, str]:
        return app_list_labels(self.coordinator.presets_for(self._package))

    @property
    def options(self) -> list[str]:
        """All presets (numbered, in the app's order) plus 'Custom'."""
        return [*self._labels().values(), CUSTOM_GRADIENT]

    @property
    def current_option(self) -> str | None:
        """The preset in use, 'Custom' otherwise."""
        value = self._value()
        if not isinstance(value, dict):
            return None
        return self._labels().get(str(value.get("name")), CUSTOM_GRADIENT)

    async def async_select_option(self, option: str) -> None:
        """Write the chosen preset."""
        if option == CUSTOM_GRADIENT:
            if self.current_option == CUSTOM_GRADIENT:
                return
            raise ServiceValidationError(
                "Edit the gradient text entity to create a custom gradient"
            )
        labels = self._labels()
        for preset in self.coordinator.presets_for(self._package):
            if labels.get(str(preset.get("name"))) == option:
                await self._async_set({self._field.key: dict(preset)})
                return
        raise ServiceValidationError(f"Unknown gradient {option}")


def app_list_labels(presets: Iterable[dict[str, Any]]) -> dict[str, str]:
    """Names from the SKY numbered in the app's order ("03 Rainbow"): the
    LaMetric app's gradients and the styles, as in the dropdown and its
    overview."""
    names = list(dict.fromkeys(str(p["name"]) for p in presets if p.get("name")))
    return dict(zip(names, number_labels(names), strict=True))


class EffectGifList(LaMetricEffectEntity, SensorEntity):
    """The GIFs the effect cycles through (add/remove via services)."""

    _attr_icon = "mdi:file-gif-box"
    _attr_entity_category = None

    def _gifs(self) -> list[dict[str, Any]]:
        value = self._value()
        return (
            [g for g in value if isinstance(g, dict)] if isinstance(value, list) else []
        )

    @property
    def native_value(self) -> str:
        """Number of GIFs; their names are in the attributes."""
        return f"{len(self._gifs())} · more info → Details"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Names in display order and the device limit."""
        return {
            "gifs": [
                g.get("name") or f"GIF {i + 1}" for i, g in enumerate(self._gifs())
            ],
            "max_gifs": MAX_GIFS,
        }

    async def _async_read_image(self, file: str | None, url: str | None) -> bytes:
        return await async_read_image(self.hass, file, url)

    async def async_add_gif(
        self,
        file: str | None = None,
        url: str | None = None,
        name: str | None = None,
        icon_id: int | None = None,
    ) -> None:
        """Append an 8x8 GIF or PNG (service lametric_local_extended.add_gif).

        ``icon_id``: an icon of the LaMetric gallery (icon library on).
        """
        if icon_id is not None:
            await _async_use_gallery_id(self, icon_id, name, file, url)
            return
        data = await self._async_read_image(file, url)
        try:
            icon = image_data_uri(data)
        except InvalidGifError as error:
            raise ServiceValidationError(str(error)) from error
        await self.coordinator.async_request_refresh()
        gifs = self._gifs()
        if len(gifs) >= MAX_GIFS:
            raise ServiceValidationError(f"The SKY holds at most {MAX_GIFS} GIFs")
        gifs.append(
            with_image_id({"icon": icon, "name": name or f"GIF {len(gifs) + 1}"})
        )
        await self._async_set({self._field.key: gifs})

    async def async_remove_gif(
        self, name: str | None = None, position: int | None = None
    ) -> None:
        """Remove a GIF by name or 1-based position."""
        await self.coordinator.async_request_refresh()
        gifs = self._gifs()
        if name:
            matches = [i for i, g in enumerate(gifs) if g.get("name") == name]
            if not matches:
                raise ServiceValidationError(f"No GIF named {name}")
            gifs.pop(matches[0])
        elif position is not None and 1 <= position <= len(gifs):
            gifs.pop(position - 1)
        else:
            raise ServiceValidationError("Give a name or a valid position")
        if not gifs:
            raise ServiceValidationError("The app / effect needs at least one GIF")
        await self._async_set({self._field.key: gifs})


# GIF folder import ------------------------------------------------------------

STATUS_NOT_ALLOWED = "Folder not allowed"
STATUS_MISSING = "Folder missing"
STATUS_EMPTY = "Folder empty"
STATUS_TOO_MANY = "Too many files"
STATUS_INVALID = "Invalid files"
STATUS_PENDING = "Changes pending"
STATUS_UP_TO_DATE = "Up to date"


@dataclass(slots=True)
class GifFolderState:
    """Folder import settings and last scan of one GIFs effect widget."""

    folder: str
    default_folder: str
    mode: str = SYNC_MERGE
    scan: FolderScan | None = None
    allowed: bool = True
    last_import: datetime | None = None
    last_result: str | None = None


def default_gif_folder(hass: HomeAssistant, effect_name: str) -> str:
    """Image folder of an effect: <config>/www/lametric_sky/<effect name>."""
    return str(Path(hass.config.path("www", "lametric_sky", slugify(effect_name))))


class _GifFolderEntity(LaMetricEffectEntity):
    """Base for the folder-import entities of a GIFs effect."""

    @property
    def _state(self) -> GifFolderState:
        state: GifFolderState = self.coordinator.gif_folders[self._ref]
        return state

    def _icons(self) -> list[dict[str, Any]]:
        value = self._value()
        return (
            [g for g in value if isinstance(g, dict)] if isinstance(value, list) else []
        )

    async def _async_scan(self) -> FolderScan:
        """Rescan the folder (creates the default folder) and notify entities."""
        state = self._state
        previous = (state.allowed, state.scan)
        state.allowed = self.hass.config.is_allowed_path(state.folder)
        if not state.allowed:
            state.scan = FolderScan(state.folder, exists=False)
        else:
            state.scan = await self.hass.async_add_executor_job(
                lambda: scan_folder(
                    state.folder, create=state.folder == state.default_folder
                )
            )
        # FolderScan has value equality, including file names and image data.
        # An unchanged scan must not wake every coordinator entity again:
        # another folder status listener would rescan and wake this one in turn.
        if previous != (state.allowed, state.scan):
            self.coordinator.async_update_listeners()
        return state.scan

    def _plan(self) -> SyncPlan | None:
        scan = self._state.scan
        if scan is None or not scan.exists:
            return None
        return plan_sync(self._icons(), scan, mirror=self._state.mode == SYNC_MIRROR)


class EffectGifFolder(_GifFolderEntity, TextEntity, RestoreEntity):
    """Folder the GIFs are imported from (one per GIFs effect)."""

    _attr_icon = "mdi:folder-image"
    _attr_native_max = 255

    async def async_added_to_hass(self) -> None:
        """Restore the folder chosen before the restart."""
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last is not None and last.state.startswith("/"):
            self._state.folder = last.state

    @property
    def available(self) -> bool:
        """Always editable once the effect exists."""
        return self._device_online and self._settings is not None

    @property
    def native_value(self) -> str:
        """Absolute folder path."""
        return self._state.folder

    async def async_set_value(self, value: str) -> None:
        """Use another folder (empty = back to the default folder)."""
        folder = value.strip() or self._state.default_folder
        if not folder.startswith("/"):
            raise ServiceValidationError("Use an absolute path, e.g. /config/www/gifs")
        if not self.hass.config.is_allowed_path(folder):
            raise ServiceValidationError(
                f"Home Assistant may not read {folder}; use a folder below "
                "/config/www or add it to allowlist_external_dirs"
            )
        self._state.folder = folder.rstrip("/")
        self.async_write_ha_state()
        await self._async_scan()


class EffectGifImportMode(_GifFolderEntity, SelectEntity, RestoreEntity):
    """How the folder is imported."""

    _attr_icon = "mdi:folder-sync"
    _attr_options = list(SYNC_MODES)

    async def async_added_to_hass(self) -> None:
        """Restore the mode chosen before the restart."""
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last is not None and last.state in SYNC_MODES:
            self._state.mode = last.state

    @property
    def available(self) -> bool:
        """Always selectable once the effect exists."""
        return self._device_online and self._settings is not None

    @property
    def current_option(self) -> str:
        """Mode in use."""
        return self._state.mode

    async def async_select_option(self, option: str) -> None:
        """Change the mode (only affects the next import)."""
        if option not in SYNC_MODES:
            raise ServiceValidationError(f"Unknown mode {option}")
        self._state.mode = option
        self.coordinator.async_update_listeners()


class EffectGifImportButton(_GifFolderEntity, ButtonEntity):
    """Import the folder into the SKY."""

    _attr_icon = "mdi:folder-upload"
    _attr_entity_category = None

    @property
    def available(self) -> bool:
        """While the folder can be read and has pictures (as far as the last
        look at it shows; files are looked at again with every poll)."""
        state = self._state
        scan = state.scan
        return (
            super().available
            and state.allowed
            and (scan is None or (scan.exists and bool(scan.images)))
        )

    async def async_press(self) -> None:
        """Rescan, check the limit and write the new GIF list."""
        await self.coordinator.async_request_refresh()
        scan = await self._async_scan()
        state = self._state
        if not state.allowed:
            raise ServiceValidationError(f"Home Assistant may not read {state.folder}")
        if not scan.exists:
            raise ServiceValidationError(f"Folder {state.folder} does not exist")
        plan = self._plan()
        assert plan is not None
        if plan.too_many(MAX_GIFS):
            raise ServiceValidationError(
                f"Import would give {len(plan.icons)} GIFs; the SKY holds at most "
                f"{MAX_GIFS}. Remove files from the folder"
                + (" or use 'Mirror folder'" if state.mode == SYNC_MERGE else "")
            )
        if not plan.icons:
            raise ServiceValidationError(
                "The folder has no valid 8x8 GIF/PNG; the app / effect needs at "
                "least one"
            )
        if plan.changed:
            await self._async_set({self._field.key: plan.icons})
        state.last_import = dt_util.utcnow()
        state.last_result = (
            f"{len(plan.added)} added, {len(plan.updated)} replaced, "
            f"{len(plan.removed)} removed, {len(plan.unchanged)} unchanged"
            + (f", {len(scan.invalid)} skipped" if scan.invalid else "")
        )
        self.coordinator.async_update_listeners()


class EffectGifFolderStatus(_GifFolderEntity, SensorEntity):
    """What an import would do, and problems with the folder's files."""

    _attr_icon = "mdi:folder-information"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _scanning = False
    _last_scan_requested = float("-inf")
    _SCAN_INTERVAL = 60.0

    async def async_added_to_hass(self) -> None:
        """Scan the folder once the entity is set up."""
        self._scanning = True
        self._last_scan_requested = monotonic()
        try:
            await super().async_added_to_hass()
            await self._async_scan()
        finally:
            self._scanning = False

    def _handle_coordinator_update(self) -> None:
        """Refresh folder diagnostics at most once per minute per entity."""
        super()._handle_coordinator_update()
        now = monotonic()
        if (
            not self._scanning
            and self.hass is not None
            and now - self._last_scan_requested >= self._SCAN_INTERVAL
        ):
            self._last_scan_requested = now
            self._scanning = True
            # background task: Home Assistant's start does not wait for it
            self.hass.async_create_background_task(
                self._async_rescan(), f"{DOMAIN} folder rescan {self.entity_id}"
            )

    async def _async_rescan(self) -> None:
        try:
            await self._async_scan()
        finally:
            self._scanning = False

    @property
    def native_value(self) -> str | None:
        """Overall status of the folder; the details are in the attributes."""
        status = self._status()
        if status is None:
            return None
        return f"{status} · more info → Details"

    def _status(self) -> str | None:
        state = self._state
        scan = state.scan
        if scan is None:
            return None
        if not state.allowed:
            return STATUS_NOT_ALLOWED
        if not scan.exists:
            return STATUS_MISSING
        plan = self._plan()
        assert plan is not None
        if plan.too_many(MAX_GIFS):
            return STATUS_TOO_MANY
        if scan.invalid:
            return STATUS_INVALID
        if not scan.images:
            return STATUS_EMPTY
        return STATUS_PENDING if plan.changed else STATUS_UP_TO_DATE

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Details for the status."""
        state = self._state
        scan = state.scan
        plan = self._plan()
        attrs: dict[str, Any] = {
            "folder": state.folder,
            "import_mode": state.mode,
            "max_gifs": MAX_GIFS,
            "last_import": state.last_import.isoformat() if state.last_import else None,
            "last_result": state.last_result,
        }
        if scan is not None and scan.exists:
            attrs["files"] = [name for name, _ in scan.images]
            attrs["invalid_files"] = scan.invalid
        if plan is not None:
            attrs |= {
                "gifs_after_import": len(plan.icons),
                "to_add": plan.added,
                "to_replace": plan.updated,
                "to_remove": plan.removed,
            }
        return attrs


NO_ICON = "None"


class EffectClockFaceIcon(LaMetricEffectEntity, SelectEntity):
    """Icon of the custom clock face.

    Offers the icons stored on the SKY ("Device icons" in the app) and the
    8x8 GIF/PNG files of the clock's icon folder
    (<config>/www/lametric_sky/<effect>, created automatically). The LaMetric
    app's icon catalogue needs a LaMetric account and is not available.
    """

    _attr_icon = "mdi:clock-star-four-points"
    _details_hint = "more info → Details"
    folder: str | None = None
    _scan: FolderScan | None = None
    _scanning = False

    async def async_added_to_hass(self) -> None:
        """Scan the icon folder once the entity is set up."""
        await super().async_added_to_hass()
        await self._async_scan()

    def _handle_coordinator_update(self) -> None:
        """Rescan the folder with every settings poll (files may change)."""
        super()._handle_coordinator_update()
        if not self._scanning and self.hass is not None and self.folder:
            self._scanning = True
            # background task: Home Assistant's start does not wait for it
            self.hass.async_create_background_task(
                self._async_rescan(), f"{DOMAIN} folder rescan {self.entity_id}"
            )

    async def _async_rescan(self) -> None:
        try:
            await self._async_scan()
        finally:
            self._scanning = False

    async def _async_scan(self) -> None:
        folder = self.folder
        if not folder or not self.hass.config.is_allowed_path(folder):
            return
        self._scan = await self.hass.async_add_executor_job(
            lambda: scan_folder(folder, create=True)
        )
        self.async_write_ha_state()

    def _folder_icons(self) -> dict[str, str]:
        """Folder images by option label (" (file)" if a SKY icon has the name)."""
        if self._scan is None:
            return {}
        sky = {i["name"] for i in self.coordinator.device_icons}
        return {
            (f"{name} (file)" if name in sky else name): uri
            for name, uri in self._scan.images
        }

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """The icon folder and what it contains."""
        scan = self._scan
        return {
            "icon_folder": self.folder,
            "folder_icons": list(self._folder_icons()),
            "invalid_files": scan.invalid if scan else [],
        }

    def _current(self) -> dict[str, Any]:
        value = self._value()
        return value if isinstance(value, dict) else {}

    @property
    def options(self) -> list[str]:
        """'None', the SKY's icons and the icon in use (if it is another)."""
        names = [
            NO_ICON,
            *(i["name"] for i in self.coordinator.device_icons),
            *self._folder_icons(),
        ]
        current = self._current().get("name")
        if current and current not in names:
            names.append(current)
        return names

    @property
    def current_option(self) -> str:
        """Name of the icon in use."""
        return self._current().get("name") or NO_ICON

    async def async_select_option(self, option: str) -> None:
        """Download the chosen icon from the SKY and use it."""
        if option == NO_ICON:
            await self._async_set({self._field.key: {}})
            return
        if (uri := self._folder_icons().get(option)) is not None:
            await self._async_set(
                {self._field.key: with_image_id({"name": option, "icon": uri})}
            )
            return
        icon = next(
            (i for i in self.coordinator.device_icons if i.get("name") == option),
            None,
        )
        if icon is None:
            if option == self.current_option:
                return
            raise ServiceValidationError(f"Unknown icon {option}")
        data = await self.coordinator.async_download_icon(icon["url"])
        await self._async_use_image(data, option, icon.get("id"))

    async def _async_use_image(
        self, data: bytes, name: str, icon_id: Any = None
    ) -> None:
        try:
            uri = image_data_uri(data)
        except InvalidGifError as error:
            raise ServiceValidationError(str(error)) from error
        value: dict[str, Any] = with_image_id({"name": name, "icon": uri})
        if icon_id is not None:  # a gallery icon keeps the gallery's id
            value["id"] = icon_id
        await self._async_set({self._field.key: value})

    async def async_set_clock_face_icon(
        self,
        file: str | None = None,
        url: str | None = None,
        name: str | None = None,
        icon_id: int | None = None,
    ) -> None:
        """Use an 8x8 GIF/PNG file or URL (action set_clock_face_icon), or an
        icon of the LaMetric gallery by ``icon_id`` (icon library on)."""
        if icon_id is not None:
            await _async_use_gallery_id(self, icon_id, name, file, url)
            return
        data = await async_read_image(self.hass, file, url)
        default = Path(file).stem if file else "Custom icon"
        await self._async_use_image(data, name or default)


async def _async_use_gallery_id(
    entity: LaMetricEffectEntity,
    icon_id: int,
    name: str | None,
    file: str | None,
    url: str | None,
) -> None:
    """Clock face icon / GIFs from the LaMetric gallery by id."""
    from .icon_library_entities import (  # noqa: PLC0415
        async_gallery_icon,
        async_use_gallery_icon,
    )

    if file or url:
        raise ServiceValidationError("Give either an icon_id, a file or a url")
    entry = entity.coordinator.config_entry
    if entry is None or not entry.options.get(CONF_ICON_LIBRARY):
        raise ServiceValidationError(
            "Switch on 'Search the LaMetric icon gallery' under Configure first"
        )
    icon = await async_gallery_icon(entity.hass, icon_id)
    await async_use_gallery_icon(entity, icon, name)


class _FlagEntity(LaMetricEffectEntity):
    """Base for the flag selection of "Flags of the World"."""

    def _selected(self) -> list[dict[str, Any]]:
        value = self._value()
        return (
            [f for f in value if isinstance(f, dict)] if isinstance(value, list) else []
        )

    def _known(self) -> dict[str, dict[str, Any]]:
        """All flags by lower-case name (offered ones plus the selected ones)."""
        flags = {f["name"].lower(): f for f in self._selected() if f.get("name")}
        flags.update(
            {f["name"].lower(): f for f in self.coordinator.flags_for(self._package)}
        )
        return flags

    async def _async_write(self, names: list[str]) -> None:
        known = self._known()
        unknown = [n for n in names if n.lower() not in known]
        if unknown:
            raise ServiceValidationError(f"Unknown flag(s): {', '.join(unknown)}")
        if not names:
            raise ServiceValidationError("Select at least one flag")
        flags = []
        for name in dict.fromkeys(n.lower() for n in names):
            flag = known[name]
            flags.append({"image": flag["image"], "name": flag["name"]})
        await self._async_set({self._field.key: flags})


class EffectFlagList(_FlagEntity, TextEntity):
    """Flags shown, comma-separated ("Germany, France")."""

    _attr_icon = "mdi:flag-variant"
    _attr_native_max = 255
    _details_hint = "more info → Details"

    @property
    def native_value(self) -> str:
        """Selected flags."""
        return ", ".join(f.get("name", "") for f in self._selected())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """All flags the effect offers."""
        flags = self.coordinator.flags_for(self._package)
        return {"available_flags": [f["name"] for f in flags]}

    async def async_set_value(self, value: str) -> None:
        """Replace the selection (names are not case-sensitive)."""
        await self._async_write([n.strip() for n in value.split(",") if n.strip()])


class EffectFlagSingle(_FlagEntity, SelectEntity):
    """Show a single flag (replaces the selection)."""

    _attr_icon = "mdi:flag"

    @property
    def options(self) -> list[str]:
        """All flags."""
        return sorted({f["name"] for f in self._known().values()}, key=str.lower)

    @property
    def current_option(self) -> str | None:
        """The flag, if exactly one is selected."""
        selected = self._selected()
        return selected[0].get("name") if len(selected) == 1 else None

    async def async_select_option(self, option: str) -> None:
        """Show only this flag."""
        await self._async_write([option])


class _LiveEntity(LaMetricEffectEntity):
    """A setting worked out by running the app's settings page.

    What it offers and whether it is shown come from the page for the
    current settings; changing it runs the page's own code, so the page's
    corrections (a colour scheme the new pattern does not offer, a rotation
    it does not have) are written along with it.
    """

    @property
    def _state(self) -> ControlState | None:
        states = self.coordinator.live_states.get(self._ref, {})
        state: ControlState | None = states.get(self._field.locator)
        return state

    @property
    def available(self) -> bool:
        """Shown by the page for the current settings."""
        return super().available and self._state is not None

    async def _async_live(self, value: Any) -> None:
        await self.coordinator.async_live_set(self._ref, self._field.locator, value)


class EffectLiveChoice(_LiveEntity, SelectEntity):
    """A choice whose options the page works out (colour scheme, rotation)."""

    @property
    def options(self) -> list[str]:
        """What the page offers right now."""
        state = self._state
        return [label for label, _ in state.choices] if state else []

    @property
    def current_option(self) -> str | None:
        """The choice in use."""
        state = self._state
        if state is None:
            return None
        return next(
            (label for label, value in state.choices if str(value) == str(state.value)),
            None,
        )

    async def async_select_option(self, option: str) -> None:
        """Choose as in the LaMetric app."""
        await self._async_live(option)


class EffectLiveItem(_LiveEntity, SelectEntity):
    """An entry of a list the page loads (the quilt pattern)."""

    _attr_icon = "mdi:checkerboard"

    def _shown(self) -> dict[str, str]:
        """Entry -> option, with the page's section in front when it groups
        them ("2-Colored: 8x8 Colors 4 110")."""
        state = self._state
        if state is None:
            return {}
        if len(state.groups) != len(state.items):
            return {item: item for item in state.items}
        return {
            item: f"{group}-Colored: {item}"
            for item, group in zip(state.items, state.groups, strict=True)
        }

    @property
    def options(self) -> list[str]:
        """All entries, in the page's order."""
        return list(self._shown().values())

    @property
    def current_option(self) -> str | None:
        """The entry in use."""
        state = self._state
        return self._shown().get(state.value) if state and state.value else None

    async def async_select_option(self, option: str) -> None:
        """Pick an entry as in the LaMetric app."""
        entry = next((i for i, o in self._shown().items() if o == option), option)
        await self._async_live(entry)


# Pictures of list entries, as the app's settings page shows them; the page
# names them after the entry ("8x8_Colors_4_110.png" -> imgs/...svg)
LIVE_ITEM_PICTURES = {
    "com.lametric.effects.patchworks": (
        "/api/v1/apps/com.lametric.effects.patchworks/res/assets/patchwork/imgs/{}.svg"
    ),
}


class _LiveItemPicture(_LiveEntity, ImageEntity):
    """The chosen list entry's picture (Patchwork Quilts pattern), or all of
    them in a grid with the chosen one framed (overview)."""

    _attr_icon = "mdi:checkerboard"
    _attr_entity_category = None
    _attr_content_type = "image/svg+xml"
    overview = False

    def __init__(self, hass: HomeAssistant, *args: Any, **kwargs: Any) -> None:
        """Bind to the list setting."""
        _LiveEntity.__init__(self, *args, **kwargs)
        ImageEntity.__init__(self, hass)
        self._shown: Any = None
        self._update_shown()

    def _url(self, label: str) -> str:
        return LIVE_ITEM_PICTURES[self._package].format(label.replace(" ", "_"))

    def _chosen(self) -> str | None:
        state = self._state
        return state.value if state and state.value in state.items else None

    def _items(self) -> list[str]:
        state = self._state
        return list(state.items) if state else []

    def _update_shown(self) -> None:
        shown = (self._chosen(), tuple(self._items()) if self.overview else ())
        if shown != self._shown:
            self._shown = shown
            self._attr_image_last_updated = dt_util.utcnow()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._update_shown()
        super()._handle_coordinator_update()

    @property
    def available(self) -> bool:
        """While the page shows the list (and, for the preview, an entry is
        chosen)."""
        if not super().available:
            return False
        return bool(self._items()) if self.overview else self._chosen() is not None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """The entry shown."""
        return {self._field.label.lower(): self._chosen()}

    async def async_image(self) -> bytes | None:
        """The picture(s) from the SKY, each read once."""
        if not self.overview:
            chosen = self._chosen()
            if chosen is None:
                return None
            picture: bytes | None = await self.coordinator.async_picture(
                self._url(chosen)
            )
            return picture
        state = self._state
        groups = list(state.groups) if state else []
        sections: list[tuple[str | None, list[tuple[str, str]]]] = []
        for index, label in enumerate(self._items()):
            # sections as on the page: "1-Colored", "2-Colored", ...
            title = f"{groups[index]}-Colored" if len(groups) > index else None
            if not sections or sections[-1][0] != title:
                sections.append((title, []))
            data = await self.coordinator.async_picture(self._url(label))
            if data:
                encoded = base64.b64encode(data).decode()
                sections[-1][1].append((label, f"data:image/svg+xml;base64,{encoded}"))
        svg = sectioned_svg(
            sections,
            selected=self._chosen(),
            per_row=8,
            label_max=16,  # "8x8 Colors 4 110"
        )
        return None if svg is None else svg.encode()


class EffectLiveItemPreview(_LiveItemPicture):
    """The chosen pattern."""


class EffectLiveItemOverview(_LiveItemPicture):
    """All patterns, the chosen one framed."""

    overview = True


class EffectLiveColor(_LiveEntity, LightEntity):
    """A colour the page lets you pick (always 'on').

    Named after the choice next to it on the page, when there is one: the
    main colour of Patchwork Quilts is "Triad - color" while the scheme is
    Triad, the colour slots are "My Colors - color 1" ... (like "My Colors
    preset: …"). While hidden, a colour keeps the name it was shown with
    (the main colour does not turn into "My Colors - color" when My Colors
    hides it).
    """

    _attr_supported_color_modes = {ColorMode.RGB}
    _attr_color_mode = ColorMode.RGB
    _shown_with: str | None = None

    @property
    def name(self) -> str | None:
        """ "<choice> color [n]" after the choice it is shown with."""
        if self._state is not None:
            self._shown_with = self._page_choice() or self._shown_with
        if self._shown_with is None:
            return self._field.label
        number = re.search(r"\s(\d+)$", self._field.label)
        return _with_color(self._shown_with) + (f" {number.group(1)}" if number else "")

    def _page_choice(self) -> str | None:
        """Current option of the drop-down on the same page as this colour."""
        page = self._field.locator[:-2]
        meta = self.coordinator.metadata_for(self._ref)
        states = self.coordinator.live_states.get(self._ref, {})
        for field in meta.fields if meta else ():
            if field.kind != KIND_LIVE_CHOICE or field.locator[:-2] != page:
                continue
            state = states.get(field.locator)
            if state is None:
                continue
            label = next(
                (lbl for lbl, value in state.choices if str(value) == str(state.value)),
                None,
            )
            if label:
                return str(label)
        return None

    @property
    def is_on(self) -> bool:
        """Colour settings are always 'on'."""
        return True

    @property
    def rgb_color(self) -> tuple[int, int, int] | None:
        """Current colour."""
        state = self._state
        value = state.value if state else None
        if isinstance(value, str) and len(value) == 7 and value.startswith("#"):
            return hex_to_rgb(value)
        return None

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Set the colour."""
        if ATTR_RGB_COLOR in kwargs:
            await self._async_live(rgb_to_hex(kwargs[ATTR_RGB_COLOR]))

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Not supported for a colour setting."""


def _live_suffixes(fields: tuple[EffectField, ...]) -> dict[int, str]:
    """Unique-id suffixes of live settings sharing one key (colour slots).

    The n-th slot gets "-n" (the ids the colour slots had before they were
    worked out from the page), so entities keep their ids.
    """
    suffixes: dict[int, str] = {}
    counts: dict[str, int] = {}
    for field in fields:
        if field.kind not in LIVE_KINDS:
            continue
        if sum(1 for f in fields if f.key == field.key and f.kind in LIVE_KINDS) > 1:
            suffixes[id(field)] = f"-{counts.get(field.key, 0)}"
            counts[field.key] = counts.get(field.key, 0) + 1
    return suffixes


NAME_FIELD = EffectField(key="_title", label="Name", kind="name", default="")


class EffectName(LaMetricEffectEntity, TextEntity):
    """The effect's name (as in the LaMetric app); also renames the device."""

    _attr_icon = "mdi:rename"
    _attr_native_max = 64

    @property
    def native_value(self) -> str:
        """Name stored on the SKY, else the app title."""
        title = self._value()
        if isinstance(title, str) and title.strip():
            return title
        fallback: str = self.coordinator.titles.get(self._ref.partition("|")[0], "")
        return fallback

    async def async_set_value(self, value: str) -> None:
        """Store the name and rename the effect's device."""
        name = value.strip()
        if not name:
            raise ServiceValidationError("The name must not be empty")
        await self._async_set({"_title": name})
        registry = dr.async_get(self.hass)
        info: dict[str, Any] = dict(self.device_info or {})
        identifiers = info.get("identifiers") or set()
        entry = self.coordinator.config_entry
        device = next(
            (
                found
                for identifier in identifiers
                if (
                    found := device_by_identifier(
                        self.hass, identifier, entry.entry_id if entry else None
                    )
                )
                is not None
            ),
            None,
        )
        if device is not None and device.name_by_user is None:
            package = self._ref.partition("|")[0]
            parent = self._parent
            app = parent.apps.get(package)
            if app is not None and name == (app.title or "").strip():
                name = effect_choices(parent.apps).get(self._ref, name)
            registry.async_update_device(device.id, name=f"{parent.data.name} {name}")


class EffectDuplicateButton(LaMetricEffectEntity, ButtonEntity):
    """Create a copy of the effect on the SKY (it gets its own device)."""

    _attr_icon = "mdi:content-copy"

    async def async_press(self) -> None:
        """Copy the effect and add the copy to the selected effects."""
        await self.coordinator.async_clone_widget(self._ref)


class EffectDeleteButton(LaMetricEffectEntity, ButtonEntity):
    """Delete the effect from the SKY on one press.

    Starts disabled as a safeguard: enable it on the device to delete.
    """

    _attr_icon = "mdi:delete-outline"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        """Bind to the app / effect; disabled until you enable it."""
        super().__init__(*args, **kwargs)
        self._attr_entity_registry_enabled_default = False

    async def async_press(self) -> None:
        """Delete the app / effect (and its settings) from the SKY."""
        await self.coordinator.async_delete_widget(self._ref)


def _rule_text(rule: str, labels: dict[str, str]) -> str:
    """ "!move" -> "Move off", "background_type=gradient" -> "Background = gradient".

    Answers of app actions: "@action:settings.alignmentVisibility|verticalOffset"
    -> "the app's answer to settings.alignmentVisibility allows verticalOffset".
    """
    if rule.lstrip("!").startswith("@"):
        source, _, path = rule.lstrip("!")[1:].partition("|")
        name = source.partition(":")[2] or source
        verb = "does not allow" if rule.startswith("!") else "allows"
        return f"the app's answer to {name} {verb} {path or 'it'}"
    if "=" in rule:
        key, _, value = rule.partition("=")
        return f"{labels.get(key, key)} = {value}"
    key = rule.removeprefix("!")
    return f"{labels.get(key, key)} {'off' if rule.startswith('!') else 'on'}"


def _readable_key(key: str) -> str:
    """'animated_background.type' -> 'Animated background type'."""
    words = key.replace(".", " ").replace("_", " ").split()
    return " ".join(words).capitalize() if words else key


def describe_analysis(
    entry: dict[str, Any] | None,
    labels: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Readable summary of a stored settings-page analysis.

    ``labels`` names settings the analysis has no label for; others are
    written out from their key.
    """
    if not entry:
        return {}
    result = entry.get("result") or {}
    fields = result.get("fields") or []
    known = {f["key"]: f["label"] for f in fields}
    names = _KeyNames({**(labels or {}), **known})
    labels = names
    summary = {
        "analysed": entry.get("analysed"),
        "settings_page": entry.get("script"),
        "settings": [f["label"] for f in fields if not f.get("debug")],
        "debug_settings": [f["label"] for f in fields if f.get("debug")],
        "dependencies": [
            f"{f['label']}: only with "
            + " and ".join(_rule_text(r, labels) for r in f["requires"])
            for f in fields
            if f.get("requires")
        ],
        "conditions_not_understood": [
            labels.get(k, k) for k in result.get("not_understood") or []
        ],
        # in the app, but never shown on this SKY (its capabilities or screen)
        "not_shown_on_this_sky": [
            (result.get("hidden_labels") or {}).get(k) or labels.get(k, k)
            for k in result.get("hidden") or []
        ],
    }
    # data the page loads while it runs (app actions and app files)
    loaded = [f"app action {a}" for a in result.get("actions") or []]
    loaded += [f"app file {r}" for r in result.get("resources") or []]
    if loaded:
        summary["data_loaded_by_page"] = loaded
    sources = result.get("options_from") or {}
    if sources:
        summary["choices_loaded_by_page"] = [
            f"{labels.get(k, k)}: {_source_text(v)}" for k, v in sources.items()
        ]
    presets = result.get("presets")
    if isinstance(presets, list) and presets:
        summary["gradient_presets_in_page"] = len(presets)
    live = [f["label"] for f in fields if f.get("locator")]
    if live:  # what the page calculates: found by running it
        summary["worked_out_by_running_page"] = live
    if result.get("live_error") and not live:
        summary["page_run"] = result["live_error"]
    return summary


def _source_text(source: str) -> str:
    kind, _, name = source.partition(":")
    return f"app action {name}" if kind == "action" else f"app file {name}"


class _KeyNames(dict[str, str]):
    """Labels by setting key; unknown keys are written out readably."""

    def get(self, key: str, default: Any = None) -> str:
        return super().get(key) or _readable_key(key)


class EffectAnalyseButton(LaMetricEffectEntity, ButtonEntity):
    """Read the effect's settings page again and adjust the entities.

    Useful after an app update the integration has not noticed yet.
    """

    _attr_icon = "mdi:magnify-scan"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    async def async_press(self) -> None:
        """Analyse again and rebuild the entities."""
        package = self._ref.partition("|")[0]
        await self.coordinator.async_analyse(package, force=True)
        self.coordinator.async_update_listeners()
        assert self.coordinator.config_entry is not None
        self.hass.config_entries.async_schedule_reload(
            self.coordinator.config_entry.entry_id
        )


def _mime(data: bytes) -> str | None:
    """Picture type from its first bytes."""
    if data.startswith(b"\x89PNG"):
        return "png"
    if data.startswith(b"GIF8"):
        return "gif"
    if data.startswith(b"\xff\xd8"):
        return "jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if b"<svg" in data[:512]:
        return "svg+xml"
    return None


class EffectAppIcon(LaMetricEffectEntity, ImageEntity):
    """The app's icon, as the LaMetric app shows it (read from the SKY)."""

    _attr_icon = "mdi:application-outline"
    _attr_entity_category = None
    _attr_content_type = "image/svg+xml"

    def __init__(self, hass: HomeAssistant, *args: Any, **kwargs: Any) -> None:
        """Bind to the app / effect."""
        LaMetricEffectEntity.__init__(self, *args, **kwargs)
        ImageEntity.__init__(self, hass)
        self._shown: str | None = None
        self._update_shown()

    def _url(self) -> str | None:
        url: str | None = self.coordinator.app_icons.get(self._package)
        return url

    def _update_shown(self) -> None:
        url = self._url()
        if url != self._shown:
            self._shown = url
            self._attr_image_last_updated = dt_util.utcnow()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._update_shown()
        super()._handle_coordinator_update()

    @property
    def available(self) -> bool:
        """While the SKY lists an icon for the app."""
        return self._online() and self._url() is not None

    async def async_image(self) -> bytes | None:
        """The icon, enlarged with sharp pixels."""
        url = self._url()
        data = await self.coordinator.async_picture(url) if url else None
        kind = _mime(data) if data else None
        if data is None or kind is None:
            return None
        uri = f"data:image/{kind};base64," + base64.b64encode(data).decode()
        svg = pixel_art_svg(
            [(self.coordinator.titles.get(self._package, ""), uri)], labels=False
        )
        return None if svg is None else svg.encode()


class EffectAppSensor(LaMetricEffectEntity, SensorEntity):
    """The app behind the app / effect: name in the LaMetric app and package
    ("My Season (com.lametric.effects.myseason)"; copies keep the app's name)."""

    _attr_icon = "mdi:application-outline"
    _attr_entity_category = None  # with the sensors, not under Diagnostic

    @property
    def available(self) -> bool:
        """While the app / effect is on the SKY."""
        return self._online() and self._settings is not None

    def _title(self) -> str:
        return self.coordinator.titles.get(self._package) or self._package

    @property
    def native_value(self) -> str:
        """ "Name (package)"."""
        return f"{self._title()} ({self._package})"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Name and package separately, for automations."""
        return {"name": self._title(), "package": self._package}


class EffectSupportSensor(LaMetricEffectEntity, SensorEntity):
    """How the effect's settings are known: Analysed or Basic."""

    _attr_icon = "mdi:card-search-outline"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self) -> str:
        """Analysed (from the settings page) or Basic (from the values)."""
        support: str = self.coordinator.support_of(self._ref.partition("|")[0])
        return f"{support} · more info → Details"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """What the last analysis of the settings page found."""
        package = self._ref.partition("|")[0]
        coordinator = self.coordinator
        meta = coordinator.metadata_for(self._ref)
        labels = {f.key: f.label for f in meta.fields} if meta else {}
        return describe_analysis(coordinator.analyses.get(package), labels)


class _EffectStateEntity(CoordinatorEntity[LaMetricCoordinator]):
    """Base for entities that use the main coordinator (public API)."""

    _attr_has_entity_name = True

    def __init__(
        self,
        parent: LaMetricCoordinator,
        ref: str,
        effect_name: str,
        *,
        area: EffectPlace,
        key: str,
    ) -> None:
        """Bind to one effect widget."""
        super().__init__(parent)
        self._ref = ref
        self._app_id, _, self._widget_id = ref.partition("|")
        self._attr_unique_id = f"{parent.data.serial_number}-{ref}-{key}"
        self._attr_device_info = effect_device_info(parent, ref, effect_name, area)

    @property
    def available(self) -> bool:
        """Available while the widget is installed."""
        return (
            super().available
            and self.coordinator.is_widget_visible(self._app_id, self._widget_id)
            is not None
        )


class EffectPosition(_EffectStateEntity, NumberEntity):
    """Position of the effect in the display order (Auto mode cycles in it)."""

    _attr_name = "Position (Auto-scroll Device Mode)"
    _attr_icon = "mdi:order-numeric-ascending"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_min_value = 1
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX

    @property
    def native_max_value(self) -> float:
        """Number of installed widgets."""
        return float(
            max(1, sum(len(app.widgets) for app in self.coordinator.apps.values()))
        )

    @property
    def native_value(self) -> float | None:
        """1-based position (from the widget index the SKY reports)."""
        app = self.coordinator.apps.get(self._app_id)
        widget = app.widgets.get(self._widget_id) if app else None
        if widget is None or widget.index is None or widget.index < 0:
            return None
        return float(widget.index + 1)

    async def async_set_native_value(self, value: float) -> None:
        """Move the effect; the others shift by one."""
        app_settings = self.coordinator.app_settings
        if app_settings is None:
            raise HomeAssistantError("App / effect settings are not available")
        await app_settings.async_move_widget(self._widget_id, round(value))
        self.coordinator.invalidate_apps()
        await self.coordinator.async_request_refresh()


class EffectActivateButton(_EffectStateEntity, ButtonEntity):
    """Bring this effect (widget) to the display."""

    _attr_name = "Activate"
    _attr_icon = "mdi:play-circle-outline"

    async def async_press(self) -> None:
        """Activate the widget and refresh the visible-widget state."""
        await self.coordinator.async_prepare_show()
        try:
            await self.coordinator.device.activate_widget(
                app_id=self._app_id, widget_id=self._widget_id
            )
        except LaMetricApiError as error:
            raise HomeAssistantError(
                f"Could not activate the app / effect: {error}"
            ) from error
        self.coordinator.invalidate_apps()
        await self.coordinator.async_request_refresh()


class EffectActiveSensor(_EffectStateEntity, BinarySensorEntity):
    """On while this effect is shown on the display."""

    _attr_name = "Active"
    _attr_icon = "mdi:television-play"

    @property
    def is_on(self) -> bool | None:
        """Whether the widget is visible right now (never during DMX / a stream)."""
        if self.coordinator.dmx_active or self.coordinator.streaming:
            return False
        visible: bool | None = self.coordinator.is_widget_visible(
            self._app_id, self._widget_id
        )
        return visible


def effect_settings_enabled(config_entry: LaMetricConfigEntry) -> bool:
    """Return whether effect settings are configured for this entry."""
    return isinstance(
        getattr(config_entry.runtime_data, "app_settings", None),
        SkyAppSettingsCoordinator,
    )


def effect_names(
    parent: LaMetricCoordinator, coordinator: SkyAppSettingsCoordinator
) -> dict[str, str]:
    """Display names of the effects: the name given in the app, else numbered.

    An effect's own name (its "Name" setting) is used when it differs from
    the app title; otherwise copies are numbered ("GIFs", "GIFs 2").
    """
    names = effect_choices(parent.apps)
    for ref, settings in (coordinator.data or {}).items():
        title = str(settings.get("_title") or "").strip()
        package = ref.partition("|")[0]
        app = parent.apps.get(package)
        app_title = (getattr(app, "title", None) or "").strip()
        if title and title != app_title:
            names[ref] = title
    return names


def sky_effect_names(parent: LaMetricCoordinator) -> dict[str, str]:
    """``{"package|widget": name}`` of all effects, in display order.

    The names shown everywhere outside the effect devices (Active effect,
    Effect order, the light's effect list): own names where set, and
    unique, since an own name can repeat another effect's name.
    """
    if parent.app_settings is not None:
        names = effect_names(parent, parent.app_settings)
    else:
        names = effect_choices(parent.apps)

    def position(ref: str) -> int:
        package, _, widget = ref.partition("|")
        app = parent.apps.get(package)
        index = getattr(app.widgets.get(widget), "index", None) if app else None
        return index if isinstance(index, int) and index >= 0 else 10_000

    unique: dict[str, str] = {}
    used: set[str] = set()
    for ref in sorted(names, key=position):
        name, number = names[ref], 1
        while name in used:
            number += 1
            name = f"{names[ref]} ({number})"
        used.add(name)
        unique[ref] = name
    return unique


def effect_devices(
    hass: HomeAssistant, config_entry: LaMetricConfigEntry
) -> list[tuple[str, DeviceInfo]]:
    """Device info of every selected effect (for entities defined elsewhere)."""
    if not effect_settings_enabled(config_entry):
        return []
    parent = config_entry.runtime_data
    coordinator = parent.app_settings
    assert coordinator is not None
    names = effect_names(parent, coordinator)
    serial = parent.data.serial_number
    place = EffectPlace(
        _parent_area_name(hass, serial, config_entry.entry_id),
        _parent_device_id(hass, serial, config_entry.entry_id),
    )
    devices = []
    for ref in coordinator.selected:
        meta = coordinator.metadata_for(ref)
        if meta is None:
            continue
        name = names.get(ref, meta.title)
        devices.append((ref, effect_device_info(parent, ref, name, place)))
    return devices


# Colour slots the settings page shows one by one that are really one
# colour list, by package: (list key, choice that shows them, condition)
LIVE_COLOR_LISTS = {
    "com.lametric.effects.patchworks": (
        "color.customColors",
        "My Colors",
        "color.scheme=My Colors",
    ),
}


def live_color_lists(ref: str, fields: tuple[EffectField, ...]) -> list[EffectField]:
    """The slots of such a list as one colour list, so it gets the colour
    presets (Patchwork Quilts: My Colors, as many colours as it has slots;
    a preset is written in full to every slot)."""
    known = LIVE_COLOR_LISTS.get(ref.partition("|")[0])
    if known is None:
        return []
    key, choice, condition = known
    slots = sum(1 for f in fields if f.kind == KIND_LIVE_COLOR and f.key == key)
    if slots < 2:
        return []
    return [
        EffectField(
            key=key,
            label=choice,
            kind=KIND_COLOR_LIST,
            min_colors=slots,
            max_colors=slots,
            requires=condition,
        )
    ]


def _preset_selects(
    coordinator: SkyAppSettingsCoordinator,
    parent: LaMetricCoordinator,
    ref: str,
    name: str,
    field: EffectField,
    area: EffectPlace,
) -> list[Entity]:
    """Preset dropdowns of a colour setting.

    Only the palettes of a colour list start enabled (the LaMetric app has
    nothing like them); gradient palettes (the app has its own gradients),
    country and themed presets start disabled, as there are many of them.
    """
    common = {"area": area}
    palettes = EffectColorPreset(
        coordinator,
        parent,
        ref,
        name,
        field,
        suffix="-color_preset",
        name=preset_name(setting_label(field), "palettes"),
        **common,
    )
    palettes.enable_by_default(field.kind != KIND_GRADIENT)
    selects: list[Entity] = [palettes]
    if country_names(field):
        country = EffectCountryPreset(
            coordinator,
            parent,
            ref,
            name,
            field,
            suffix="-country_preset",
            name=preset_name(setting_label(field), "countries"),
            **common,
        )
        country.enable_by_default(False)
        selects.append(country)
    for key, (label, table) in THEMES.items():
        theme = EffectColorPreset(
            coordinator,
            parent,
            ref,
            name,
            field,
            suffix=f"-{key}_preset",
            name=preset_name(setting_label(field), label),
            **common,
        )
        theme.use_presets(table)
        theme.enable_by_default(False)
        if theme._names():  # a theme with no preset that fits: no dropdown
            selects.append(theme)
    return selects


def _preset_pictures(
    hass: HomeAssistant,
    coordinator: SkyAppSettingsCoordinator,
    parent: LaMetricCoordinator,
    ref: str,
    name: str,
    field: EffectField,
    area: EffectPlace,
) -> list[Entity]:
    """Overview pictures of a colour setting's preset dropdowns.

    Each picture is enabled while its dropdown is: it starts like the
    dropdown, and follows when you enable or disable the dropdown (pictures
    you disabled yourself stay disabled).
    """
    registry = er.async_get(hass)
    pictures: list[Entity] = []
    for select in _preset_selects(coordinator, parent, ref, name, field, area):
        assert isinstance(select, EffectColorPreset)
        if isinstance(select, EffectCountryPreset):
            kinds: tuple[tuple[type[_PresetPicture], str, str], ...] = (
                (EffectCountryPreview, "-country_preview", "preview"),
                (EffectCountryOverview, "-country_overview", "overview"),
            )
        else:
            kinds = ((EffectPresetOverview, "-overview", "overview"),)
        enabled = _dropdown_enabled(registry, select)
        for cls, suffix, what in kinds:
            picture: Any = cls(
                hass,
                coordinator,
                parent,
                ref,
                name,
                field,
                area=area,
                suffix=suffix
                if cls is not EffectPresetOverview
                else select._suffix + suffix,
                name=view_name(str(select._attr_name), what),
            )
            picture.use_presets(select._table)
            picture.enable_by_default(enabled)
            _follow_dropdown(registry, picture, enabled)
            pictures.append(picture)
    if field.kind == KIND_GRADIENT:
        overview = EffectAppGradientOverview(
            hass,
            coordinator,
            parent,
            ref,
            name,
            field,
            area=area,
            suffix="-preset-overview",
            name=view_name(
                preset_name(setting_label(field)),
                "overview",
            ),
        )
        # always enabled (also while the colour background is chosen)
        _follow_dropdown(registry, overview, True)
        pictures.append(overview)
    return pictures


def _pixel_presets(
    hass: HomeAssistant,
    coordinator: SkyAppSettingsCoordinator,
    parent: LaMetricCoordinator,
    ref: str,
    name: str,
    field: EffectField,
    area: EffectPlace,
    platform: str,
) -> list[Entity]:
    """Flag picture dropdowns of the Clock face icon / GIFs, and their
    pictures; all start disabled, the pictures follow their dropdown."""
    registry = er.async_get(hass) if platform == "image" else None
    entities: list[Entity] = []
    for key, label in PIXEL_PRESETS.items():
        base = preset_name(setting_label(field), label)
        select = EffectPixelPreset(
            coordinator,
            parent,
            ref,
            name,
            field,
            area=area,
            suffix=f"-{key}_flags",
            name=base,
        )
        select.use_images(key)
        select.enable_by_default(False)
        if registry is None:
            entities.append(select)
            continue
        enabled = _dropdown_enabled(registry, select)
        for overview, what in ((False, "preview"), (True, "overview")):
            picture = EffectPixelPresetPicture(
                hass,
                coordinator,
                parent,
                ref,
                name,
                field,
                area=area,
                suffix=f"-{key}_flags_{what}",
                name=view_name(base, what),
            )
            picture.overview = overview
            picture.use_images(key)
            picture.enable_by_default(enabled)
            _follow_dropdown(registry, picture, enabled)
            entities.append(picture)
    return entities


def picture_ids(select_id: str) -> list[str]:
    """Unique ids of a preset dropdown's pictures (preview / overview)."""
    if select_id.endswith("-country_preset"):
        base = select_id.removesuffix("-country_preset")
        return [f"{base}-country_preview", f"{base}-country_overview"]
    if select_id.endswith("_flags"):
        return [f"{select_id}_preview", f"{select_id}_overview"]
    if select_id.endswith("_preset") and not select_id.endswith("-preset"):
        return [f"{select_id}-overview"]
    return []


@callback
def async_follow_dropdowns(hass: HomeAssistant, config_entry_id: str) -> CALLBACK_TYPE:
    """Enable / disable a preset dropdown's pictures together with it, at once.

    Home Assistant reloads the integration 30 s after entities are enabled or
    disabled; changing the pictures in the same moment as their dropdown makes
    that one reload instead of two (pictures you disabled yourself stay).
    """
    registry = er.async_get(hass)

    @callback
    def changed(event: Event[er.EventEntityRegistryUpdatedData]) -> None:
        data = event.data
        if data["action"] != "update" or "disabled_by" not in data["changes"]:
            return
        entry = registry.async_get(data["entity_id"])
        if (
            entry is None
            or entry.domain not in ("select", "text")
            or entry.config_entry_id != config_entry_id
        ):
            return
        enabled = entry.disabled_by is None
        if entry.domain == "text":  # icon library search: the entities that follow it
            for platform, unique_id in follower_ids(entry.unique_id):
                entity_id = registry.async_get_entity_id(platform, DOMAIN, unique_id)
                follower = registry.async_get(entity_id) if entity_id else None
                if follower is not None:
                    _follow_dropdown(registry, follower, enabled)
            return
        for unique_id in picture_ids(entry.unique_id):
            entity_id = registry.async_get_entity_id("image", DOMAIN, unique_id)
            picture = registry.async_get(entity_id) if entity_id else None
            if picture is not None:
                _follow_dropdown(registry, picture, enabled)

    unsubscribe: CALLBACK_TYPE = hass.bus.async_listen(
        er.EVENT_ENTITY_REGISTRY_UPDATED, changed
    )
    return unsubscribe


@callback
def async_remove_gone_effect_entities(
    hass: HomeAssistant, config_entry: LaMetricConfigEntry
) -> None:
    """Remove entities of an app / effect that the integration no longer has.

    E.g. colour slots of an earlier reading of a settings page (Pendulum's
    "Color 1-10" became one "Color"). Only for apps / effects read from their
    settings page in this setup, after all platforms are set up; entities
    added in other ways (the effect's SKY light) are kept.
    """
    app_settings = config_entry.runtime_data.app_settings
    if app_settings is None or not app_settings.built_refs:
        return
    serial = config_entry.runtime_data.data.serial_number
    prefixes = tuple(f"{serial}-{ref}-" for ref in app_settings.built_refs)
    registry = er.async_get(hass)
    for entry in er.async_entries_for_config_entry(registry, config_entry.entry_id):
        unique_id = entry.unique_id
        if (
            unique_id.startswith(prefixes)
            and unique_id not in app_settings.provided_ids
            and not unique_id.endswith("-sky_light")
        ):
            LOGGER.debug("Removing %s (no longer provided)", entry.entity_id)
            registry.async_remove(entry.entity_id)


def _dropdown_enabled(registry: er.EntityRegistry, select: Entity) -> bool:
    """Whether a dropdown is enabled (stored state, else its default)."""
    entity_id = registry.async_get_entity_id("select", DOMAIN, select.unique_id or "")
    entry = registry.async_get(entity_id) if entity_id else None
    if entry is not None:
        return entry.disabled_by is None
    return select.entity_registry_enabled_default


@callback
def _follow_dropdown(
    registry: er.EntityRegistry, picture: Entity | er.RegistryEntry, enabled: bool
) -> None:
    """Enable or disable a stored picture with its dropdown (not yours)."""
    if isinstance(picture, er.RegistryEntry):
        entry: er.RegistryEntry | None = picture
    else:
        entity_id = registry.async_get_entity_id(
            "image", DOMAIN, picture.unique_id or ""
        )
        entry = registry.async_get(entity_id) if entity_id else None
    if entry is None or entry.disabled_by is er.RegistryEntryDisabler.USER:
        return
    if enabled and entry.disabled_by is er.RegistryEntryDisabler.INTEGRATION:
        registry.async_update_entity(entry.entity_id, disabled_by=None)
    elif not enabled and entry.disabled_by is None:
        registry.async_update_entity(
            entry.entity_id, disabled_by=er.RegistryEntryDisabler.INTEGRATION
        )


def build_effect_entities(
    hass: HomeAssistant, config_entry: LaMetricConfigEntry, platform: str
) -> Iterable[Entity]:
    """Create the effect entities belonging to one platform."""
    if not effect_settings_enabled(config_entry):
        return []
    parent = config_entry.runtime_data
    coordinator = parent.app_settings
    assert coordinator is not None

    names = effect_names(parent, coordinator)
    serial = parent.data.serial_number
    area = EffectPlace(
        _parent_area_name(hass, serial, config_entry.entry_id),
        _parent_device_id(hass, serial, config_entry.entry_id),
    )
    entities: list[Entity] = []

    for ref in coordinator.selected:
        meta = coordinator.metadata_for(ref)
        if meta is None:
            continue
        if coordinator.support_of(ref.partition("|")[0]) == SUPPORT_ANALYSED:
            coordinator.built_refs.add(ref)
        name = names.get(ref, meta.title)
        if platform == "button":
            entities.append(
                EffectActivateButton(parent, ref, name, area=area, key="activate")
            )
            entities.extend(
                cls(
                    coordinator,
                    parent,
                    ref,
                    name,
                    NAME_FIELD,
                    area=area,
                    suffix=suffix,
                    name=label,
                )
                for cls, suffix, label in (
                    (EffectDuplicateButton, "-duplicate", "Duplicate app / effect"),
                    (EffectDeleteButton, "-delete", "Delete app / effect"),
                    (
                        EffectAnalyseButton,
                        "-analyse",
                        "Analyse settings (after app update)",
                    ),
                )
            )
        elif platform == "text":
            entities.append(
                EffectName(coordinator, parent, ref, name, NAME_FIELD, area=area)
            )
        elif platform == "binary_sensor":
            entities.append(
                EffectActiveSensor(parent, ref, name, area=area, key="active")
            )
        elif platform == "sensor":
            entities.append(
                EffectAppSensor(
                    coordinator,
                    parent,
                    ref,
                    name,
                    NAME_FIELD,
                    area=area,
                    suffix="-app",
                    name="App",
                )
            )
            entities.append(
                EffectSupportSensor(
                    coordinator,
                    parent,
                    ref,
                    name,
                    NAME_FIELD,
                    area=area,
                    suffix="-support",
                    name="Settings support",
                )
            )
        elif platform == "image":
            entities.append(
                EffectAppIcon(
                    hass,
                    coordinator,
                    parent,
                    ref,
                    name,
                    NAME_FIELD,
                    area=area,
                    suffix="-app_icon",
                    name="App icon",
                )
            )
        elif platform == "number":
            entities.append(
                EffectPosition(parent, ref, name, area=area, key="position")
            )
        live_suffix = _live_suffixes(meta.fields)
        first = len(entities)
        for field in meta.fields:
            if field.kind in (
                KIND_CLOCK_ICON,
                KIND_GIF_LIST,
            ) and config_entry.options.get(CONF_ICON_LIBRARY):
                from .icon_library_entities import (  # noqa: PLC0415
                    build_icon_library_entities,
                )

                entities.extend(
                    build_icon_library_entities(
                        hass, coordinator, parent, ref, name, field, area, platform
                    )
                )
            if field.kind in (KIND_CLOCK_ICON, KIND_GIF_LIST) and platform in (
                "select",
                "image",
            ):
                entities.extend(
                    _pixel_presets(
                        hass, coordinator, parent, ref, name, field, area, platform
                    )
                )
            if field.kind in LIVE_KINDS:
                live_cls: type[_LiveEntity] | None = {
                    ("select", KIND_LIVE_CHOICE): EffectLiveChoice,
                    ("select", KIND_LIVE_ITEM): EffectLiveItem,
                    ("light", KIND_LIVE_COLOR): EffectLiveColor,
                }.get((platform, field.kind))
                if live_cls is not None:
                    entities.append(
                        live_cls(
                            coordinator,
                            parent,
                            ref,
                            name,
                            field,
                            area=area,
                            suffix=live_suffix.get(id(field), ""),
                        )
                    )
                if (
                    platform == "image"
                    and field.kind == KIND_LIVE_ITEM
                    and ref.partition("|")[0] in LIVE_ITEM_PICTURES
                ):
                    base_suffix = live_suffix.get(id(field), "")
                    entities.extend(
                        picture(
                            hass,
                            coordinator,
                            parent,
                            ref,
                            name,
                            field,
                            area=area,
                            suffix=f"{base_suffix}-{kind}",
                            name=view_name(field.label, kind),
                        )
                        for kind, picture in (
                            ("preview", EffectLiveItemPreview),
                            ("overview", EffectLiveItemOverview),
                        )
                    )
                continue
            if platform == "number" and field.kind == KIND_PERCENT:
                entities.append(
                    EffectNumber(coordinator, parent, ref, name, field, area=area)
                )
            elif platform == "number" and field.kind == KIND_RAW_NUMBER:
                entities.append(
                    EffectRawNumber(coordinator, parent, ref, name, field, area=area)
                )
            elif platform == "switch" and field.kind == KIND_SWITCH:
                entities.append(
                    EffectSwitch(coordinator, parent, ref, name, field, area=area)
                )
            elif platform == "select" and field.kind == KIND_CHOICE:
                entities.append(
                    EffectChoice(coordinator, parent, ref, name, field, area=area)
                )
            elif platform == "text" and field.kind == KIND_FLAG_LIST:
                entities.append(
                    EffectFlagList(coordinator, parent, ref, name, field, area=area)
                )
            elif platform == "select" and field.kind == KIND_FLAG_LIST:
                entities.append(
                    EffectFlagSingle(
                        coordinator,
                        parent,
                        ref,
                        name,
                        field,
                        area=area,
                        suffix="-single",
                        name="Single flag",
                    )
                )
            elif platform == "select" and field.kind == KIND_CLOCK_ICON:
                clock_icon = EffectClockFaceIcon(
                    coordinator, parent, ref, name, field, area=area
                )
                clock_icon.folder = default_gif_folder(hass, name)
                entities.append(clock_icon)
            elif platform == "select" and field.kind == KIND_MASK:
                entities.append(
                    EffectStyle(coordinator, parent, ref, name, field, area=area)
                )
            elif platform == "image" and field.kind in (
                KIND_CLOCK_ICON,
                KIND_GIF_LIST,
            ):
                preview = (
                    EffectClockIconPreview
                    if field.kind == KIND_CLOCK_ICON
                    else EffectGifPreview
                )
                entities.append(
                    preview(
                        hass,
                        coordinator,
                        parent,
                        ref,
                        name,
                        field,
                        area=area,
                        suffix="-preview",
                        name=view_name(field.label, "preview"),
                    )
                )
            elif platform == "image" and field.kind == KIND_MASK:
                entities.append(
                    EffectStyleOverview(
                        hass,
                        coordinator,
                        parent,
                        ref,
                        name,
                        field,
                        area=area,
                        suffix="-styles",
                        name=view_name(field.label, "overview"),
                    )
                )
                entities.append(
                    EffectStylePreview(
                        hass,
                        coordinator,
                        parent,
                        ref,
                        name,
                        field,
                        area=area,
                        suffix="-preview",
                        name=view_name(field.label, "preview"),
                    )
                )
            elif platform == "light" and field.kind == KIND_HEX_COLOR:
                entities.append(
                    EffectHexColor(
                        coordinator,
                        parent,
                        ref,
                        name,
                        field,
                        area=area,
                        name=colour_name(field),
                    )
                )
            elif platform == "light" and field.kind == KIND_HSV_COLOR:
                entities.append(
                    EffectHsvColor(
                        coordinator,
                        parent,
                        ref,
                        name,
                        field,
                        area=area,
                        name=colour_name(field),
                    )
                )
            elif platform == "light" and field.fixed_colors:
                for index in range(field.max_colors):
                    label = (
                        colour_name(field)
                        if field.max_colors == 1
                        else _slot_name(field.label, index)
                    )
                    entities.append(
                        EffectColorSlot(
                            coordinator,
                            parent,
                            ref,
                            name,
                            field,
                            index=index,
                            suffix=f"-{index}",
                            name=label,
                            area=area,
                        )
                    )
            elif (
                platform == "light"
                and field.kind == KIND_COLOR_LIST
                and not field.fixed_colors
            ):
                entities.extend(
                    EffectListColorSlot(
                        coordinator,
                        parent,
                        ref,
                        name,
                        field,
                        index=index,
                        suffix=f"-slot{index}",
                        name=_slot_name(field.label, index),
                        area=area,
                    )
                    for index in range(field.max_colors)
                )
            elif (
                platform == "text"
                and field.kind == KIND_COLOR_LIST
                and not field.fixed_colors
            ):
                entities.append(
                    EffectColorList(coordinator, parent, ref, name, field, area=area)
                )
            elif platform == "text" and field.kind == KIND_GRADIENT:
                entities.append(
                    EffectGradient(coordinator, parent, ref, name, field, area=area)
                )
            elif platform == "light" and field.kind == KIND_GRADIENT:
                entities.extend(
                    EffectGradientSlot(
                        coordinator,
                        parent,
                        ref,
                        name,
                        field,
                        index=index,
                        suffix=f"-stop{index}",
                        name=_slot_name(field.label, index),
                        area=area,
                    )
                    for index in range(MAX_GRADIENT_STOPS)
                )
            elif platform == "image" and preset_fields(field):
                entities.extend(
                    _preset_pictures(hass, coordinator, parent, ref, name, field, area)
                )
            elif platform == "select" and preset_fields(field):
                entities.extend(
                    _preset_selects(coordinator, parent, ref, name, field, area)
                )
                if field.kind != KIND_GRADIENT:
                    continue
                entities.append(
                    EffectGradientPreset(
                        coordinator,
                        parent,
                        ref,
                        name,
                        field,
                        area=area,
                        suffix="-preset",
                        name=preset_name(setting_label(field)),
                    )
                )
            elif field.kind == KIND_GIF_LIST:
                entities.extend(
                    _gif_entities(
                        hass, coordinator, parent, ref, name, field, area, platform
                    )
                )
        if platform == "switch":
            from .effect_groups import build_group_switches  # noqa: PLC0415

            entities.extend(
                build_group_switches(coordinator, parent, ref, name, meta, area)
            )
        if platform == "light":
            _name_colours_after_choices(meta, entities[first:])
        for list_field in live_color_lists(ref, meta.fields):
            if platform == "select":
                entities.extend(
                    _preset_selects(coordinator, parent, ref, name, list_field, area)
                )
            elif platform == "image":
                entities.extend(
                    _preset_pictures(
                        hass, coordinator, parent, ref, name, list_field, area
                    )
                )
    _enable_former_debug_settings(hass, coordinator, platform, entities)
    coordinator.provided_ids.update(e.unique_id for e in entities if e.unique_id)
    return entities


@callback
def _enable_former_debug_settings(
    hass: HomeAssistant,
    coordinator: SkyAppSettingsCoordinator,
    platform: str,
    entities: list[Entity],
) -> None:
    """Enable settings disabled as debug settings that turned out not to be.

    Home Assistant keeps an entity disabled once it was created disabled; an
    earlier, less exact reading of a settings page could take a setting for a
    debug setting (hidden in the LaMetric app). Only entries the integration
    disabled and only for analysed apps / effects; entries you disabled stay.
    """
    registry = er.async_get(hass)
    for entity in entities:
        if (
            not isinstance(entity, LaMetricEffectEntity)
            or not entity.entity_registry_enabled_default
            # only plain settings; a debug setting kept enabled (darker /
            # lighter) stays off once its Show debug settings switch is off
            or entity._suffix
            or entity._field.debug
            or entity.unique_id is None
            or coordinator.support_of(entity._package) != SUPPORT_ANALYSED
        ):
            continue
        entity_id = registry.async_get_entity_id(platform, DOMAIN, entity.unique_id)
        entry = registry.async_get(entity_id) if entity_id else None
        if (
            entry is not None
            and entry.disabled_by is er.RegistryEntryDisabler.INTEGRATION
        ):
            # enabling makes Home Assistant reload the integration once
            LOGGER.warning(
                "Enabling %s (disabled earlier as a debug setting); Home "
                "Assistant reloads the integration once",
                entry.entity_id,
            )
            registry.async_update_entity(entry.entity_id, disabled_by=None)


def _choice_prefix(meta: EffectMeta, field: EffectField) -> str | None:
    """Label of the drop-down choice a setting depends on ("Animated Color").

    ``background_type=color`` with the Background choice offering "Animated
    Color" for "color" -> "Animated Color".
    """
    for rule in field.requires_all:
        if rule.startswith(("!", "@")) or "=" not in rule:
            continue
        key, _, value = rule.partition("=")
        choice = next((f for f in meta.fields if f.key == key and f.options), None)
        if choice is None:
            continue
        label = next((o.label for o in choice.options if str(o.value) == value), None)
        if label:
            return label
    return None


def _name_colours_after_choices(meta: EffectMeta, lights: list[Entity]) -> None:
    """Colours of settings with the same name under different choices get
    the choice added: "Colors - color 1 (My Colors)", "Colors (Triad)".

    Otherwise a colour keeps its setting's name, so it sorts with the
    setting and its presets. Colours worked out by running the page get
    their name from the live choice next to them instead (EffectLiveColor).
    """
    named = [
        (light, prefix)
        for light in lights
        if isinstance(light, LaMetricEffectEntity)
        and not isinstance(light, _LiveEntity)
        and (prefix := _choice_prefix(meta, light._field)) is not None
    ]
    for light, prefix in named:
        shared = {
            other._field.key
            for other in lights
            if isinstance(other, LaMetricEffectEntity)
            and not isinstance(other, _LiveEntity)
            and other._field.label == light._field.label
        }
        if len(shared) > 1:
            light._attr_name = f"{light._attr_name} ({prefix})"


def _gif_entities(
    hass: HomeAssistant,
    coordinator: SkyAppSettingsCoordinator,
    parent: LaMetricCoordinator,
    ref: str,
    name: str,
    field: EffectField,
    area: EffectPlace,
    platform: str,
) -> list[Entity]:
    """GIF list plus the folder-import entities of one GIFs effect."""
    if ref not in coordinator.gif_folders:
        folder = default_gif_folder(hass, name)
        coordinator.gif_folders[ref] = GifFolderState(
            folder=folder, default_folder=folder
        )

    def make(cls: type[LaMetricEffectEntity], suffix: str, label: str) -> Entity:
        return cls(
            coordinator,
            parent,
            ref,
            name,
            field,
            area=area,
            suffix=suffix,
            name=label,
        )

    if platform == "sensor":
        return [
            EffectGifList(coordinator, parent, ref, name, field, area=area),
            make(EffectGifFolderStatus, "-folder_status", "GIF folder status"),
        ]
    if platform == "text":
        return [make(EffectGifFolder, "-folder", "GIF folder")]
    if platform == "select":
        return [make(EffectGifImportMode, "-import_mode", "GIF import mode")]
    if platform == "button":
        return [make(EffectGifImportButton, "-import", "Import GIFs from folder")]
    return []
