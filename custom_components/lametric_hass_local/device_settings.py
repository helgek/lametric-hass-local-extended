"""SKY settings from the device's own settings page.

The SKY describes its settings page itself (``GET /api/v1/device/settings``):
a list of controls ("text_style", "sacn", "privacy", ...) with their titles.
The LaMetric app and the web portal show a page built from that list, and so
does Home Assistant: a control becomes entities only when the device lists
it, and the entities are named after the title the device gives it.

Shown here (each with the values the device reports):

- Text Style: Text Animation (the device's list) and Text Speed (only for
  animations that support it).
- Sleep Mode: Off, Time-based (start/end time) or When dark (devices with a
  light sensor; the SKY reports none, like its page).
- Device Sharing (read only: the SKY refuses changes from Home Assistant).
- sACN: on/off, Mode (Matrix, Panel Lamp, Shape Lamp) and Effect; Shape
  Lamp: DMX universe/address; Panel Lamp: universe/address and Locate per
  panel; Matrix: pixel, direction, size and universe/address/length per
  pixel group (panels and groups are added as they appear).
- Time Server (presets or own servers); Timezone, Language and Region (read
  only).
- Privacy: Share Device Analytics, Share Crash Reports.

- Shape (read only): whether the SKY recognised its shape, and a picture
  of the panel layout. Configuring the shape stays in the LaMetric app.

Not shown: Software Update, Brightness (already on the device from the public API),
Panel calibration (a guided procedure), Wi-Fi, Integrations, Device Web
Portal (passwords), Legal and About.
"""

from __future__ import annotations

import hashlib
import itertools
import json
from collections.abc import Callable
from datetime import time
from functools import partial
from typing import Any
from xml.sax.saxutils import escape

from homeassistant.components.button import ButtonEntity
from homeassistant.components.image import ImageEntity
from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.components.select import SelectEntity
from homeassistant.components.sensor import SensorEntity
from homeassistant.components.switch import SwitchEntity
from homeassistant.components.text import TextEntity
from homeassistant.components.time import TimeEntity
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .app_settings import SkyAppSettingsCoordinator
from .const import DOMAIN
from .coordinator import LaMetricCoordinator
from .effect_entities import _parent_area_name, _parent_device_id
from .entity import DeviceOnlineMixin

# Titles used until the device's settings page is read (the SKY's own)
DEFAULT_TITLES = {
    "text_style": "Text Style",
    "screen_saver_sleep_mode": "Sleep Mode",
    "device_sharing": "Device Sharing",
    "sacn": "sACN",
    "time_source": "Time Server",
    "locale_timezone": "Timezone",
    "locale_region": "Language and Region",
    "privacy": "Privacy",
    "layout_shape": "Shape",
}

# entity key -> (control on the device's page, name; {title} = its title).
# Labels inside a control are the web portal's.
NAMES = {
    "text_animation": ("text_style", "Text Animation"),
    "text_speed": ("text_style", "Text Speed"),
    "sleep_mode": ("screen_saver_sleep_mode", "{title}"),
    "sleep_start": ("screen_saver_sleep_mode", "{title} Start Time"),
    "sleep_end": ("screen_saver_sleep_mode", "{title} End Time"),
    "device_sharing": ("device_sharing", "{title}"),
    "dmx": ("sacn", ""),
    "sacn_mode": ("sacn", "Mode"),
    "sacn_effect": ("sacn", "Effect"),
    "sacn_universe": ("sacn", "DMX Universe"),
    "sacn_address": ("sacn", "DMX Address"),
    "sacn_pixel": ("sacn", "Pixel"),
    "sacn_matrix_columns": ("sacn", "Matrix Columns"),
    "sacn_matrix_rows": ("sacn", "Matrix Rows"),
    "sacn_direction": ("sacn", "Direction"),
    "time_server": ("time_source", "{title}"),
    "time_server_other": ("time_source", "{title} Other"),
    "timezone": ("locale_timezone", "{title}"),
    "language": ("locale_region", "Language"),
    "region": ("locale_region", "Region"),
    "share_analytics": ("privacy", "Share Device Analytics"),
    "share_crashes": ("privacy", "Share Crash Reports"),
    "shape": ("layout_shape", "{title}"),
    "sacn_note": ("sacn", "{title} Settings"),
    "sacn_switch": ("sacn", "{title}"),
    "shape_layout": ("layout_shape", "{title} Layout"),
    "privacy_note": ("privacy", "{title}"),
}


# Where the web portal login is done (Configure of the integration)
PORTAL_LOGIN_PATH = "Settings > Devices & services > LaMetric Local > Configure"

# Entities of earlier test builds: (domain, key)
RETIRED = {
    ("binary_sensor", "device_sharing"),
    ("select", "timezone"),
    ("select", "language"),
    ("select", "region"),
    ("switch", "auto_update"),
}


def privacy_note_wanted(coordinator: SkyAppSettingsCoordinator) -> bool:
    """Privacy is listed but refused to the device API key: say how to log in."""
    return (
        not coordinator.portal_login
        and coordinator.lists("privacy")
        and not coordinator.offers("privacy")
    )


def change_hint(coordinator: SkyAppSettingsCoordinator) -> str:
    """Where read-only settings are changed."""
    host = getattr(coordinator.api, "host", None)
    portal = f"the web portal at http://{host}" if host else "the web portal"
    return f"change in the LaMetric app or {portal}"


def retired_settings(coordinator: SkyAppSettingsCoordinator) -> set[tuple[str, str]]:
    """Entities to remove: earlier builds', and Device Sharing's other form."""
    sharing = "sensor" if coordinator.portal_login else "switch"
    return {*RETIRED, (sharing, "device_sharing")}


def setting_name(coordinator: SkyAppSettingsCoordinator, key: str) -> str:
    """Name of a device setting entity, with the title the device gives."""
    page_class, template = NAMES[key]
    page = coordinator.settings_page(page_class) or {}
    title = page.get("title") or DEFAULT_TITLES.get(page_class, page_class)
    return template.format(title=title)


class _SkySettingEntity(
    DeviceOnlineMixin, CoordinatorEntity[SkyAppSettingsCoordinator]
):
    """A control of the device's settings page (private API)."""

    _attr_has_entity_name = True
    _attr_entity_category: EntityCategory | None = EntityCategory.CONFIG

    def __init__(
        self,
        parent: LaMetricCoordinator,
        coordinator: SkyAppSettingsCoordinator,
        key: str,
    ) -> None:
        super().__init__(coordinator)
        serial = parent.data.serial_number
        self._key = key
        self._attr_unique_id = f"{serial}-{key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, serial)})
        self._parent = parent

    @property
    def available(self) -> bool:
        """While the device and its settings page answer."""
        return super().available and self._device_online

    @property
    def name(self) -> str | None:
        """Named as on the device's settings page (None: after its device)."""
        return setting_name(self.coordinator, self._key) or None

    def _text(self) -> dict[str, Any]:
        text = (self.coordinator.display or {}).get("text")
        return text if isinstance(text, dict) else {}

    def _animation(self, scroll_type: str | None) -> dict[str, Any]:
        return next(
            (
                a
                for a in self.coordinator.text_animations
                if a.get("scroll_type") == scroll_type
            ),
            {},
        )


def _pick(options: dict[str, str], option: str) -> str:
    """Value of a shown option; refuses options the control doesn't have."""
    value = next((k for k, label in options.items() if label == option), None)
    if value is None:
        raise ServiceValidationError(f"{option} is not offered")
    return value


# Text Style ---------------------------------------------------------------


class SkyTextAnimation(_SkySettingEntity, SelectEntity):
    """How text is shown: Scroll, Typewriter, Word by Word, Word Slide."""

    _attr_icon = "mdi:format-text-variant"
    _attr_entity_category = None

    @property
    def available(self) -> bool:
        """Once the animations were read."""
        return super().available and bool(self.coordinator.text_animations)

    @property
    def options(self) -> list[str]:
        """The animations the SKY offers."""
        return [
            str(a.get("title") or a.get("scroll_type"))
            for a in self.coordinator.text_animations
        ]

    @property
    def current_option(self) -> str | None:
        """The animation in use."""
        text = self._text()
        animation = self._animation(text.get("scroll_type")) or text
        title = animation.get("title") or animation.get("scroll_type")
        return str(title) if title else None

    async def async_select_option(self, option: str) -> None:
        """Choose an animation."""
        animation = next(
            (
                a
                for a in self.coordinator.text_animations
                if str(a.get("title") or a.get("scroll_type")) == option
            ),
            None,
        )
        if animation is None:
            raise ServiceValidationError(f"Unknown text animation {option}")
        await self.coordinator.async_set_text_animation(str(animation["scroll_type"]))


class SkyTextSpeed(_SkySettingEntity, NumberEntity):
    """Speed of the text animation (only animations that support it)."""

    _attr_icon = "mdi:speedometer"
    _attr_entity_category = None
    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.SLIDER

    def _current(self) -> dict[str, Any]:
        text = self._text()
        return {**text, **self._animation(text.get("scroll_type"))}

    @property
    def available(self) -> bool:
        """Only while the chosen animation has a speed (as in the app)."""
        return super().available and bool(self._current().get("supports_speed_change"))

    @property
    def native_value(self) -> float | None:
        """Speed in percent."""
        speed = self._current().get("scroll_speed")
        if speed is None:
            return None
        try:
            return round(float(speed) * 100)
        except TypeError, ValueError:
            return None

    async def async_set_native_value(self, value: float) -> None:
        """Set the speed of the chosen animation."""
        scroll_type = self._text().get("scroll_type")
        if not scroll_type:
            raise ServiceValidationError("No text animation chosen")
        await self.coordinator.async_set_text_animation(
            str(scroll_type), round(value) / 100
        )


# Device Sharing -----------------------------------------------------------


class _DeviceSharing(_SkySettingEntity):
    """Device sharing: on = shared, off = private."""

    _attr_icon = "mdi:account-multiple"

    @property
    def available(self) -> bool:
        """Once the status was read."""
        return super().available and self.coordinator.status is not None

    @property
    def is_on(self) -> bool | None:
        """Whether the SKY is shared."""
        status = self.coordinator.status
        return None if status is None else bool(status.get("device_shared"))


class SkyDeviceSharing(_DeviceSharing, SensorEntity):
    """Device sharing, read only, saying how to change it (with the device API
    key the SKY refuses changes; with the web portal login it is
    SkyDeviceSharingSwitch)."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self) -> str | None:
        """ "On" or "Off", and that changing it needs the web portal login."""
        if self.is_on is None:
            return None
        state = "On" if self.is_on else "Off"
        return (
            f"{state} · to show as a switch and change, log in to the web portal "
            f"in {PORTAL_LOGIN_PATH}"
        )

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Whether shared, for automations."""
        return {"shared": self.is_on}


class SkyDeviceSharingSwitch(_DeviceSharing, SwitchEntity):
    """Device sharing as a switch (logged in like the web portal)."""

    _attr_entity_category = EntityCategory.CONFIG

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Share the SKY."""
        await self.coordinator.async_set_device_shared(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Make the SKY private."""
        await self.coordinator.async_set_device_shared(False)


# Sleep Mode ---------------------------------------------------------------

SLEEP_MODES = {"off": "Off", "time_based": "Time-based", "when_dark": "When dark"}
# "When dark" needs a light sensor (the SKY reports none; its page leaves it out)
MODE_NEEDS = {"when_dark": "sensor.light"}


def _sleep_mode(config: dict[str, Any] | None) -> str | None:
    """Mode in use: "off", "time_based" (or another mode set elsewhere)."""
    if not config:
        return None
    if not config.get("enabled"):
        return "off"
    modes = config.get("modes") or {}
    return next(
        (name for name, m in modes.items() if isinstance(m, dict) and m.get("enabled")),
        "off",
    )


def _mode_label(mode: str) -> str:
    return SLEEP_MODES.get(mode, mode.replace("_", " ").capitalize())


class SkySleepMode(_SkySettingEntity, SelectEntity):
    """Sleep mode: Off, Time-based (start/end) or When dark (light sensor)."""

    _attr_icon = "mdi:sleep"
    _attr_entity_category = None

    @property
    def available(self) -> bool:
        """Once the sleep mode was read."""
        return super().available and self.coordinator.screensaver is not None

    def _modes(self) -> list[str]:
        """Off plus the modes the device reports and supports."""
        config = self.coordinator.screensaver or {}
        features = self.coordinator.features
        modes = ["off"]
        for name in config.get("modes") or {}:
            needed = MODE_NEEDS.get(name)
            if needed is None or needed in features:
                modes.append(name)
        current = _sleep_mode(config)
        if current and current not in modes:
            modes.append(current)  # in use (set elsewhere): still shown
        return modes

    @property
    def options(self) -> list[str]:
        """Off, Time-based and (with a light sensor) When dark."""
        return [_mode_label(m) for m in self._modes()]

    @property
    def current_option(self) -> str | None:
        """Mode in use."""
        current = _sleep_mode(self.coordinator.screensaver)
        return None if current is None else _mode_label(current)

    async def async_select_option(self, option: str) -> None:
        """Choose a sleep mode."""
        mode = next((m for m in self._modes() if _mode_label(m) == option), None)
        if mode is None:
            raise ServiceValidationError(f"{option} is not offered by this device")
        await self.coordinator.async_set_sleep(mode=mode)


class SkySleepTime(_SkySettingEntity, TimeEntity):
    """Start or end of the time-based sleep mode."""

    _attr_icon = "mdi:clock-outline"
    _attr_entity_category = None

    def __init__(
        self,
        parent: LaMetricCoordinator,
        coordinator: SkyAppSettingsCoordinator,
        key: str,
        edge: str,
    ) -> None:
        """``edge`` is "start" or "end"."""
        super().__init__(parent, coordinator, key)
        self._edge = edge

    def _timed(self) -> dict[str, Any]:
        modes = (self.coordinator.screensaver or {}).get("modes") or {}
        timed = modes.get("time_based")
        return timed if isinstance(timed, dict) else {}

    @property
    def available(self) -> bool:
        """Only while time-based sleep is chosen (as on the SKY's page)."""
        return (
            super().available
            and _sleep_mode(self.coordinator.screensaver) == "time_based"
        )

    @property
    def native_value(self) -> time | None:
        """Start or end time."""
        text = self._timed().get(f"local_{self._edge}_time")
        if not isinstance(text, str):
            return None
        try:
            return time.fromisoformat(text)
        except ValueError:
            return None

    async def async_set_value(self, value: time) -> None:
        """Set the start or end time."""
        text = value.strftime("%H:%M")
        if self._edge == "start":
            await self.coordinator.async_set_sleep(start=text)
        else:
            await self.coordinator.async_set_sleep(end=text)


# sACN ---------------------------------------------------------------------

SACN_UNIVERSE_SIZE = 512 - 512 % 3  # channels per universe the portal uses
SACN_MODES = {
    "matrix": "Matrix",
    "panel_color": "Panel Lamp",
    "one_color": "Shape Lamp",
}
SACN_EFFECTS = {
    "none": "No Effect",
    "fading_pixels": "Fading Pixels",
    "fading_triangles": "Fading Triangles",
}
SACN_PIXELS = {"pixelated": "Square", "triangulated": "Triangle"}
SACN_DIRECTIONS = {"rows": "Rows", "columns": "Columns"}


def sacn_effect(config: dict[str, Any]) -> str | None:
    """Effect as the web portal shows it (effect type + render mode)."""
    params = config.get("post_process_params") or {}
    if params.get("effect_type") == "none":
        return "none"
    return {"triangle": "fading_triangles", "pixel": "fading_pixels"}.get(
        str(params.get("render_mode"))
    )


def set_sacn_effect(config: dict[str, Any], effect: str) -> None:
    """Write an effect as the web portal does."""
    params = config.setdefault("post_process_params", {})
    if effect == "none":
        params["effect_type"] = "none"
        return
    params["effect_type"] = "fading_pixels"
    params["render_mode"] = "triangle" if effect == "fading_triangles" else "pixel"


def _matrix_area(layout: dict[str, Any], pixel: str) -> dict[str, Any]:
    areas = ((layout.get("areas") or {}).get("freeform") or {}).get(pixel) or [{}]
    return areas[0] if isinstance(areas[0], dict) else {}


def _matrix_pixel(mapping: dict[str, Any]) -> str:
    # the portal's default configuration says "pixalated"
    mode = str(mapping.get("display_mode"))
    return mode if mode in SACN_PIXELS else "pixelated"


def _fill_groups(mapping: dict[str, Any]) -> None:
    """Add pixel groups for the channels not yet mapped, as the portal does.

    3 channels per pixel; new groups start at address 1 of the next
    universe (numbered from 1), with up to 510 channels each.
    """
    size = mapping.get("matrix_size") or {}
    groups = mapping.setdefault("data_mapping", [])
    channels = int(size.get("width") or 0) * int(size.get("height") or 0) * 3
    channels -= sum(int(g.get("len") or 0) for g in groups)
    while channels > 0:
        length = min(channels, SACN_UNIVERSE_SIZE)
        groups.append({"uni": len(groups) + 1, "address": 1, "len": length})
        channels -= length


def fill_matrix(config: dict[str, Any], layout: dict[str, Any]) -> None:
    """Matrix of the whole area for the chosen pixel, groups from scratch."""
    mapping = config.setdefault("matrix_mapping", {})
    pixel = _matrix_pixel(mapping)
    mapping["display_mode"] = pixel
    area = _matrix_area(layout, pixel)
    mapping["matrix_size"] = {
        "width": int(area.get("width") or 0),
        "height": int(area.get("height") or 0),
    }
    mapping["data_mapping"] = []
    _fill_groups(mapping)


def _panel_order(config: dict[str, Any], panels: list[dict[str, Any]]) -> list[str]:
    """Panels in the portal's order: as configured, else as the SKY lists them.

    Tiles the SKY no longer lists (taken away) are left out.
    """
    present = [str(p["uuid"]) for p in panels if p.get("uuid")]
    mapping = config.get("panel_color_mapping") or {}
    if mapping:
        return [uuid for uuid in mapping if not present or uuid in present]
    return present


def sacn_title(coordinator: SkyAppSettingsCoordinator) -> str:
    """Title the SKY's settings page gives sACN."""
    page = coordinator.settings_page("sacn") or {}
    return str(page.get("title") or DEFAULT_TITLES["sacn"])


def sacn_device_name(parent: LaMetricCoordinator) -> str:
    """Name of the sACN device: "<SKY> sACN"."""
    app_settings = getattr(parent, "app_settings", None)
    title = sacn_title(app_settings) if app_settings else DEFAULT_TITLES["sacn"]
    return f"{parent.data.name} {title}"


def sacn_device_info(parent: LaMetricCoordinator) -> DeviceInfo:
    """Own device for sACN, connected via the SKY and in the SKY's area."""
    serial = parent.data.serial_number
    info = DeviceInfo(
        identifiers={(DOMAIN, f"{serial}-sacn")},
        name=sacn_device_name(parent),
        manufacturer="LaMetric Inc.",
        model="sACN input",
    )
    hass = getattr(parent, "hass", None)
    if hass is None:
        return info
    entry = getattr(parent, "config_entry", None)
    entry_id = entry.entry_id if entry is not None else None
    info["suggested_area"] = _parent_area_name(hass, serial, entry_id)
    if (device_id := _parent_device_id(hass, serial, entry_id)) is not None:
        info["via_device_id"] = device_id
    return info


class _SacnEntity(_SkySettingEntity):
    """Part of the sACN configuration (shown while sACN is on, as the portal)."""

    def __init__(
        self,
        parent: LaMetricCoordinator,
        coordinator: SkyAppSettingsCoordinator,
        key: str,
    ) -> None:
        super().__init__(parent, coordinator, key)
        self._attr_device_info = sacn_device_info(parent)

    _attr_icon = "mdi:lan-connect"
    modes: tuple[str, ...] = tuple(SACN_MODES)

    @property
    def _dmx(self) -> dict[str, Any]:
        return self.coordinator.dmx or {}

    @property
    def available(self) -> bool:
        """While sACN is on and in a mode this setting belongs to."""
        dmx = self._dmx
        return (
            super().available
            and bool(dmx.get("enabled"))
            and dmx.get("fixture_mode") in self.modes
        )


class SkySacnSelect(_SacnEntity, SelectEntity):
    """sACN Mode, Effect, Pixel (matrix) or Direction (matrix)."""

    def __init__(
        self,
        parent: LaMetricCoordinator,
        coordinator: SkyAppSettingsCoordinator,
        key: str,
    ) -> None:
        super().__init__(parent, coordinator, key)
        if key in ("sacn_pixel", "sacn_direction"):
            self.modes = ("matrix",)

    def _choices(self) -> dict[str, str]:
        choices = {
            "sacn_mode": SACN_MODES,
            "sacn_effect": SACN_EFFECTS,
            "sacn_pixel": SACN_PIXELS,
            "sacn_direction": SACN_DIRECTIONS,
        }[self._key]
        current = self._value()
        if current and current not in choices:
            return {**choices, current: current}  # set elsewhere: still shown
        return choices

    def _value(self) -> str | None:
        dmx = self._dmx
        matrix = dmx.get("matrix_mapping") or {}
        value = {
            "sacn_mode": dmx.get("fixture_mode"),
            "sacn_effect": sacn_effect(dmx),
            "sacn_pixel": _matrix_pixel(matrix) if matrix else None,
            "sacn_direction": matrix.get("data_direction"),
        }[self._key]
        return str(value) if value else None

    @property
    def options(self) -> list[str]:
        """The options of the web portal."""
        return list(self._choices().values())

    @property
    def current_option(self) -> str | None:
        """The option in use."""
        value = self._value()
        return None if value is None else self._choices().get(value, value)

    async def async_select_option(self, option: str) -> None:
        """Change mode, effect, pixel or direction."""
        value = _pick(self._choices(), option)
        key = self._key

        def change(
            config: dict[str, Any],
            layout: dict[str, Any],
            panels: list[dict[str, Any]],
        ) -> None:
            matrix = config.setdefault("matrix_mapping", {})
            if key == "sacn_mode":
                config["fixture_mode"] = value
                if value == "matrix" and not matrix.get("data_mapping"):
                    fill_matrix(config, layout)
            elif key == "sacn_effect":
                set_sacn_effect(config, value)
            elif key == "sacn_pixel":  # the portal starts the matrix anew
                matrix["display_mode"] = value
                fill_matrix(config, layout)
            else:
                matrix["data_direction"] = value

        await self.coordinator.async_change_dmx(change)


class SkySacnNumber(_SacnEntity, NumberEntity):
    """Shape Lamp: DMX universe / address of the whole SKY (3 channels)."""

    _attr_mode = NumberMode.BOX
    _attr_native_step = 1
    _attr_native_min_value = 1
    modes = ("one_color",)

    def __init__(
        self,
        parent: LaMetricCoordinator,
        coordinator: SkyAppSettingsCoordinator,
        key: str,
    ) -> None:
        super().__init__(parent, coordinator, key)
        self._field = "uni" if key == "sacn_universe" else "address"
        self._attr_native_max_value = (
            63999 if self._field == "uni" else SACN_UNIVERSE_SIZE
        )

    @property
    def native_value(self) -> float | None:
        """Universe or address in use."""
        value = (self._dmx.get("one_color_mapping") or {}).get(self._field)
        return None if value is None else float(value)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Channels used (as the portal shows "Length")."""
        return {"length": (self._dmx.get("one_color_mapping") or {}).get("len")}

    async def async_set_native_value(self, value: float) -> None:
        """Change universe or address."""
        number, field = round(value), self._field

        def change(
            config: dict[str, Any],
            layout: dict[str, Any],
            panels: list[dict[str, Any]],
        ) -> None:
            mapping = config.setdefault("one_color_mapping", {"len": 3})
            mapping[field] = number

        await self.coordinator.async_change_dmx(change)


class SkySacnMatrixSize(_SacnEntity, NumberEntity):
    """Matrix: columns or rows (at most the SKY's area for the pixel)."""

    _attr_mode = NumberMode.BOX
    _attr_native_step = 1
    _attr_native_min_value = 1
    modes = ("matrix",)

    def __init__(
        self,
        parent: LaMetricCoordinator,
        coordinator: SkyAppSettingsCoordinator,
        key: str,
    ) -> None:
        super().__init__(parent, coordinator, key)
        self._side = "width" if key == "sacn_matrix_columns" else "height"

    def _mapping(self) -> dict[str, Any]:
        return self._dmx.get("matrix_mapping") or {}

    @property
    def native_max_value(self) -> float:
        """The SKY's area for the chosen pixel."""
        layout = self.coordinator.layout or {}
        area = _matrix_area(layout, _matrix_pixel(self._mapping()))
        return float(area.get(self._side) or 999)

    @property
    def native_value(self) -> float | None:
        """Columns or rows in use."""
        value = (self._mapping().get("matrix_size") or {}).get(self._side)
        return None if value is None else float(value)

    async def async_set_native_value(self, value: float) -> None:
        """Change the size; the pixel groups are laid out again (as the portal)."""
        side = self._side

        def change(
            config: dict[str, Any],
            layout: dict[str, Any],
            panels: list[dict[str, Any]],
        ) -> None:
            mapping = config.setdefault("matrix_mapping", {})
            area = _matrix_area(layout, _matrix_pixel(mapping))
            size = mapping.setdefault("matrix_size", {})
            size[side] = max(1, min(round(value), int(area.get(side) or round(value))))
            mapping["data_mapping"] = []
            _fill_groups(mapping)

        await self.coordinator.async_change_dmx(change)


class SkySacnPanelNumber(_SacnEntity, NumberEntity):
    """Panel Lamp: DMX universe or address of one panel (3 channels)."""

    _attr_mode = NumberMode.BOX
    _attr_native_step = 1
    _attr_native_min_value = 1
    modes = ("panel_color",)

    def __init__(
        self,
        parent: LaMetricCoordinator,
        coordinator: SkyAppSettingsCoordinator,
        panel: str,
        field: str,
    ) -> None:
        super().__init__(parent, coordinator, f"sacn_panel_{panel}_{field}")
        self._panel, self._field = panel, field
        self._attr_native_max_value = 63999 if field == "uni" else SACN_UNIVERSE_SIZE

    def _entry(self) -> dict[str, Any] | None:
        entry = (self._dmx.get("panel_color_mapping") or {}).get(self._panel)
        return entry if isinstance(entry, dict) else None

    @property
    def name(self) -> str:
        """sACN Panel <n> DMX Universe / DMX Address (the portal's numbering)."""
        order = _panel_order(self._dmx, self.coordinator.panels)
        number = order.index(self._panel) + 1 if self._panel in order else "?"
        label = "DMX Universe" if self._field == "uni" else "DMX Address"
        return f"Panel {number} {label}"

    @property
    def available(self) -> bool:
        """While this panel is configured."""
        return super().available and self._entry() is not None

    @property
    def native_value(self) -> float | None:
        """Universe or address of the panel."""
        value = (self._entry() or {}).get(self._field)
        return None if value is None else float(value)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Channels used and the panel's id."""
        return {"length": (self._entry() or {}).get("len"), "panel": self._panel}

    async def async_set_native_value(self, value: float) -> None:
        """Change the panel; a new address moves the panels after it along."""
        number, panel, field = round(value), self._panel, self._field

        def change(
            config: dict[str, Any],
            layout: dict[str, Any],
            panels: list[dict[str, Any]],
        ) -> None:
            mapping = config.setdefault("panel_color_mapping", {})
            if field == "uni":
                mapping[panel]["uni"] = number
                return
            order = _panel_order(config, panels)
            start = order.index(panel)
            mapping[panel]["address"] = max(1, min(number, SACN_UNIVERSE_SIZE))
            for before, after in itertools.pairwise(order[start:]):
                mapping[after]["address"] = int(mapping[before]["address"]) + 3

        await self.coordinator.async_change_dmx(change)


class SkySacnPanelLocate(_SacnEntity, ButtonEntity):
    """Panel Lamp: light one panel up yellow on the SKY (the portal's Locate)."""

    _attr_icon = "mdi:map-marker-radius"
    modes = ("panel_color",)

    def __init__(
        self,
        parent: LaMetricCoordinator,
        coordinator: SkyAppSettingsCoordinator,
        panel: str,
    ) -> None:
        super().__init__(parent, coordinator, f"sacn_panel_{panel}_locate")
        self._panel = panel

    @property
    def name(self) -> str:
        """sACN Panel <n> Locate."""
        order = _panel_order(self._dmx, self.coordinator.panels)
        number = order.index(self._panel) + 1 if self._panel in order else "?"
        return f"Panel {number} Locate"

    async def async_press(self) -> None:
        """Light the panel up."""
        await self.coordinator.async_locate_panel(self._panel)


class SkySacnGroupNumber(_SacnEntity, NumberEntity):
    """Matrix: DMX universe, address or length of one pixel group."""

    _attr_mode = NumberMode.BOX
    _attr_native_step = 1
    modes = ("matrix",)
    LABELS = {"uni": "DMX Universe", "address": "DMX Address", "len": "Length"}

    def __init__(
        self,
        parent: LaMetricCoordinator,
        coordinator: SkyAppSettingsCoordinator,
        index: int,
        field: str,
    ) -> None:
        super().__init__(parent, coordinator, f"sacn_group_{index + 1}_{field}")
        self._index, self._field = index, field
        self._attr_native_min_value = 0 if field == "len" else 1

    def _group(self) -> dict[str, Any] | None:
        groups = (self._dmx.get("matrix_mapping") or {}).get("data_mapping") or []
        group = groups[self._index] if self._index < len(groups) else None
        return group if isinstance(group, dict) else None

    @property
    def name(self) -> str:
        """sACN Pixel Group <n> DMX Universe / DMX Address / Length."""
        return f"Pixel Group {self._index + 1} {self.LABELS[self._field]}"

    @property
    def available(self) -> bool:
        """While the matrix has this group."""
        return super().available and self._group() is not None

    @property
    def native_max_value(self) -> float:
        """Universes up to 63999; a group ends at channel 510."""
        if self._field == "uni":
            return 63999
        if self._field == "len":
            return float(
                SACN_UNIVERSE_SIZE - int((self._group() or {}).get("address") or 0)
            )
        return SACN_UNIVERSE_SIZE

    @property
    def native_value(self) -> float | None:
        """Value in use."""
        value = (self._group() or {}).get(self._field)
        return None if value is None else float(value)

    async def async_set_native_value(self, value: float) -> None:
        """Change the group, as the portal does.

        A new address or length lays out the groups after it again.
        """
        number, index, field = round(value), self._index, self._field

        def change(
            config: dict[str, Any],
            layout: dict[str, Any],
            panels: list[dict[str, Any]],
        ) -> None:
            mapping = config.setdefault("matrix_mapping", {})
            groups = mapping.setdefault("data_mapping", [])
            group = groups[index]
            if field == "uni":
                group["uni"] = number
                return
            if field == "address":
                group["address"] = max(1, min(number, SACN_UNIVERSE_SIZE))
                group["len"] = SACN_UNIVERSE_SIZE - group["address"]
            else:
                limit = SACN_UNIVERSE_SIZE - int(group.get("address") or 0)
                group["len"] = max(0, min(number, limit))
            del groups[index + 1 :]
            _fill_groups(mapping)

        await self.coordinator.async_change_dmx(change)


def sacn_parts(
    parent: LaMetricCoordinator,
    coordinator: SkyAppSettingsCoordinator,
    platform: str,
) -> dict[str, Any]:
    """Per-panel and per-group sACN entities for what the SKY has now.

    ``{unique id key: factory}``; panels and pixel groups come and go, so
    these are added when they appear.
    """
    if not coordinator.offers("sacn"):
        return {}
    p, c = parent, coordinator
    dmx = coordinator.dmx or {}
    panels = _panel_order(dmx, coordinator.panels)
    for listed in coordinator.panels:
        if listed.get("uuid") and str(listed["uuid"]) not in panels:
            panels.append(str(listed["uuid"]))
    groups = (dmx.get("matrix_mapping") or {}).get("data_mapping") or []
    parts: dict[str, Any] = {}
    if platform == "number":
        for uuid in panels:
            for field in ("uni", "address"):
                parts[f"sacn_panel_{uuid}_{field}"] = partial(
                    SkySacnPanelNumber, p, c, uuid, field
                )
        for index in range(len(groups)):
            for field in ("uni", "address", "len"):
                parts[f"sacn_group_{index + 1}_{field}"] = partial(
                    SkySacnGroupNumber, p, c, index, field
                )
    elif platform == "button":
        for uuid in panels:
            parts[f"sacn_panel_{uuid}_locate"] = partial(SkySacnPanelLocate, p, c, uuid)
    return parts


@callback
def async_add_sacn_parts(
    config_entry: Any,
    parent: LaMetricCoordinator,
    coordinator: SkyAppSettingsCoordinator,
    platform: str,
    async_add_entities: Callable[[list[Entity]], None],
) -> None:
    """Add per-panel / per-group sACN entities now and whenever new ones appear.

    Entities of tiles taken away from the SKY are removed.
    """
    known: set[str] = set()

    @callback
    def add_new() -> None:
        parts = sacn_parts(parent, coordinator, platform)
        new = [build() for key, build in parts.items() if key not in known]
        known.update(parts)
        if new:
            async_add_entities(new)

    @callback
    def remove_gone() -> None:
        """Remove the entities of tiles the SKY no longer has."""
        if not coordinator.panels:  # panel list not read: don't guess
            return
        serial = parent.data.serial_number
        keep = {f"{serial}-{key}" for key in sacn_parts(parent, coordinator, platform)}
        registry = er.async_get(parent.hass)
        for entry in er.async_entries_for_config_entry(registry, config_entry.entry_id):
            unique_id = str(entry.unique_id)
            if (
                unique_id.startswith(f"{serial}-sacn_panel_")
                and entry.domain == platform
                and unique_id not in keep
            ):
                registry.async_remove(entry.entity_id)
                known.discard(unique_id.removeprefix(f"{serial}-"))

    @callback
    def update() -> None:
        add_new()
        remove_gone()

    update()
    config_entry.async_on_unload(coordinator.async_add_listener(update))


class SkySacnSwitch(_SkySettingEntity, SwitchEntity):
    """sACN input on or off (the web portal's "Enable")."""

    _attr_icon = "mdi:lan-connect"
    _attr_entity_category = None

    def __init__(
        self,
        parent: LaMetricCoordinator,
        coordinator: SkyAppSettingsCoordinator,
        key: str = "dmx",
    ) -> None:
        """The main switch of the sACN device (named after the device)."""
        super().__init__(parent, coordinator, key)
        if key == "dmx":
            self._attr_device_info = sacn_device_info(parent)

    @property
    def available(self) -> bool:
        """Available once the DMX configuration has been read."""
        return super().available and self.coordinator.dmx is not None

    @property
    def is_on(self) -> bool | None:
        """Whether the SKY listens to sACN."""
        dmx = self.coordinator.dmx
        return None if dmx is None else bool(dmx.get("enabled"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Mode and the shape lamp's channels.

        Activating an app or effect from Home Assistant switches sACN off.
        """
        dmx = self.coordinator.dmx or {}
        mapping = dmx.get("one_color_mapping") or {}
        return {
            "fixture_mode": dmx.get("fixture_mode"),
            "universe": mapping.get("uni"),
            "start_channel": mapping.get("address"),
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable sACN (creates the default configuration if none exists)."""
        await self.coordinator.async_set_dmx_enabled(True)
        self._parent.async_update_listeners()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable sACN; the SKY shows its apps again."""
        await self.coordinator.async_set_dmx_enabled(False)
        self._parent.invalidate_apps()
        self._parent.async_update_listeners()


# Time Server, Timezone, Language and Region ----------------------------------

NTP_PRESETS = {
    "time.google.com": [f"time{n}.google.com" for n in range(1, 5)],
    "pool.ntp.org": [f"{n}.pool.ntp.org" for n in range(4)],
}
NTP_OTHER = "Other"


def _ntp_choice(coordinator: SkyAppSettingsCoordinator) -> str | None:
    """Preset in use, or Other (own servers, or Other just chosen)."""
    servers = _ntp_servers(coordinator)
    if servers is None:
        return None
    preset = next((n for n, s in NTP_PRESETS.items() if s == servers), None)
    if preset is None or coordinator.ntp_other_chosen:
        return NTP_OTHER
    return preset


def _ntp_servers(coordinator: SkyAppSettingsCoordinator) -> list[str] | None:
    servers = (coordinator.clock or {}).get("ntp_servers")
    return [str(s) for s in servers] if isinstance(servers, list) else None


class SkyTimeServer(_SkySettingEntity, SelectEntity):
    """Time server: the web portal's presets, or Other (own servers)."""

    _attr_icon = "mdi:server-network"
    _attr_options = [*NTP_PRESETS, NTP_OTHER]

    @property
    def available(self) -> bool:
        """Once the time settings were read."""
        return super().available and _ntp_servers(self.coordinator) is not None

    @property
    def current_option(self) -> str | None:
        """Preset in use, or Other."""
        return _ntp_choice(self.coordinator)

    async def async_select_option(self, option: str) -> None:
        """Use a preset's servers; Other shows the field for own servers.

        As on the web portal, choosing Other changes nothing on the SKY until
        servers are entered.
        """
        if option == NTP_OTHER:
            self.coordinator.ntp_other_chosen = True
            self.coordinator.async_update_listeners()
            return
        if option not in NTP_PRESETS:
            raise ServiceValidationError(f"{option} is not offered")
        self.coordinator.ntp_other_chosen = False
        if option == _ntp_choice(self.coordinator):
            self.coordinator.async_update_listeners()
            return
        await self.coordinator.async_set_clock(ntp_servers=NTP_PRESETS[option])


class SkyTimeServerOther(_SkySettingEntity, TextEntity):
    """Own time servers, comma-separated (the web portal's "Other")."""

    _attr_icon = "mdi:server-network"
    _attr_native_max = 255

    @property
    def available(self) -> bool:
        """While Other is chosen (as on the web portal)."""
        return super().available and _ntp_choice(self.coordinator) == NTP_OTHER

    @property
    def native_value(self) -> str | None:
        """Servers in use."""
        servers = _ntp_servers(self.coordinator)
        return None if servers is None else ", ".join(servers)

    async def async_set_value(self, value: str) -> None:
        """Use these servers."""
        servers = [s.strip() for s in value.split(",") if s.strip()]
        if not servers:
            raise ServiceValidationError("Enter at least one time server")
        await self.coordinator.async_set_clock(ntp_servers=servers)


class SkyTimezone(_SkySettingEntity, SensorEntity):
    """Timezone of the SKY (read only)."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:map-clock"

    @property
    def available(self) -> bool:
        """Once the time settings were read."""
        return super().available and self.native_value is not None

    @property
    def native_value(self) -> str | None:
        """Timezone in use."""
        zone = (self.coordinator.clock or {}).get("timezone")
        return f"{zone} · {change_hint(self.coordinator)}" if zone else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """The timezone alone, for automations."""
        return {"timezone": (self.coordinator.clock or {}).get("timezone")}


class SkyLocalePart(_SkySettingEntity, SensorEntity):
    """Language or region of the SKY (read only, codes as the SKY has them)."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:translate"

    @property
    def available(self) -> bool:
        """Once language and region were read."""
        return super().available and self.native_value is not None

    def _code(self) -> str | None:
        locale = (self.coordinator.locale or {}).get("locale")
        if not isinstance(locale, str) or not locale:
            return None
        language, _, region = locale.partition("_")
        return language if self._key == "language" else region or None

    @property
    def native_value(self) -> str | None:
        """Language ("en") or region ("DE") in use, and where to change it."""
        code = self._code()
        return f"{code} · {change_hint(self.coordinator)}" if code else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """The code alone, for automations."""
        return {"code": self._code()}


# Privacy ------------------------------------------------------------------------


class SkyAutoUpdate(_SkySettingEntity, SwitchEntity):
    """Automatic software updates."""

    _attr_icon = "mdi:update"

    def _config(self) -> dict[str, Any] | None:
        auto = (self.coordinator.autoupdate or {}).get("auto_update")
        return auto if isinstance(auto, dict) else None

    @property
    def available(self) -> bool:
        """Once the update settings were read."""
        return super().available and self._config() is not None

    @property
    def is_on(self) -> bool | None:
        """Whether updates install automatically."""
        config = self._config()
        return None if config is None else bool(config.get("enabled"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """When updates are installed."""
        return {"time": (self._config() or {}).get("time")}

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Install updates automatically."""
        await self.coordinator.async_set_auto_update(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Don't install updates automatically."""
        await self.coordinator.async_set_auto_update(False)


class SkyPrivacy(_SkySettingEntity, SwitchEntity):
    """Share Device Analytics / Share Crash Reports."""

    _attr_icon = "mdi:shield-account"

    @property
    def _field(self) -> str:
        return (
            "allow_send_stats" if self._key == "share_analytics" else "auto_send_crash"
        )

    @property
    def available(self) -> bool:
        """Crash reports only while analytics are shared (as on the page)."""
        privacy = self.coordinator.privacy
        if not super().available or privacy is None:
            return False
        return self._key == "share_analytics" or bool(privacy.get("allow_send_stats"))

    @property
    def is_on(self) -> bool | None:
        """Whether this is shared."""
        privacy = self.coordinator.privacy
        return None if privacy is None else bool(privacy.get(self._field))

    async def _async_set(self, on: bool) -> None:
        if self._key == "share_analytics":
            await self.coordinator.async_set_privacy(analytics=on)
        else:
            await self.coordinator.async_set_privacy(crashes=on)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Share."""
        await self._async_set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Don't share."""
        await self._async_set(False)


# Shape (read only) ------------------------------------------------------------


def _panel_number(address: Any) -> str:
    """Panel number as the SKY counts them (addresses are hexadecimal)."""
    try:
        return str(int(str(address), 16))
    except ValueError:
        return str(address)


def shape_svg(layout: dict[str, Any], panels: list[dict[str, Any]]) -> str | None:
    """Picture of the panel layout: each panel with its number."""
    structure = layout.get("structure") or {}
    grid = structure.get("triangulated") or structure.get("pixelated") or {}
    shapes = grid.get("panels") or {}
    corners = {
        uuid: [(float(v["x"]), float(v["y"])) for v in panel.get("vertexes") or []]
        for uuid, panel in shapes.items()
        if isinstance(panel, dict)
    }
    corners = {uuid: points for uuid, points in corners.items() if len(points) >= 3}
    if not corners:
        return None
    numbers = {p.get("uuid"): _panel_number(p.get("address")) for p in panels}
    xs = [x for points in corners.values() for x, _ in points]
    ys = [y for points in corners.values() for _, y in points]
    margin = 2.0
    left, top = min(xs) - margin, min(ys) - margin
    width, height = max(xs) - left + margin, max(ys) - top + margin
    scale = 600 / max(width, height)
    parts = []
    for uuid, points in sorted(corners.items(), key=lambda i: numbers.get(i[0], "")):
        path = " ".join(
            f"{(x - left) * scale:.1f},{(y - top) * scale:.1f}" for x, y in points
        )
        cx = sum((x - left) * scale for x, _ in points) / len(points)
        cy = sum((y - top) * scale for _, y in points) / len(points)
        parts.append(
            f'<polygon points="{path}" fill="#2b3240" stroke="#8ab4f8" '
            'stroke-width="3" stroke-linejoin="round"/>'
        )
        if uuid in numbers:
            parts.append(
                f'<text x="{cx:.1f}" y="{cy:.1f}" fill="#e8eaed" font-size="22" '
                'font-family="sans-serif" text-anchor="middle" '
                f'dominant-baseline="central">{escape(numbers[uuid])}</text>'
            )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{width * scale:.0f}" height="{height * scale:.0f}" '
        f'viewBox="0 0 {width * scale:.1f} {height * scale:.1f}">'
        + "".join(parts)
        + "</svg>"
    )


class SkySacnNote(_SkySettingEntity, SensorEntity):
    """On the SKY: whether sACN is on, and where its settings are."""

    _attr_icon = "mdi:lan-connect"
    _attr_entity_category = None

    @property
    def available(self) -> bool:
        """Once the sACN configuration was read."""
        return super().available and self.coordinator.dmx is not None

    @property
    def native_value(self) -> str | None:
        """ "Off" or "On (<mode>)", with the device that has the settings."""
        dmx = self.coordinator.dmx
        if dmx is None:
            return None
        device = f"{self._parent.data.name} {sacn_title(self.coordinator)}"
        if not dmx.get("enabled"):
            return f"Off · settings in device {device}"
        mode = SACN_MODES.get(str(dmx.get("fixture_mode")), dmx.get("fixture_mode"))
        return f"On ({mode}) · settings in device {device}"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """The device with the sACN settings."""
        return {
            "settings_device": f"{self._parent.data.name} "
            f"{sacn_title(self.coordinator)}"
        }


class SkyPrivacyNote(_SkySettingEntity, SensorEntity):
    """Without the web portal login: the Privacy settings are hidden, and how
    to show them."""

    _attr_icon = "mdi:shield-account"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self) -> str:
        """Hidden, and where to log in."""
        return (
            "Hidden · to show and change, log in to the web portal in "
            f"{PORTAL_LOGIN_PATH}"
        )


class SkyShape(_SkySettingEntity, SensorEntity):
    """Whether the SKY recognised its shape; panels and type as details."""

    _attr_icon = "mdi:shape-outline"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def available(self) -> bool:
        """Once the status was read."""
        status = self.coordinator.status or {}
        return super().available and "shape_recognized" in status

    @property
    def native_value(self) -> str | None:
        """Recognised, or Not recognised and where to check it."""
        status = self.coordinator.status or {}
        if "shape_recognized" not in status:
            return None
        details = "more info → Details"
        if status["shape_recognized"]:
            return f"Recognised · {details}"
        host = getattr(self.coordinator.api, "host", None)
        portal = f"the web portal at http://{host}" if host else "the web portal"
        return f"Not recognised · check it in the LaMetric app or {portal} · {details}"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Panels, their type and the layout's shape match."""
        layout = self.coordinator.layout or {}
        panels = self.coordinator.panels
        return {
            "recognised": (self.coordinator.status or {}).get("shape_recognized"),
            "panels": len(panels),
            "panel_types": sorted(
                {str(p.get("type")) for p in panels if p.get("type")}
            ),
            "shape_match": layout.get("shape_match"),
        }


class SkyShapeLayout(_SkySettingEntity, ImageEntity):
    """Picture of the SKY's panel layout, with the panel numbers."""

    _attr_icon = "mdi:shape-outline"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_content_type = "image/svg+xml"

    def __init__(
        self,
        parent: LaMetricCoordinator,
        coordinator: SkyAppSettingsCoordinator,
        key: str,
    ) -> None:
        _SkySettingEntity.__init__(self, parent, coordinator, key)
        ImageEntity.__init__(self, parent.hass)
        self._picture: str | None = None
        self._picture_key: str | None = None
        self._update_picture()

    def _update_picture(self) -> None:
        layout, panels = self.coordinator.layout or {}, self.coordinator.panels
        key = hashlib.sha1(
            json.dumps([layout.get("structure"), panels], sort_keys=True).encode()
        ).hexdigest()
        if key == self._picture_key:
            return
        self._picture_key = key
        self._picture = shape_svg(layout, panels)
        self._attr_image_last_updated = dt_util.utcnow()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._update_picture()
        super()._handle_coordinator_update()

    @property
    def available(self) -> bool:
        """Once the layout was read."""
        return super().available and self._picture is not None

    async def async_image(self) -> bytes | None:
        """The picture (SVG)."""
        return None if self._picture is None else self._picture.encode()


# Which entities each control of the device's page becomes ---------------------


def device_setting_entities(
    parent: LaMetricCoordinator,
    coordinator: SkyAppSettingsCoordinator,
    platform: str,
) -> list[Entity]:
    """Entities for the controls the device's settings page lists."""
    p, c = parent, coordinator
    builders: dict[str, dict[str, list[Any]]] = {
        "text_style": {
            "select": [lambda: SkyTextAnimation(p, c, "text_animation")],
            "number": [lambda: SkyTextSpeed(p, c, "text_speed")],
        },
        "screen_saver_sleep_mode": {
            "select": [lambda: SkySleepMode(p, c, "sleep_mode")],
            "time": [
                lambda: SkySleepTime(p, c, "sleep_start", "start"),
                lambda: SkySleepTime(p, c, "sleep_end", "end"),
            ],
        },
        "device_sharing": (
            {"switch": [lambda: SkyDeviceSharingSwitch(p, c, "device_sharing")]}
            if coordinator.portal_login
            else {"sensor": [lambda: SkyDeviceSharing(p, c, "device_sharing")]}
        ),
        "sacn": {
            "sensor": [lambda: SkySacnNote(p, c, "sacn_note")],
            "switch": [
                lambda: SkySacnSwitch(p, c),  # on the sACN device
                lambda: SkySacnSwitch(p, c, "sacn_switch"),  # on the SKY
            ],
            "select": [
                lambda key=key: SkySacnSelect(p, c, key)
                for key in ("sacn_mode", "sacn_effect", "sacn_pixel", "sacn_direction")
            ],
            "number": [
                lambda: SkySacnNumber(p, c, "sacn_universe"),
                lambda: SkySacnNumber(p, c, "sacn_address"),
                lambda: SkySacnMatrixSize(p, c, "sacn_matrix_columns"),
                lambda: SkySacnMatrixSize(p, c, "sacn_matrix_rows"),
            ],
        },
        "time_source": {
            "select": [lambda: SkyTimeServer(p, c, "time_server")],
            "text": [lambda: SkyTimeServerOther(p, c, "time_server_other")],
        },
        "locale_timezone": {"sensor": [lambda: SkyTimezone(p, c, "timezone")]},
        "locale_region": {
            "sensor": [
                lambda: SkyLocalePart(p, c, "language"),
                lambda: SkyLocalePart(p, c, "region"),
            ]
        },
        "layout_shape": {
            "sensor": [lambda: SkyShape(p, c, "shape")],
            "image": [lambda: SkyShapeLayout(p, c, "shape_layout")],
        },
        "privacy": {
            "switch": [
                lambda: SkyPrivacy(p, c, "share_analytics"),
                lambda: SkyPrivacy(p, c, "share_crashes"),
            ]
        },
    }
    entities: list[Entity] = [
        build()
        for page_class, platforms in builders.items()
        if coordinator.offers(page_class)
        for build in platforms.get(platform, [])
    ]
    if platform == "sensor" and privacy_note_wanted(coordinator):
        entities.append(SkyPrivacyNote(p, c, "privacy_note"))
    return entities
