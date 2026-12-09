"""The "SKY Stream" device: stream templates and live controls of the renderer.

A device below the SKY, like the apps / effects: choose a template (or
"Off"), change the clock, waves, sparkle, angle and wave duration of the
running stream live, see what started the stream. The streaming mask and the
stream preview live here as well.
"""

from __future__ import annotations

from typing import Any, Final

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.components.select import SelectEntity
from homeassistant.components.sensor import SensorEntity
from homeassistant.components.switch import SwitchEntity
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo

from .const import DOMAIN
from .coordinator import LaMetricCoordinator
from .entity import LaMetricEntity
from .sky_motion import WAVE_COUNT, WAVE_SECONDS
from .stream_templates import TEMPLATE_OFF, TEMPLATE_OPTIONS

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


def stream_device_info(
    hass: HomeAssistant, coordinator: LaMetricCoordinator
) -> DeviceInfo:
    """The "SKY Stream" device, connected via the SKY (created first if needed)."""
    serial = coordinator.data.serial_number
    entry_id = coordinator.config_entry.entry_id if coordinator.config_entry else None
    parent_id = None
    if entry_id is not None:
        parent = dr.async_get(hass).async_get_or_create(
            config_entry_id=entry_id, identifiers={(DOMAIN, serial)}
        )
        parent_id = parent.id
    info = DeviceInfo(
        identifiers={(DOMAIN, f"{serial}-{STREAM_DEVICE_SUFFIX}")},
        name=f"{coordinator.data.name} Stream",
        manufacturer="LaMetric Inc.",
        model="SKY stream",
    )
    if parent_id is not None:
        info["via_device_id"] = parent_id
    return info


class StreamEntity(LaMetricEntity):
    """An entity of the "SKY Stream" device."""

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
    def _running(self) -> bool:
        light = self.coordinator.stream_light
        renderer = getattr(light, "_renderer", None)
        return bool(
            self.coordinator.streaming
            and renderer is not None
            and getattr(renderer, "running", False)
        )

    @property
    def _controls(self) -> dict[str, Any]:
        return self.coordinator.stream_controls


class _LiveControl(StreamEntity):
    """Available while the renderer runs."""

    @property
    def available(self) -> bool:
        """Only a running renderer can be changed."""
        return super().available and self._running

    async def _update(self, **options: Any) -> None:
        await self._light._async_update_stream_renderer(**options)  # noqa: SLF001


class StreamTemplateSelect(StreamEntity, SelectEntity):
    """Choose a stream template; "Off" stops the stream."""

    _key = "template"
    _attr_icon = "mdi:palette-swatch-variant"
    _attr_options = TEMPLATE_OPTIONS

    @property
    def current_option(self) -> str | None:
        """The template running, "Off" without a stream, None for other streams."""
        if not self.coordinator.streaming:
            return TEMPLATE_OFF
        return self.coordinator.stream_template

    async def async_select_option(self, option: str) -> None:
        """Start the template (or stop the stream)."""
        await self._light.async_start_template(option)


class StreamClockColorSelect(_LiveControl, SelectEntity):
    """Colour of the clock of the running stream."""

    _key = "clock_color"
    _attr_icon = "mdi:clock-digital"
    _attr_options = list(CLOCK_COLORS)

    @property
    def current_option(self) -> str | None:
        """The named colour, "Auto" for the clock following the brightness."""
        color = self._controls.get("clock_color")
        if color is None:
            return "Auto"
        for name, value in CLOCK_COLORS.items():
            if value is not None and tuple(value) == tuple(color):
                return name
        return None

    async def async_select_option(self, option: str) -> None:
        """Show the clock in that colour."""
        color = CLOCK_COLORS[option]
        renderer = self._light._renderer  # noqa: SLF001
        if color is None:
            if renderer is not None:
                renderer.reset_clock_color()
            self._controls["clock_color"] = None
            await self._update(clock=True)
            return
        await self._update(clock=True, clock_color=color)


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
        if not self.coordinator.streaming:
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
        return self.coordinator.last_update_success or self.coordinator.streaming


def stream_selects(
    hass: HomeAssistant, coordinator: LaMetricCoordinator
) -> list[SelectEntity]:
    """Selects of the stream device."""
    return [
        StreamTemplateSelect(hass, coordinator),
        StreamClockColorSelect(hass, coordinator),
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
    ]
