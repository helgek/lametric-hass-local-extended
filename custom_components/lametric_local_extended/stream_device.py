"""The "SKY Effects" device: templates, output and live controls of effects.

A device below the SKY, like the apps / effects: choose a template (or
"Off") and where effects are shown (Auto, Stream, sACN), change the clock,
waves, sparkle, angle and wave duration of the running effect live, see what
started it. The streaming mask and the previews live here as well.
"""

from __future__ import annotations

from typing import Any, Final

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.components.button import ButtonEntity
from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_EFFECT,
    ATTR_RGB_COLOR,
    ColorMode,
    LightEntity,
    LightEntityFeature,
)
from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.components.select import SelectEntity
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.components.switch import SwitchEntity
from homeassistant.components.text import TextEntity
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo

from .color_presets import COLOR_PRESETS, number_labels, plain_name
from .const import CONF_ICON_LIBRARY, DOMAIN, LOGGER
from .coordinator import LaMetricCoordinator
from .entity import LaMetricEntity
from .sky_animations import ALL_PATTERNS, ANIMATIONS, DIRECTIONS, PATTERNS
from .sky_gif import GIF_FITS
from .sky_motion import WAVE_COUNT, WAVE_SECONDS
from .sky_pixels import TEXT_DIRECTIONS
from .stream_templates import TEMPLATE_OFF, TEMPLATES

SETTINGS_KEY: Final = "_settings"  # not a template: music player, last template
DEFAULT_TEMPLATE: Final = "Starry sky"
COLOR_SLOTS: Final = 19  # as the apps: 1-10 enabled, 11-19 disabled
COLOR_SLOTS_ENABLED: Final = 10

STREAM_DEVICE_SUFFIX: Final = "stream"

CLOCK_COLORS: Final[dict[str, tuple[int, int, int] | None]] = {
    "Auto": None,
    "White": (255, 255, 255),
    "Warm white": (255, 190, 110),
    "Amber": (255, 110, 0),
    "Red": (255, 0, 0),
    "Green": (0, 220, 80),
    "Blue": (60, 120, 255),
    "Pink": (255, 40, 150),
    "Dim amber": (70, 25, 0),
}
CLOCK_CUSTOM: Final = "Custom"

# Long lists are numbered in the dropdown as the apps' styles and presets
# ("07 Break"); a plain name is still accepted.
TEMPLATE_LABELS: Final = dict(
    zip(number_labels(list(TEMPLATES)), TEMPLATES, strict=True)
)
LABEL_OF_TEMPLATE: Final = {name: label for label, name in TEMPLATE_LABELS.items()}


def template_name(option: str) -> str:
    """The template of a dropdown option (numbered or plain)."""
    return TEMPLATE_LABELS.get(option, plain_name(option))


def stream_device_info(
    hass: HomeAssistant, coordinator: LaMetricCoordinator
) -> DeviceInfo:
    """The "SKY Effects" device, connected via the SKY (created first if needed)."""
    serial = coordinator.data.serial_number
    entry_id = coordinator.config_entry.entry_id if coordinator.config_entry else None
    parent_id = None
    area_name = None
    parent = None
    if entry_id is not None:
        try:
            parent = dr.async_get(hass).async_get_or_create(
                config_entry_id=entry_id, identifiers={(DOMAIN, serial)}
            )
        except HomeAssistantError as error:  # entry not (yet) known
            LOGGER.debug("SKY device for the stream device not found: %s", error)
    if parent is not None:
        parent_id = parent.id
        if parent.area_id and (
            area := ar.async_get(hass).async_get_area(parent.area_id)
        ):
            area_name = area.name
    info = DeviceInfo(
        identifiers={(DOMAIN, f"{serial}-{STREAM_DEVICE_SUFFIX}")},
        name=f"{coordinator.data.name} Effects",
        manufacturer="LaMetric Inc.",
        model="SKY effects",
    )
    if parent_id is not None:
        info.via_device_id = parent_id
    if area_name is not None:
        info.suggested_area = area_name
    return info


def _plain(value: Any) -> Any:
    """An option as stored (JSON): motion (name, options) as one object."""
    if isinstance(value, tuple) and len(value) == 2 and isinstance(value[1], dict):
        return {"effect": value[0], **value[1]}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    if isinstance(value, dict):
        return {key: _plain(item) for key, item in value.items()}
    return value


def stream_settings(coordinator: LaMetricCoordinator) -> dict[str, Any]:
    """Settings of the stream device that are no template (kept)."""
    return coordinator.stream_custom.setdefault(SETTINGS_KEY, {})


class StreamEntity(LaMetricEntity):
    """An entity of the "SKY Effects" device."""

    _key: str = ""

    def __init__(self, hass: HomeAssistant, coordinator: LaMetricCoordinator) -> None:
        """Attach to the stream device."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.data.serial_number}-stream_{self._key}"
        self._attr_translation_key = f"stream_{self._key}"
        self._attr_device_info = stream_device_info(hass, coordinator)

    @property
    def _light(self) -> Any:
        light = self.coordinator.stream_light
        if light is None:
            raise HomeAssistantError("The SKY's light is not ready yet")
        return light

    @property
    def _renderer(self) -> Any:
        """The renderer of the running effect (stream or sACN), or None."""
        return getattr(self.coordinator.stream_light, "active_renderer", None)

    @property
    def _running(self) -> bool:
        return self.coordinator.effect_active and self._renderer is not None

    @property
    def _controls(self) -> dict[str, Any]:
        return self.coordinator.stream_controls


class _LiveControl(StreamEntity):
    """Available while the renderer runs (Configuration on the device page)."""

    _attr_entity_category = EntityCategory.CONFIG

    @property
    def available(self) -> bool:
        """Only a running renderer can be changed."""
        return super().available and self._running

    async def _update(self, **options: Any) -> None:
        """Change the running stream and keep the change for its template."""
        await self._light._async_update_effect(**options)  # noqa: SLF001
        template = self.coordinator.stream_template
        if template in TEMPLATES:
            custom = self.coordinator.stream_custom.setdefault(template, {})
            for key, value in options.items():
                custom[key] = _plain(value)
            self.coordinator.save_stream_custom()

    def _effect_value(self, option: str) -> Any:
        """The running effect's current value of an option (None if unknown)."""
        renderer = self._renderer
        return getattr(getattr(renderer, "effect", None), option, None)

    def _effect_takes(self, option: str) -> bool:
        renderer = self._renderer
        effect = getattr(renderer, "effect", None)
        return option in getattr(effect, "OPTIONS", ())

    @property
    def _options(self) -> dict[str, Any]:
        return self._controls.get("options") or {}


class StreamTemplateSelect(StreamEntity, SelectEntity):
    """Choose a stream template; "Off" stops the stream."""

    _key = "template"
    _attr_icon = "mdi:palette-swatch-variant"
    _attr_options = [TEMPLATE_OFF, *TEMPLATE_LABELS]

    @property
    def current_option(self) -> str | None:
        """The template running, "Off" without a stream, None for other streams."""
        if not self.coordinator.effect_active:
            return TEMPLATE_OFF
        return LABEL_OF_TEMPLATE.get(self.coordinator.stream_template or "")

    async def async_select_option(self, option: str) -> None:
        """Start the template (or stop the stream)."""
        name = option if option == TEMPLATE_OFF else template_name(option)
        await self._light.async_start_template(name)


OUTPUT_OPTIONS: Final = {"Auto": "auto", "Stream": "stream", "sACN": "sacn"}


class StreamOutputSelect(StreamEntity, SelectEntity):
    """Where effects are shown: Auto (by the effect), Stream or sACN.

    A running template starts again with the new output.
    """

    _key = "output"
    _attr_icon = "mdi:video-input-component"
    _attr_options = list(OUTPUT_OPTIONS)

    @property
    def current_option(self) -> str:
        """The output chosen."""
        value = stream_settings(self.coordinator).get("output", "auto")
        return next((k for k, v in OUTPUT_OPTIONS.items() if v == value), "Auto")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Where the running effect is shown now."""
        return {"active_output": self.coordinator.effect_output}

    async def async_select_option(self, option: str) -> None:
        """Keep the output; start a running template again with it."""
        stream_settings(self.coordinator)["output"] = OUTPUT_OPTIONS[option]
        self.coordinator.save_stream_custom()
        template = self.coordinator.stream_template
        if self.coordinator.effect_active and template in TEMPLATES:
            await self._light.async_start_template(
                template, self.coordinator.stream_source or "template"
            )
        self.coordinator.async_update_listeners()


class StreamClockColorSelect(_LiveControl, SelectEntity):
    """Colour of the clock of the running stream."""

    _key = "clock_color"
    _attr_icon = "mdi:clock-digital"
    _attr_options = [*CLOCK_COLORS, CLOCK_CUSTOM]

    @property
    def current_option(self) -> str | None:
        """The named colour, "Auto" for the clock following the brightness.

        "Custom" for a colour set with the Clock colour light.
        """
        color = self._controls.get("clock_color")
        if color is None:
            return "Auto"
        for name, value in CLOCK_COLORS.items():
            if value is not None and tuple(value) == tuple(color):
                return name
        return CLOCK_CUSTOM

    async def async_select_option(self, option: str) -> None:
        """Show the clock in that colour (Custom: keep or white)."""
        if option == CLOCK_CUSTOM:
            color = self._controls.get("clock_color") or (255, 255, 255)
            await self._update(clock=True, clock_color=tuple(color))
            return
        color = CLOCK_COLORS[option]
        renderer = self._renderer
        if color is None:
            if renderer is not None:
                renderer.reset_clock_color()
            self._controls["clock_color"] = None
            await self._update(clock=True)
            return
        await self._update(clock=True, clock_color=color)


class StreamClockColorLight(_LiveControl, LightEntity):
    """Any colour for the clock (colour picker); off: Auto."""

    _key = "clock_rgb"
    _attr_icon = "mdi:clock-digital"
    _attr_color_mode = ColorMode.RGB
    _attr_supported_color_modes = {ColorMode.RGB}

    @property
    def is_on(self) -> bool:
        """A fixed colour (not Auto)."""
        return self._controls.get("clock_color") is not None

    @property
    def rgb_color(self) -> tuple[int, int, int] | None:
        """The clock's colour."""
        color = self._controls.get("clock_color")
        if color is None:
            return None
        return (int(color[0]), int(color[1]), int(color[2]))

    @property
    def brightness(self) -> int | None:
        """Shown as part of the colour."""
        return 255 if self.is_on else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Show the clock in this colour."""
        rgb = list(kwargs.get(ATTR_RGB_COLOR) or self.rgb_color or (255, 255, 255))
        if ATTR_BRIGHTNESS in kwargs:
            rgb = [round(c * kwargs[ATTR_BRIGHTNESS] / 255) for c in rgb]
        await self._update(clock=True, clock_color=tuple(rgb))

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Back to Auto (the clock follows the brightness)."""
        renderer = self._renderer
        if renderer is not None:
            renderer.reset_clock_color()
        self._controls["clock_color"] = None
        await self._update(clock=True)


class _StreamSwitch(_LiveControl, SwitchEntity):
    """A part of the running stream, on or off."""

    _control = ""

    @property
    def is_on(self) -> bool:
        """Whether the part is shown."""
        return bool(self._controls.get(self._control))


class StreamClockSwitch(_StreamSwitch):
    """The clock over the stream."""

    _key = "clock"
    _control = "clock"
    _attr_icon = "mdi:clock-outline"

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Show the clock."""
        await self._update(clock=True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Hide the clock."""
        await self._update(clock=False)


class StreamWavesSwitch(_StreamSwitch):
    """Waves travelling over the stream."""

    _key = "waves"
    _control = "waves"
    _attr_icon = "mdi:waves"

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Start the waves (along the gradient's angle)."""
        options: dict[str, Any] = {
            "wave_count": WAVE_COUNT,
            "wave_seconds": self._controls.get("wave_seconds") or WAVE_SECONDS,
        }
        if (angle := self._controls.get("gradient_angle")) is not None:
            options["gradient_angle"] = angle
        await self._update(motion=("waves", options))

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Stop the waves."""
        await self._update(motion=None)


class StreamSparkleSwitch(_StreamSwitch):
    """Pixels fading in and out (sparkle)."""

    _key = "sparkle"
    _control = "sparkle"
    _attr_icon = "mdi:shimmer"

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Let the pixels sparkle."""
        await self._update(
            fading_pixels={
                "smooth": True,
                "pixel_fill": 1.0,
                "fade_speed": 0.008,
                "pixel_base": 0.2,
            }
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Stop the sparkle."""
        await self._update(fading_pixels=None)


class StreamAngleNumber(_LiveControl, NumberEntity):
    """Direction of the gradient (and of the waves)."""

    _key = "angle"
    _attr_icon = "mdi:angle-acute"
    _attr_native_min_value = 0
    _attr_native_max_value = 360
    _attr_native_step = 5
    _attr_mode = NumberMode.SLIDER
    _attr_native_unit_of_measurement = "°"

    @property
    def available(self) -> bool:
        """Only gradients have an angle."""
        return super().available and self._controls.get("effect") == "gradient"

    @property
    def native_value(self) -> float | None:
        """The angle in degrees."""
        value = self._controls.get("gradient_angle")
        return None if value is None else float(value)

    async def async_set_native_value(self, value: float) -> None:
        """Turn the gradient (and the waves with it)."""
        options: dict[str, Any] = {"gradient_angle": float(value)}
        if self._controls.get("waves"):
            options["motion"] = (
                "waves",
                {
                    "gradient_angle": float(value),
                    "wave_count": WAVE_COUNT,
                    "wave_seconds": self._controls.get("wave_seconds") or WAVE_SECONDS,
                },
            )
        await self._update(**options)


class StreamWaveDurationNumber(_LiveControl, NumberEntity):
    """How long one wave takes to pass (lower = faster)."""

    _key = "wave_duration"
    _attr_icon = "mdi:timer-sand"
    _attr_native_min_value = 1
    _attr_native_max_value = 30
    _attr_native_step = 0.5
    _attr_mode = NumberMode.SLIDER
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS

    @property
    def available(self) -> bool:
        """Only while waves run."""
        return super().available and bool(self._controls.get("waves"))

    @property
    def native_value(self) -> float | None:
        """Seconds per wave."""
        value = self._controls.get("wave_seconds")
        return float(value) if value is not None else WAVE_SECONDS

    async def async_set_native_value(self, value: float) -> None:
        """Change the wave speed."""
        options: dict[str, Any] = {"wave_count": WAVE_COUNT, "wave_seconds": value}
        if (angle := self._controls.get("gradient_angle")) is not None:
            options["gradient_angle"] = angle
        self._controls["wave_seconds"] = value
        await self._update(motion=("waves", options))


class StreamSourceSensor(StreamEntity, SensorEntity):
    """What started the stream: template, script, music, night, ..."""

    _key = "source"
    _attr_icon = "mdi:source-branch"

    @property
    def native_value(self) -> str:
        """The source, "off" without a stream."""
        if not self.coordinator.effect_active:
            return "off"
        return self.coordinator.stream_source or "other"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Template and effect of the stream."""
        return {
            "template": self.coordinator.stream_template,
            "effect": self._controls.get("effect"),
            "colors": self._controls.get("colors"),
        }

    @property
    def available(self) -> bool:
        """Always: it also tells that nothing streams."""
        return self.coordinator.last_update_success or self.coordinator.effect_active


OUTPUT_STATES: Final = ["off", "stream", "sacn"]


class StreamActiveOutputSensor(StreamEntity, SensorEntity):
    """Where the running effect is shown now: off, stream or sACN."""

    _key = "active_output"
    _attr_icon = "mdi:video-input-component"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = OUTPUT_STATES

    @property
    def native_value(self) -> str:
        """sacn, stream or off."""
        if self.coordinator.effect_output == "sacn":
            return "sacn"
        return "stream" if self.coordinator.streaming else "off"

    @property
    def available(self) -> bool:
        """Always: it also tells that nothing runs."""
        return self.coordinator.last_update_success or self.coordinator.effect_active


def stream_selects(
    hass: HomeAssistant, coordinator: LaMetricCoordinator
) -> list[SelectEntity]:
    """Selects of the stream device."""
    return [
        StreamTemplateSelect(hass, coordinator),
        StreamOutputSelect(hass, coordinator),
        StreamClockColorSelect(hass, coordinator),
        StreamMusicPlayerSelect(hass, coordinator),
        StreamLevelModeSelect(hass, coordinator),
        StreamFlameColorSelect(hass, coordinator),
        StreamPatternSelect(hass, coordinator),
        StreamFitSelect(hass, coordinator),
        StreamDirectionSelect(hass, coordinator),
        StreamTextDirectionSelect(hass, coordinator),
        StreamColorPresetSelect(hass, coordinator),
        StreamPreviewSelect(hass, coordinator),
    ]


def stream_switches(
    hass: HomeAssistant, coordinator: LaMetricCoordinator
) -> list[SwitchEntity]:
    """Switches of the stream device."""
    return [
        StreamClockSwitch(hass, coordinator),
        StreamWavesSwitch(hass, coordinator),
        StreamSparkleSwitch(hass, coordinator),
    ]


def stream_numbers(
    hass: HomeAssistant, coordinator: LaMetricCoordinator
) -> list[NumberEntity]:
    """Numbers of the stream device."""
    return [
        StreamAngleNumber(hass, coordinator),
        StreamWaveDurationNumber(hass, coordinator),
        StreamSpeedNumber(hass, coordinator),
        StreamTransitionNumber(hass, coordinator),
        StreamLevelNumber(hass, coordinator),
        StreamBeatNumber(hass, coordinator),
        StreamIconNumber(hass, coordinator),
        StreamFlameHeightNumber(hass, coordinator),
        StreamIntensityNumber(hass, coordinator),
        StreamSparksNumber(hass, coordinator),
        StreamTextPositionNumber(hass, coordinator),
        StreamTextSizeNumber(hass, coordinator),
        StreamDensityNumber(hass, coordinator),
        StreamSizeNumber(hass, coordinator),
        StreamWindNumber(hass, coordinator),
    ]


# ---------------------------------------------------------------------------
# standard parts (as the apps / effects have them)


class StreamActiveSensor(StreamEntity, BinarySensorEntity):
    """On while the SKY streams."""

    _key = "active"
    _attr_device_class = BinarySensorDeviceClass.RUNNING

    @property
    def is_on(self) -> bool:
        """Whether an effect runs (stream or sACN)."""
        return bool(self.coordinator.effect_active)


class StreamStartButton(StreamEntity, ButtonEntity):
    """Start the template chosen last (Starry sky at first)."""

    _key = "start"
    _attr_icon = "mdi:play-circle-outline"

    async def async_press(self) -> None:
        """Start the stream."""
        template = stream_settings(self.coordinator).get("last_template")
        await self._light.async_start_template(
            template if template in TEMPLATES else DEFAULT_TEMPLATE
        )


class StreamStopButton(StreamEntity, ButtonEntity):
    """Stop the stream: the SKY shows its apps again."""

    _key = "stop"
    _attr_icon = "mdi:stop-circle-outline"

    async def async_press(self) -> None:
        """Stop the stream."""
        await self._light.async_start_template(TEMPLATE_OFF)


class StreamResetButton(StreamEntity, ButtonEntity):
    """Forget the changes of the running template (its own look again)."""

    _attr_entity_category = EntityCategory.CONFIG

    _key = "reset"
    _attr_icon = "mdi:restore"

    @property
    def available(self) -> bool:
        """Only for a running template."""
        return super().available and self.coordinator.stream_template in TEMPLATES

    async def async_press(self) -> None:
        """Drop the changes and start the template again."""
        template = self.coordinator.stream_template
        if template not in TEMPLATES:
            return
        self.coordinator.stream_custom.pop(template, None)
        self.coordinator.save_stream_custom()
        source = self.coordinator.stream_source or "template"
        await self._light.async_start_template(template, source)


class StreamLight(StreamEntity, LightEntity):
    """The stream as a light: on = a template runs, effect = the template."""

    _key = "light"
    _attr_icon = "mdi:led-strip-variant"
    _attr_color_mode = ColorMode.BRIGHTNESS
    _attr_supported_color_modes = {ColorMode.BRIGHTNESS}
    _attr_supported_features = LightEntityFeature.EFFECT
    _attr_effect_list = list(TEMPLATES)

    @property
    def is_on(self) -> bool:
        """An effect runs (stream or sACN)."""
        return bool(self.coordinator.effect_active)

    @property
    def effect(self) -> str | None:
        """The template."""
        return self.coordinator.stream_template if self.is_on else None

    @property
    def brightness(self) -> int | None:
        """The SKY's brightness."""
        return getattr(self.coordinator.stream_light, "brightness", None)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Start a template (the one given, the running or the last one)."""
        if ATTR_BRIGHTNESS in kwargs:
            await self._light.async_turn_on(brightness=kwargs[ATTR_BRIGHTNESS])
        template = kwargs.get(ATTR_EFFECT)
        if template is None and self.is_on and ATTR_BRIGHTNESS in kwargs:
            return  # only the brightness
        if template is None:
            last = stream_settings(self.coordinator).get("last_template")
            template = last if last in TEMPLATES else DEFAULT_TEMPLATE
        await self._light.async_start_template(template)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Stop the stream."""
        await self._light.async_start_template(TEMPLATE_OFF)


class StreamMusicPlayerSelect(StreamEntity, SelectEntity):
    """The player whose music the music templates follow (automations read it)."""

    _attr_entity_category = EntityCategory.CONFIG

    _key = "music_player"
    _attr_icon = "mdi:speaker"

    @property
    def options(self) -> list[str]:
        """Every media player of Home Assistant."""
        players = sorted(self.hass.states.async_entity_ids("media_player"))
        current = stream_settings(self.coordinator).get("music_player")
        if current and current not in players:
            players.insert(0, current)
        return players or ["none"]

    @property
    def current_option(self) -> str | None:
        """The chosen player (media_player.spotify until one is chosen)."""
        chosen = stream_settings(self.coordinator).get("music_player")
        if chosen:
            return str(chosen)
        return (
            "media_player.spotify" if "media_player.spotify" in self.options else None
        )

    async def async_select_option(self, option: str) -> None:
        """Keep the choice."""
        stream_settings(self.coordinator)["music_player"] = option
        self.coordinator.save_stream_custom()
        self.async_write_ha_state()


# ---------------------------------------------------------------------------
# changing the look (kept per template)


class StreamColorLight(_LiveControl, LightEntity):
    """One colour of the running stream (gradient stop, zone, text, ...)."""

    _attr_color_mode = ColorMode.RGB
    _attr_supported_color_modes = {ColorMode.RGB}

    def __init__(
        self, hass: HomeAssistant, coordinator: LaMetricCoordinator, slot: int
    ) -> None:
        """Colour number slot + 1."""
        self._slot = slot
        self._key = f"color_{slot + 1}"
        super().__init__(hass, coordinator)
        self._attr_translation_key = "stream_color"
        self._attr_translation_placeholders = {"number": str(slot + 1)}
        self._attr_entity_registry_enabled_default = slot < COLOR_SLOTS_ENABLED

    @property
    def _colors(self) -> list[list[int]]:
        return [list(color) for color in (self._controls.get("colors") or [])]

    @property
    def available(self) -> bool:
        """For effects with colours."""
        return super().available and self._effect_takes("colors")

    @property
    def is_on(self) -> bool:
        """The stream has this many colours."""
        return self._slot < len(self._colors)

    @property
    def rgb_color(self) -> tuple[int, int, int] | None:
        """The colour."""
        colors = self._colors
        if self._slot >= len(colors):
            return None
        r, g, b = colors[self._slot]
        return (int(r), int(g), int(b))

    @property
    def brightness(self) -> int | None:
        """Shown as part of the colour."""
        return 255 if self.is_on else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Set (or add) this colour."""
        colors = self._colors
        rgb = list(kwargs.get(ATTR_RGB_COLOR) or self.rgb_color or (255, 255, 255))
        if ATTR_BRIGHTNESS in kwargs:
            factor = kwargs[ATTR_BRIGHTNESS] / 255
            rgb = [round(channel * factor) for channel in rgb]
        while len(colors) <= self._slot:
            colors.append(rgb)
        colors[self._slot] = rgb
        await self._update(colors=[tuple(color) for color in colors])

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Remove this colour (a gradient keeps two)."""
        colors = self._colors
        least = 2 if self._controls.get("effect") == "gradient" else 1
        if self._slot >= len(colors) or len(colors) <= least:
            raise HomeAssistantError(f"The stream needs at least {least} colours")
        del colors[self._slot]
        await self._update(colors=[tuple(color) for color in colors])


PRESET_CUSTOM: Final = "Custom"


class StreamColorPresetSelect(_LiveControl, SelectEntity):
    """Colour palettes (numbered, as the apps' "Colors preset: palettes").

    Choosing one sets the effect's colours; "Custom" while they differ.
    """

    _key = "color_preset"
    _attr_icon = "mdi:palette"
    _attr_options = [PRESET_CUSTOM, *COLOR_PRESETS]

    @property
    def available(self) -> bool:
        """For effects with colours."""
        return super().available and self._effect_takes("colors")

    @property
    def current_option(self) -> str | None:
        """The palette the colours are, else Custom."""
        colors = [tuple(c) for c in (self._controls.get("colors") or [])]
        for name, values in COLOR_PRESETS.items():
            if [_hex_rgb(v) for v in values] == colors:
                return name
        return PRESET_CUSTOM

    async def async_select_option(self, option: str) -> None:
        """Use the palette's colours."""
        if option == PRESET_CUSTOM:
            return
        colors = [_hex_rgb(v) for v in COLOR_PRESETS[option]]
        if self._controls.get("effect") == "gradient" and len(colors) < 2:
            colors = colors * 2
        await self._update(colors=colors)


def _hex_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


class StreamBackgroundLight(_LiveControl, LightEntity):
    """Background colour of the pixel effects (text, rain, ...)."""

    _key = "background"
    _attr_color_mode = ColorMode.RGB
    _attr_supported_color_modes = {ColorMode.RGB}

    @property
    def available(self) -> bool:
        """For effects with a background."""
        return super().available and self._effect_takes("background")

    @property
    def is_on(self) -> bool:
        """A background that is not black."""
        return any(self.rgb_color or (0, 0, 0))

    @property
    def rgb_color(self) -> tuple[int, int, int] | None:
        """The background colour."""
        color = self._options.get("background") or (0, 0, 0)
        return (int(color[0]), int(color[1]), int(color[2]))

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Set the background."""
        rgb = list(kwargs.get(ATTR_RGB_COLOR) or self.rgb_color or (0, 0, 40))
        if ATTR_BRIGHTNESS in kwargs:
            rgb = [round(c * kwargs[ATTR_BRIGHTNESS] / 255) for c in rgb]
        await self._update(background=tuple(rgb))

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Black background."""
        await self._update(background=(0, 0, 0))


class StreamText(_LiveControl, TextEntity):
    """Text of the Text template."""

    _key = "text"
    _attr_icon = "mdi:format-text"
    _attr_native_max = 200

    @property
    def available(self) -> bool:
        """For the text effect."""
        return super().available and self._effect_takes("text")

    @property
    def native_value(self) -> str | None:
        """The text."""
        return str(self._options.get("text", ""))

    async def async_set_value(self, value: str) -> None:
        """Show another text."""
        await self._update(text=value)


class _OptionNumber(_LiveControl, NumberEntity):
    """A number option of the running effect."""

    _option = ""
    _takes = ""
    _default: float = 0
    _scale: float = 1  # shown value = option * scale
    _attr_mode = NumberMode.SLIDER

    @property
    def available(self) -> bool:
        """For effects with this option."""
        return super().available and self._effect_takes(self._takes or self._option)

    @property
    def native_value(self) -> float | None:
        """The value (the running effect's own default until changed)."""
        value = self._options.get(self._option)
        if value is None:
            value = self._effect_value(self._option)
        if not isinstance(value, int | float):
            value = self._default
        return float(value) * self._scale

    async def async_set_native_value(self, value: float) -> None:
        """Change the option."""
        await self._update(**{self._option: value / self._scale})


class StreamSpeedNumber(_OptionNumber):
    """Speed of text and animations (1 = normal)."""

    _key = "speed"
    _option = "speed"
    _default = 1.0
    _attr_icon = "mdi:speedometer"
    _attr_native_min_value = 0.05
    _attr_native_max_value = 5
    _attr_native_step = 0.05


class StreamTransitionNumber(_OptionNumber):
    """How long colour changes take."""

    _key = "transition"
    _option = "transition"
    _default = 1.0
    _attr_icon = "mdi:transition"
    _attr_native_min_value = 0
    _attr_native_max_value = 30
    _attr_native_step = 0.5
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS


class StreamLevelNumber(_OptionNumber):
    """Level of the Level template."""

    _key = "level"
    _option = "level"
    _default = 0.5
    _scale = 100
    _attr_icon = "mdi:equalizer"
    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE


class StreamBeatNumber(_OptionNumber):
    """Beat of the Level template."""

    _key = "bpm"
    _option = "bpm"
    _default = 110
    _attr_icon = "mdi:metronome"
    _attr_native_min_value = 30
    _attr_native_max_value = 240
    _attr_native_step = 1
    _attr_native_unit_of_measurement = "bpm"


class StreamIconNumber(_OptionNumber):
    """Icon (id of the icon library) before the text; 0 = none."""

    _key = "icon"
    _option = "icon"
    _takes = "icon_image"
    _attr_icon = "mdi:emoticon-outline"
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 0
    _attr_native_max_value = 999999
    _attr_native_step = 1

    @property
    def available(self) -> bool:
        """Only with the icon library (Configure: search the icon gallery)."""
        entry = self.coordinator.config_entry
        return (
            super().available
            and entry is not None
            and bool(entry.options.get(CONF_ICON_LIBRARY))
        )

    async def async_set_native_value(self, value: float) -> None:
        """Show this icon (0: none)."""
        await self._update(icon=int(value) if value else None)


def stream_lights(
    hass: HomeAssistant, coordinator: LaMetricCoordinator
) -> list[LightEntity]:
    """Lights of the stream device."""
    return [
        StreamLight(hass, coordinator),
        StreamClockColorLight(hass, coordinator),
        *(StreamColorLight(hass, coordinator, slot) for slot in range(COLOR_SLOTS)),
        StreamBackgroundLight(hass, coordinator),
    ]


def stream_buttons(
    hass: HomeAssistant, coordinator: LaMetricCoordinator
) -> list[ButtonEntity]:
    """Buttons of the stream device."""
    return [
        StreamStartButton(hass, coordinator),
        StreamStopButton(hass, coordinator),
        StreamResetButton(hass, coordinator),
        StreamStartPreviewButton(hass, coordinator),
    ]


# ---------------------------------------------------------------------------
# layout and fire options


class _OptionSelect(_LiveControl, SelectEntity):
    """A choice option of the running effect."""

    _option = ""
    _default = ""

    @property
    def available(self) -> bool:
        """For effects with this option."""
        return super().available and self._effect_takes(self._option)

    @property
    def current_option(self) -> str | None:
        """The choice."""
        value = self._options.get(self._option) or self._effect_value(self._option)
        return str(value) if value in self.options else self._default

    async def async_select_option(self, option: str) -> None:
        """Change it."""
        await self._update(**{self._option: option})


class StreamLevelModeSelect(_OptionSelect):
    """How the Level bars follow the panels."""

    _key = "level_mode"
    _option = "level_mode"
    _default = "panels"
    _attr_icon = "mdi:view-column"
    _attr_options = ["panels", "columns", "canvas"]


class StreamFlameColorSelect(_OptionSelect):
    """Ready flame colours (as the fireplace has them)."""

    _key = "flame_color"
    _option = "flame_color"
    _default = "orange"
    _attr_icon = "mdi:fire"
    _attr_options = ["orange", "red", "blue/orange", "blue", "purple", "green"]

    async def async_select_option(self, option: str) -> None:
        """Use the palette (own colours are replaced)."""
        template = self.coordinator.stream_template
        custom = self.coordinator.stream_custom.get(template or "", {})
        custom.pop("colors", None)
        await self._update(flame_color=option)


class StreamFlameHeightNumber(_OptionNumber):
    """How high the flames reach (share of each panel stack)."""

    _key = "flame_height"
    _option = "flame_height"
    _default = 0.6
    _scale = 100
    _attr_icon = "mdi:arrow-expand-up"
    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 5
    _attr_native_unit_of_measurement = PERCENTAGE


class StreamIntensityNumber(_OptionNumber):
    """How lively the flames are."""

    _key = "intensity"
    _option = "intensity"
    _default = 0.65
    _scale = 100
    _attr_icon = "mdi:fire-circle"
    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 5
    _attr_native_unit_of_measurement = PERCENTAGE


class StreamSparksNumber(_OptionNumber):
    """Embers flying up."""

    _key = "sparks"
    _option = "sparks"
    _default = 0.3
    _scale = 100
    _attr_icon = "mdi:creation"
    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 5
    _attr_native_unit_of_measurement = PERCENTAGE


class StreamTextPositionNumber(_OptionNumber):
    """Height of the text (0 = top, 100 = bottom; -1 = the widest panel row)."""

    _key = "text_position"
    _option = "text_position"
    _scale = 100
    _attr_icon = "mdi:format-vertical-align-center"
    _attr_native_min_value = -1
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE

    @property
    def native_value(self) -> float | None:
        """-1 while the text follows the widest row of panels."""
        value = self._options.get("text_position")
        return -1 if value is None else float(value) * 100

    async def async_set_native_value(self, value: float) -> None:
        """Place the text (below 0: the widest row)."""
        await self._update(text_position=None if value < 0 else value / 100)


class StreamTextSizeNumber(_OptionNumber):
    """Size of the text (share of the canvas height)."""

    _key = "text_size"
    _option = "text_size"
    _default = 0.5
    _scale = 100
    _attr_icon = "mdi:format-size"
    _attr_native_min_value = 5
    _attr_native_max_value = 100
    _attr_native_step = 5
    _attr_native_unit_of_measurement = PERCENTAGE


# ---------------------------------------------------------------------------
# animation options


class StreamFitSelect(_OptionSelect):
    """How the picture of Pixel art lies on the panels."""

    _key = "fit"
    _option = "fit"
    _default = "sprite"
    _attr_icon = "mdi:fit-to-screen-outline"
    _attr_options = list(GIF_FITS)


class StreamPictureText(_LiveControl, TextEntity):
    """The picture of Pixel art: file, /local/... path, URL or icon id."""

    _key = "gif"
    _attr_icon = "mdi:file-gif-box"
    _attr_native_max = 255

    @property
    def available(self) -> bool:
        """For the picture effect."""
        return super().available and self._effect_takes("gif")

    @property
    def native_value(self) -> str | None:
        """The source (empty: the built-in heart)."""
        return str(self._options.get("gif") or "")

    async def async_set_value(self, value: str) -> None:
        """Show another picture."""
        await self._update(gif=value.strip() or None)


class StreamPatternSelect(_OptionSelect):
    """The pattern of the running animation (its own choices)."""

    _key = "pattern"
    _option = "pattern"
    _attr_icon = "mdi:shape-outline"

    @property
    def options(self) -> list[str]:
        """The patterns of the running animation."""
        renderer = self._renderer
        effect = getattr(renderer, "effect", None)
        name = next(
            (k for k, v in ANIMATIONS.items() if v is type(effect)), "panel_chase"
        )
        return list(PATTERNS.get(name, ALL_PATTERNS))

    @property
    def current_option(self) -> str | None:
        """The pattern."""
        value = self._options.get("pattern") or self._effect_value("pattern")
        options = self.options
        return str(value) if value in options else options[0]


class StreamDirectionSelect(_OptionSelect):
    """Which way the lights run."""

    _key = "direction"
    _option = "direction"
    _default = "forward"
    _attr_icon = "mdi:swap-horizontal"
    _attr_options = list(DIRECTIONS)


class StreamTextDirectionSelect(_OptionSelect):
    """Which way the text runs."""

    _key = "text_direction"
    _option = "text_direction"
    _default = "left"
    _attr_icon = "mdi:arrow-left-right"
    _attr_options = list(TEXT_DIRECTIONS)


class _ShareNumber(_OptionNumber):
    """A 0..100 % option."""

    _scale = 100
    _default = 0.5
    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 5
    _attr_native_unit_of_measurement = PERCENTAGE


class StreamDensityNumber(_ShareNumber):
    """How many flakes, bubbles, fireflies, drops or flashes."""

    _key = "density"
    _option = "density"
    _attr_icon = "mdi:dots-hexagon"


class StreamSizeNumber(_ShareNumber):
    """Size of flames, blobs, bubbles, shapes; spacing of the lights."""

    _key = "size"
    _option = "size"
    _attr_icon = "mdi:resize"


class StreamWindNumber(_OptionNumber):
    """Wind: sideways drift (-100 left .. 100 right) or gusts of candles."""

    _key = "wind"
    _option = "wind"
    _scale = 100
    _attr_icon = "mdi:weather-windy"
    _attr_native_min_value = -100
    _attr_native_max_value = 100
    _attr_native_step = 5
    _attr_native_unit_of_measurement = PERCENTAGE


# ---------------------------------------------------------------------------
# previews (as the apps' style overview / preview)


class StreamPreviewSelect(StreamEntity, SelectEntity):
    """The template shown in the template preview (nothing is streamed)."""

    _attr_entity_category = EntityCategory.CONFIG

    _key = "preview_template"
    _attr_icon = "mdi:eye-outline"
    _attr_options = list(TEMPLATE_LABELS)

    @property
    def current_option(self) -> str | None:
        """The template to preview."""
        chosen = stream_settings(self.coordinator).get("preview_template")
        return LABEL_OF_TEMPLATE[chosen if chosen in TEMPLATES else DEFAULT_TEMPLATE]

    async def async_select_option(self, option: str) -> None:
        """Preview another template."""
        stream_settings(self.coordinator)["preview_template"] = template_name(option)
        self.coordinator.save_stream_custom()
        self.coordinator.async_update_listeners()


class StreamStartPreviewButton(StreamEntity, ButtonEntity):
    """Start the template shown in the preview."""

    _attr_entity_category = EntityCategory.CONFIG

    _key = "start_preview"
    _attr_icon = "mdi:play-box-outline"

    async def async_press(self) -> None:
        """Stream the previewed template."""
        chosen = stream_settings(self.coordinator).get("preview_template")
        await self._light.async_start_template(
            chosen if chosen in TEMPLATES else DEFAULT_TEMPLATE
        )


def template_options(coordinator: LaMetricCoordinator, name: str) -> dict[str, Any]:
    """A template with the changes made to it."""
    return {**TEMPLATES[name], **coordinator.stream_custom.get(name, {})}


def preview_canvas(coordinator: LaMetricCoordinator) -> tuple[int, int]:
    """The stream canvas (triangle mode), a typical one until it is known."""
    stream = getattr(coordinator, "stream_state", None)
    try:
        size = stream.canvas.triangle.size  # type: ignore[union-attr]
        return int(size.width) * 2, int(size.height) * 2
    except AttributeError:
        return 90, 44
