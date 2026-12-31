"""Light platform for LaMetric devices."""

from __future__ import annotations

import asyncio
import io
import math
from collections.abc import Callable, Mapping
from typing import Any, cast

import aiohttp
import probatio as vol
from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_EFFECT,
    LightEntity,
    LightEntityDescription,
    LightEntityFeature,
)
from homeassistant.components.light.const import ColorMode
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, SupportsResponse, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import (
    AddConfigEntryEntitiesCallback,
    async_get_current_platform,
)
from homeassistant.helpers.event import async_call_later
from homeassistant.util import dt as dt_util
from homeassistant.util.color import brightness_to_value, value_to_brightness
from lametric import (
    DeviceModels,
    LaMetricApiError,
    LaMetricConnectionError,
    StreamConfig,
)
from lametric.const import CanvasRenderMode

from .const import (
    CONF_STREAM_CLOCK,
    CONF_STREAM_CLOCK_COLOR,
    CONF_STREAM_COLORS,
    CONF_STREAM_CONFIG,
    CONF_STREAM_DYNAMICS,
    CONF_STREAM_EFFECT,
    CONF_STREAM_FADING_PIXELS,
    CONF_STREAM_FPS,
    CONF_STREAM_GRADIENT_ANGLE,
    CONF_STREAM_LIFT_BRIGHTNESS,
    CONF_STREAM_MASK,
    CONF_STREAM_MOTION,
    CONF_STREAM_RGB_DATA,
    CONF_STREAM_SESSION_ID,
    CONF_STREAM_TRANSITION,
    LOGGER,
    OUTPUT_AUTO,
    OUTPUT_SACN,
    OUTPUT_STREAM,
    OUTPUTS,
    SACN_EFFECTS,
    SERVICE_GET_SKY_LAYOUT,
    SERVICE_GET_SKY_MASKS,
    SERVICE_SEND_STREAM_DATA,
    SERVICE_START_STREAM,
    SERVICE_STOP_STREAM,
    STREAM_MASK_NONE,
    STREAM_STATUS_RECEIVING,
)
from .coordinator import (
    LaMetricConfigEntry,
    LaMetricCoordinator,
)
from .device_settings import sacn_device_info
from .dmx_takeover import matrix_config, same_matrix
from .effect_entities import (
    build_effect_entities,
    effect_devices,
    effect_settings_enabled,
    sky_effect_names,
)
from .entity import LaMetricEntity, async_cleanup_stale_entities
from .helpers import lametric_api_exception_handler
from .picture_library import fits_panels, panel_mask
from .picture_source import async_load_picture, is_picture_file
from .sacn import (
    TEST_PATTERNS,
    SacnMatrix,
    SacnOutput,
    SacnSender,
    async_resolve,
    frame_universes,
    matrix_from_config,
    matrix_grid,
    panel_labels,
    pattern_frame,
)
from .sky_animations import (
    ALL_PATTERNS,
    ANIMATIONS,
    CANDLE_LAYOUTS,
    CANDLE_STYLES,
    DIRECTIONS,
    MAX_CANDLES,
)
from .sky_gif import GIF_FITS, GifEffect
from .sky_gradient import GradientEffect
from .sky_layout import Grid, render_clock, stream_grid
from .sky_mask import pixel_cell_map
from .sky_motion import BreatheMotion, WavesMotion
from .sky_pixels import PIXEL_EFFECTS, TEXT_COLOR_MODES, TEXT_DIRECTIONS
from .sky_render import (
    FADING_PIXELS_DEFAULTS,
    MAX_FPS,
    FadingPixelsLayer,
    SkyEffect,
    SkyMotion,
    SkyRenderer,
    check_frame_size,
)
from .stream_device import stream_device_info, stream_lights
from .stream_templates import (
    SOURCE_SCRIPT,
    SOURCE_TEMPLATE,
    TEMPLATE_OFF,
    TEMPLATES,
)

BRIGHTNESS_SCALE = (1, 100)
EFFECTS: dict[str, type[SkyEffect]] = {
    "gradient": GradientEffect,
    **PIXEL_EFFECTS,
    **ANIMATIONS,
    "gif": GifEffect,
}
MOTION_EFFECTS: dict[str, type[SkyMotion]] = {
    "waves": WavesMotion,
    "breathe": BreatheMotion,
}
# Sentinel distinguishing "not provided" from an explicit None (disable) for
# options where both are meaningful, such as motion and fading_pixels.
_OMITTED: Any = object()


LIGHTS = [
    LightEntityDescription(
        key="sky_light",
        translation_key="sky_light",
    )
]


async def _async_stream_refusal(device: Any, config: StreamConfig) -> str | None:
    """Ask again for a refused stream start and return the device's answer.

    The client keeps only the HTTP status of a refused start; the body says
    why (e.g. a mode the SKY is in). Should the second try succeed, the
    stream is stopped again at once.
    """
    try:
        session = device._get_session()  # noqa: SLF001
        url = f"https://{device.host}:4343/api/v2/device/stream/start"
        async with asyncio.timeout(10):
            async with session.put(
                url,
                auth=aiohttp.BasicAuth("dev", device.api_key),
                headers={"Accept": "application/json"},
                json=config.to_dict(),
                ssl=device._ssl_param,  # noqa: SLF001
            ) as response:
                body = (await response.text()).strip()
                if response.status < 400:
                    await device.stop_stream()
                    return "a second try was accepted (stopped again)"
                return f"{response.status} {body[:500]}" if body else None
    except Exception as error:  # noqa: BLE001 - only an explanation
        LOGGER.debug("Stream refusal not read: %s", error)
        return None


def _coerce_stream_config(value: object) -> StreamConfig:
    """Coerce a plain dict into a StreamConfig dataclass."""
    if isinstance(value, StreamConfig):
        return value

    if not isinstance(value, Mapping):
        raise vol.Invalid(f"Cannot convert {type(value)} to StreamConfig")

    data = dict(cast(Mapping[str, Any], value))

    if "canvas" in data:
        canvas = data["canvas"]

        if not isinstance(canvas, Mapping):
            raise vol.Invalid("config.canvas must be an object")

        data = dict(cast(Mapping[str, Any], canvas))

    post = data.get("post_process")

    if isinstance(post, Mapping):
        normalized_post = dict(cast(Mapping[str, Any], post))

        if normalized_post.get("type") is None:
            normalized_post["type"] = "none"

        params = normalized_post.get("params")

        if isinstance(params, Mapping):
            normalized_params = dict(cast(Mapping[str, Any], params))

            if normalized_params.get("effect_type") is None:
                normalized_params["effect_type"] = "none"

            normalized_post["params"] = normalized_params

        data["post_process"] = normalized_post

    try:
        from_dict = cast(
            Callable[[Mapping[str, Any]], StreamConfig], StreamConfig.from_dict
        )

        return from_dict(data)

    except Exception as err:
        raise vol.Invalid("config is not a valid StreamConfig") from err


def _coerce_rgb_triplet(pixel: object) -> tuple[int, int, int]:
    """Validate a single RGB triplet payload."""
    if not isinstance(pixel, (list, tuple)):
        raise vol.Invalid("rgb_data must be a list of [R, G, B] triplets")

    channels: list[Any] = list(pixel)

    if len(channels) != 3:
        raise vol.Invalid("rgb_data must be a list of [R, G, B] triplets")

    validated: list[int] = []

    for channel in channels:
        if (
            isinstance(channel, bool)
            or not isinstance(channel, int)
            or not 0 <= channel <= 255
        ):
            raise vol.Invalid("rgb_data must be a list of [R, G, B] triplets")

        validated.append(channel)

    return validated[0], validated[1], validated[2]


def _coerce_rgb_data(value: object) -> bytes:
    """Flatten a list of [R, G, B] triplets into raw RGB888 bytes."""
    if isinstance(value, bytes):
        return value

    if not isinstance(value, list):
        raise vol.Invalid(f"Cannot convert {type(value)} to bytes")

    flat: list[int] = []

    for pixel in cast(list[object], value):
        flat.extend(_coerce_rgb_triplet(pixel))

    return bytes(flat)


def _coerce_gradient_colors(value: object) -> list[tuple[int, int, int]]:
    """Validate the colors used as gradient stops."""
    if not isinstance(value, list) or not 1 <= len(value) <= 256:
        raise vol.Invalid("colors must contain between 1 and 256 RGB triplets")
    return [_coerce_rgb_triplet(pixel) for pixel in value]


def _coerce_gradient_angle(value: object) -> float:
    """Validate a finite gradient angle in degrees."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise vol.Invalid("gradient_angle must be a number")
    angle = float(value)
    if not math.isfinite(angle) or not 0 <= angle <= 360:
        raise vol.Invalid("gradient_angle must be between 0 and 360")
    return angle


def _coerce_transition(value: object) -> float:
    """Validate a finite, non-negative transition time in seconds."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise vol.Invalid("transition must be a number")
    seconds = float(value)
    if not math.isfinite(seconds) or not 0 <= seconds <= 60:
        raise vol.Invalid("transition must be between 0 and 60 seconds")
    return seconds


def _coerce_fps(value: object) -> int:
    """Validate the renderer frame rate."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise vol.Invalid("fps must be an integer")
    if not 1 <= value <= MAX_FPS:
        raise vol.Invalid(f"fps must be between 1 and {MAX_FPS}")
    return value


def _coerce_dynamics(value: object) -> dict[str, Any] | None:
    """Validate a dynamic scene (palette and speed); None switches it off."""
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise vol.Invalid("dynamics must be an object with palette and speed")
    data = cast(Mapping[str, Any], value)
    if set(data) - {"palette", "speed"} or set(data) != {"palette", "speed"}:
        raise vol.Invalid("dynamics requires exactly palette and speed")
    palette = data["palette"]
    if not isinstance(palette, list) or not 2 <= len(palette) <= 256:
        raise vol.Invalid("palette must contain between 2 and 256 RGB triplets")
    speed = data["speed"]
    if isinstance(speed, bool) or not isinstance(speed, (int, float)):
        raise vol.Invalid("speed must be a number")
    if not math.isfinite(float(speed)) or not 0 < float(speed) <= 1:
        raise vol.Invalid("speed must be greater than 0 and at most 1")
    return {
        "palette": [_coerce_rgb_triplet(pixel) for pixel in palette],
        "speed": float(speed),
    }


def _coerce_motion(value: object) -> tuple[str, dict[str, Any]] | None:
    """Validate a background motion effect spec; None disables it."""
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise vol.Invalid("motion must be an object")
    data = dict(cast(Mapping[str, Any], value))
    name = data.pop("effect", None)
    if name not in MOTION_EFFECTS:
        raise vol.Invalid(
            f"motion.effect must be one of {', '.join(sorted(MOTION_EFFECTS))}"
        )
    return cast(str, name), data


FADING_PIXELS_KEYS = frozenset(FADING_PIXELS_DEFAULTS)


def _coerce_fading_pixels(value: object) -> dict[str, Any] | None:
    """Validate fading-pixels overlay parameters; None disables it."""
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise vol.Invalid("fading_pixels must be an object")
    data = cast(Mapping[str, Any], value)
    if set(data) - FADING_PIXELS_KEYS:
        raise vol.Invalid(
            f"fading_pixels accepts only {', '.join(sorted(FADING_PIXELS_KEYS))}"
        )
    merged = {**FADING_PIXELS_DEFAULTS, **data}
    if not isinstance(merged["smooth"], bool):
        raise vol.Invalid("smooth must be a boolean")
    return merged


def _build_motion(
    width: int, height: int, spec: tuple[str, dict[str, Any]] | None
) -> SkyMotion | None:
    """Construct the requested motion effect, or None if it is disabled."""
    if spec is None:
        return None
    name, options = spec
    return MOTION_EFFECTS[name](width, height, options)


def _build_fading_pixels(
    width: int, height: int, spec: dict[str, Any] | None
) -> FadingPixelsLayer | None:
    """Construct the fading-pixels overlay, or None if it is disabled."""
    if spec is None:
        return None
    return FadingPixelsLayer(width, height, **spec)


# Options of the effects: start_effect and update_effect.
RENDERER_OPTIONS: dict[Any, Any] = {
    vol.Optional(CONF_STREAM_FPS): _coerce_fps,
    vol.Optional(CONF_STREAM_CLOCK): bool,
    vol.Optional(CONF_STREAM_CLOCK_COLOR): _coerce_rgb_triplet,
    vol.Optional(CONF_STREAM_MASK): str,
    vol.Optional(CONF_STREAM_MOTION): _coerce_motion,
    vol.Optional(CONF_STREAM_FADING_PIXELS): _coerce_fading_pixels,
    vol.Optional(CONF_STREAM_COLORS): _coerce_gradient_colors,
    vol.Optional(CONF_STREAM_GRADIENT_ANGLE): _coerce_gradient_angle,
    vol.Optional(CONF_STREAM_TRANSITION): _coerce_transition,
    vol.Optional(CONF_STREAM_LIFT_BRIGHTNESS): bool,
    vol.Optional(CONF_STREAM_DYNAMICS): _coerce_dynamics,
    # pixel effects (sky_pixels)
    vol.Optional("background"): _coerce_rgb_triplet,
    vol.Optional("text"): vol.All(str, vol.Length(max=200)),
    vol.Optional("icon"): vol.Any(None, vol.All(vol.Coerce(int), vol.Range(min=1))),
    vol.Optional("speed"): vol.All(vol.Coerce(float), vol.Range(min=0.01, max=20)),
    vol.Optional("level"): vol.All(vol.Coerce(float), vol.Range(min=0, max=1)),
    vol.Optional("bpm"): vol.All(vol.Coerce(float), vol.Range(min=20, max=300)),
    vol.Optional("bars"): vol.All(vol.Coerce(int), vol.Range(min=1, max=32)),
    vol.Optional("level_mode"): vol.In(["columns", "panels", "canvas"]),
    vol.Optional("text_position"): vol.Any(
        None, vol.All(vol.Coerce(float), vol.Range(min=0, max=1))
    ),
    vol.Optional("text_size"): vol.All(vol.Coerce(float), vol.Range(min=0.05, max=1)),
    vol.Optional("text_direction"): vol.In(list(TEXT_DIRECTIONS)),
    vol.Optional("text_color_mode"): vol.In(list(TEXT_COLOR_MODES)),
    vol.Optional("cycle"): bool,
    vol.Optional("candle_style"): vol.In(list(CANDLE_STYLES)),
    vol.Optional("candle_layout"): vol.In(list(CANDLE_LAYOUTS)),
    vol.Optional("candle_count"): vol.All(
        vol.Coerce(int), vol.Range(min=0, max=MAX_CANDLES)
    ),
    vol.Optional("shuffle"): vol.Coerce(float),
    vol.Optional("flame_color"): vol.In(
        ["orange", "red", "blue/orange", "blue", "purple", "green"]
    ),
    vol.Optional("flame_height"): vol.All(vol.Coerce(float), vol.Range(min=0, max=1)),
    vol.Optional("intensity"): vol.All(vol.Coerce(float), vol.Range(min=0, max=1)),
    vol.Optional("sparks"): vol.All(vol.Coerce(float), vol.Range(min=0, max=1)),
    # animations (sky_animations)
    vol.Optional("density"): vol.All(vol.Coerce(float), vol.Range(min=0, max=1)),
    vol.Optional("size"): vol.All(vol.Coerce(float), vol.Range(min=0, max=1)),
    vol.Optional("wind"): vol.All(vol.Coerce(float), vol.Range(min=-1, max=1)),
    vol.Optional("pattern"): vol.In(list(ALL_PATTERNS)),
    vol.Optional("direction"): vol.In(list(DIRECTIONS)),
    # gif: a file under /config (or /local/...), an http(s) URL or an icon id
    vol.Optional("gif"): vol.Any(None, vol.Coerce(str)),
    vol.Optional("fit"): vol.In(list(GIF_FITS)),
    # gif fit "crop": which part of the picture (0 = left / top, 0.5 = middle)
    vol.Optional("crop_x"): vol.All(vol.Coerce(float), vol.Range(min=0, max=1)),
    vol.Optional("crop_y"): vol.All(vol.Coerce(float), vol.Range(min=0, max=1)),
    # gif: a sprite sheet (frames side by side), cut into frames of this size
    vol.Optional("frame_width"): vol.Any(
        None, vol.All(vol.Coerce(int), vol.Range(min=1, max=4096))
    ),
    vol.Optional("frame_height"): vol.Any(
        None, vol.All(vol.Coerce(int), vol.Range(min=1, max=4096))
    ),
    vol.Optional("frame_seconds"): vol.All(
        vol.Coerce(float), vol.Range(min=0.02, max=10)
    ),
}
START_RENDERER_FIELDS: dict[Any, Any] = {
    vol.Required(CONF_STREAM_EFFECT): vol.In(list(EFFECTS)),
    **RENDERER_OPTIONS,
}
START_RENDERER_SCHEMA = vol.Schema(START_RENDERER_FIELDS)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: LaMetricConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up LaMetric light entities for a config entry."""
    coordinator = config_entry.runtime_data
    serial_number = coordinator.data.serial_number
    is_sky = coordinator.data.model == DeviceModels.SKY
    managed = {f"{serial_number}-{description.key}" for description in LIGHTS}
    async_cleanup_stale_entities(
        hass,
        config_entry,
        Platform.LIGHT,
        managed if is_sky else set(),
        managed,
    )
    if not is_sky:
        return

    async_add_entities(
        LaMetricLightEntity(coordinator, description) for description in LIGHTS
    )
    async_add_entities(stream_lights(hass, coordinator))  # "SKY Effects" device
    # the SKY light (on/off, brightness) on the SKY Effects and sACN devices too
    sky_copies = [
        EffectSkyLight(
            coordinator, LIGHTS[0], "effects", stream_device_info(hass, coordinator)
        )
    ]
    if coordinator.app_settings is not None:
        sky_copies.append(
            EffectSkyLight(
                coordinator, LIGHTS[0], "sacn", sacn_device_info(coordinator)
            )
        )
    async_add_entities(sky_copies)

    platform = async_get_current_platform()
    platform.async_register_entity_service(
        SERVICE_GET_SKY_LAYOUT,
        {},
        "_async_get_sky_layout",
        supports_response=SupportsResponse.ONLY,
    )
    platform.async_register_entity_service(
        SERVICE_GET_SKY_MASKS,
        {},
        "_async_get_sky_masks",
        supports_response=SupportsResponse.ONLY,
    )
    platform.async_register_entity_service(
        SERVICE_START_STREAM,
        {vol.Required(CONF_STREAM_CONFIG): _coerce_stream_config},
        "_async_start_stream",
        supports_response=SupportsResponse.OPTIONAL,
    )
    platform.async_register_entity_service(
        SERVICE_STOP_STREAM,
        {},
        "_async_stop_stream",
    )

    platform.async_register_entity_service(
        SERVICE_SEND_STREAM_DATA,
        {
            vol.Required(CONF_STREAM_SESSION_ID): str,
            vol.Required(CONF_STREAM_RGB_DATA): _coerce_rgb_data,
            vol.Optional(CONF_STREAM_CLOCK, default=False): bool,
            vol.Optional(CONF_STREAM_CLOCK_COLOR): _coerce_rgb_triplet,
            vol.Optional(CONF_STREAM_MASK): str,
        },
        "_async_send_stream_data",
    )
    platform.async_register_entity_service(
        "send_sacn_frame",
        {vol.Required(CONF_STREAM_RGB_DATA): _coerce_rgb_data},
        "_async_send_sacn_frame",
    )
    platform.async_register_entity_service(
        "sacn_test_pattern",
        {
            vol.Required("pattern"): vol.In(TEST_PATTERNS),
            vol.Optional("size", default=2): vol.All(int, vol.Range(min=1, max=32)),
            vol.Optional("color"): _coerce_rgb_triplet,
        },
        "_async_sacn_test_pattern",
    )
    platform.async_register_entity_service("stop_sacn", {}, "_async_stop_sacn")
    platform.async_register_entity_service(
        "start_effect",
        {
            vol.Exclusive("template", "what"): vol.In(list(TEMPLATES)),
            vol.Exclusive(CONF_STREAM_EFFECT, "what"): vol.In(list(EFFECTS)),
            vol.Optional("output"): vol.In(OUTPUTS),
            vol.Optional("source"): vol.All(str, vol.Length(min=1, max=40)),
            vol.Optional("stream_config"): _coerce_stream_config,
            **RENDERER_OPTIONS,
        },
        "_async_start_effect",
    )
    platform.async_register_entity_service(
        "update_effect", RENDERER_OPTIONS, "_async_update_effect"
    )
    platform.async_register_entity_service("stop_effect", {}, "async_stop_effect")

    if not effect_settings_enabled(config_entry):
        return

    async_add_entities(build_effect_entities(hass, config_entry, "light"))
    async_add_entities(
        EffectSkyLight(coordinator, LIGHTS[0], ref, device_info)
        for ref, device_info in effect_devices(hass, config_entry)
    )


def _effect_controls(
    name: str,
    colors: Any,
    effect: Any,
    options: dict[str, Any],
    *,
    clock: bool,
    clock_color: Any,
    motion: Any,
    fading_pixels: Any,
    motion_spec: Any,
    fading_spec: Any,
) -> dict[str, Any]:
    """What the "SKY Effects" device shows and changes of the running effect."""
    return {
        "effect": name,
        "colors": [list(color) for color in colors] if colors else None,
        "clock": bool(clock),
        "clock_color": clock_color,
        "waves": motion is not None,
        "sparkle": fading_pixels is not None,
        "gradient_angle": getattr(effect, "_angle", None),
        "wave_seconds": getattr(motion, "wave_seconds", None),
        "options": dict(options),
        "motion": motion_spec,
        "fading_pixels": fading_spec,
    }


class LaMetricLightEntity(LaMetricEntity, LightEntity):
    """Light entity backed by LaMetric display state."""

    # changes every few seconds while an sACN effect runs
    _unrecorded_attributes = frozenset({"sacn_fps_sent"})

    def __init__(
        self,
        coordinator: LaMetricCoordinator,
        description: LightEntityDescription,
    ) -> None:
        """Initialize the LaMetric light entity."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.data.serial_number}-{description.key}"
        self._attr_supported_color_modes = {ColorMode.BRIGHTNESS}
        self._attr_color_mode = ColorMode.BRIGHTNESS
        self._attr_supported_features = LightEntityFeature.EFFECT
        self._stream_session_id: str | None = None
        self._stream_render_mode: CanvasRenderMode | None = None
        self._renderer: SkyRenderer | None = None
        self._sacn_renderer: SkyRenderer | None = None
        self._sacn_effect_name: str | None = None
        self._sacn_grid: Grid | None = None
        # an sACN effect without its own mask follows "Mask" (as a stream)
        self._sacn_follows_mask = False
        self._sacn_mask_id: str | None = None
        # the picture shown is drawn for these panels: sACN whatever is chosen
        self.output_fixed = False
        self._renderer_effect_name: str | None = None
        # the renderer follows the "Streaming mask" select unless a mask was
        # given to it explicitly; the selection it shows now
        self._renderer_follows_mask = False
        self._renderer_mask_id: str | None = None

    def _brightness_scale(self) -> tuple[int, int]:
        """Return the brightness range currently enforced by the device."""
        if limits := self.coordinator.data.display.brightness_limit:
            return int(limits.min), int(limits.max)

        return BRIGHTNESS_SCALE

    def _effects(self) -> dict[str, str]:
        """``{"package|widget": name}`` of all effects, in display order."""
        return sky_effect_names(self.coordinator)

    @property
    def effect_list(self) -> list[str]:
        """Effects installed on the SKY (shown as names)."""
        return list(self._effects().values())

    @property
    def effect(self) -> str | None:
        """The effect on screen (none while the SKY streams)."""
        if self.coordinator.streaming:
            return None
        visible = self.coordinator.visible_ref()
        return self._effects().get(visible) if visible else None

    @property
    def available(self) -> bool:
        """Return whether the light is currently usable."""
        display = self.coordinator.data.display
        return self.coordinator.last_update_success and display.on is not None

    @property
    def is_on(self) -> bool | None:
        """Return whether the display is on."""
        return self.coordinator.data.display.on

    @property
    def brightness(self) -> int | None:
        """Return brightness on Home Assistant's 0-255 scale."""
        brightness = self.coordinator.data.display.brightness
        return value_to_brightness(self._brightness_scale(), float(brightness))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the current stream state metadata."""
        sacn: dict[str, Any] = {}
        if self.coordinator.effect_output:
            sacn["effect_output"] = self.coordinator.effect_output
        if (sacn_renderer := self._sacn_renderer) is not None and sacn_renderer.running:
            sacn |= {
                "sacn_effect": self._sacn_effect_name,
                "sacn_fps": sacn_renderer.fps,
                "sacn_fps_sent": sacn_renderer.measured_fps,
            }
        stream = self.coordinator.stream_state
        if stream is None:
            return sacn

        renderer = (
            {"renderer_effect": self._renderer_effect_name}
            if self._renderer is not None and self._renderer.running
            else {}
        )
        return {
            **sacn,
            **renderer,
            "stream_status": (
                STREAM_STATUS_RECEIVING if self.coordinator.streaming else stream.status
            ),
            "canvas_pixel": {
                "height": stream.canvas.pixel.size.height,
                "width": stream.canvas.pixel.size.width,
            },
            "canvas_triangle": {
                "height": stream.canvas.triangle.size.height,
                "width": stream.canvas.triangle.size.width,
            },
        }

    @lametric_api_exception_handler
    async def async_turn_on(self, /, **kwargs: Any) -> None:
        """Turn the display light on, optionally set brightness and effect."""
        brightness = kwargs.get(ATTR_BRIGHTNESS)
        effect = kwargs.get(ATTR_EFFECT)
        ref = None
        if effect is not None:
            ref = next(
                (r for r, name in self._effects().items() if name == effect), None
            )
            if ref is None:
                raise ServiceValidationError(f"Unknown SKY app / effect: {effect}")

        if brightness is not None:
            brightness = math.ceil(
                brightness_to_value(self._brightness_scale(), brightness)
            )

        if ref is None or brightness is not None or not self.is_on:
            await self.coordinator.device.set_display(on=True, brightness=brightness)
        if ref is not None:
            package, _, widget = ref.partition("|")
            # SKY on and DMX off
            await self.coordinator.async_prepare_show()
            await self.coordinator.device.activate_widget(
                app_id=package, widget_id=widget
            )
            self.coordinator.invalidate_apps()

        await self.coordinator.async_request_refresh()

    @lametric_api_exception_handler
    async def async_turn_off(self, /, **_kwargs: Any) -> None:
        """Turn the display light off."""

        await self.coordinator.device.set_display(on=False)

        await self.coordinator.async_request_refresh()

    @lametric_api_exception_handler
    async def _async_get_sky_layout(self) -> dict[str, Any]:
        """Return the validated layout of this SKY."""
        layout = await self.coordinator.async_get_sky_layout()
        return layout.as_dict()

    @lametric_api_exception_handler
    async def _async_get_sky_masks(self) -> dict[str, Any]:
        """Return the available masks reported by this SKY."""
        return {"masks": await self.coordinator.async_get_sky_masks()}

    @lametric_api_exception_handler(
        connection_error_message=(
            "Failed to connect to LaMetric device at {host} while starting the "
            "pixel stream."
        ),
        api_error_message=(
            "API error while starting the pixel stream on LaMetric device at {host}."
        ),
    )
    async def _async_start_stream(
        self, config: StreamConfig, renderer: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Start a pixel-streaming session, optionally rendered in the background."""
        if self.coordinator.stream_state is None:
            await self.coordinator.async_refresh_stream_state()
        if self.coordinator.stream_state is None:
            raise ServiceValidationError("Stream canvas information is unavailable")
        prepared = None
        if renderer is not None:
            prepared = await self._async_prepare_renderer(config.render_mode, renderer)
        await self._async_stop_renderer(resume=False)
        # Pause before the device switches to streaming: a poll in that moment
        # would time out and mark the entities unavailable.
        # While sACN/DMX input is on the SKY refuses a stream (400 Bad Request):
        # switched off for the stream, as before when the effects end
        await self._async_halt_sacn()
        try:
            await self._async_dmx_off()
        except (LaMetricApiError, HomeAssistantError) as error:
            LOGGER.debug("sACN not switched off before streaming: %s", error)
        await self.coordinator.async_set_stream_active(True)
        try:
            session_id = await self.coordinator.device.start_stream(
                stream_config=config
            )
        except LaMetricApiError as error:
            self._stream_session_id = None
            self._stream_render_mode = None
            reason = None
            if not isinstance(error, LaMetricConnectionError):
                reason = await _async_stream_refusal(self.coordinator.device, config)
            await self.coordinator.async_set_stream_active(False)
            if reason:
                raise LaMetricApiError(f"{error} - the SKY says: {reason}") from error
            raise
        except Exception:
            self._stream_session_id = None
            self._stream_render_mode = None
            await self.coordinator.async_set_stream_active(False)
            raise

        if session_id is None:
            self._stream_session_id = None
            self._stream_render_mode = None
            LOGGER.warning("Failed to start stream on %s", self.coordinator.device.host)
            await self.coordinator.async_set_stream_active(False)
            return {
                "success": False,
                "message": (
                    f"Failed to start stream on LaMetric device at "
                    f"{self.coordinator.device.host}."
                ),
            }

        self._stream_session_id = session_id
        self._stream_render_mode = config.render_mode

        if prepared is None:
            return {"success": True, "session_id": session_id}

        try:
            await self._start_renderer(session_id, prepared)
        except ValueError, HomeAssistantError:
            await self._async_stop_stream()
            raise
        self.coordinator.async_update_listeners()

        return {"success": True, "session_id": session_id}

    async def _async_resolve_icon(self, options: dict[str, Any]) -> None:
        """Replace an icon id of the icon library with its picture."""
        if "icon" not in options:
            return
        icon_id = options.pop("icon")
        if icon_id is None:
            options["icon_image"] = None
            return
        from .icon_library import icon_library  # noqa: PLC0415

        library = icon_library(self.hass)
        await library.async_ensure_loaded()
        icon = library.get(int(icon_id)) if library.ready else None
        if icon is None:
            raise ServiceValidationError(
                f"Icon {icon_id} is not in the icon library (switch on "
                "'Search the LaMetric icon gallery' under Configure)"
            )
        picture = await library.async_picture(icon)
        if picture is None:
            raise ServiceValidationError(f"Icon {icon_id} could not be loaded")
        options["icon_image"] = picture

    async def _async_resolve_gif(self, options: dict[str, Any]) -> None:
        """Load the picture of the gif effect (file, URL or icon id)."""
        if "gif" not in options:
            return
        source = options["gif"]
        options["gif_image"] = (
            None
            if source in (None, "")
            else await async_load_picture(self.hass, str(source))
        )

    def _canvas_size(self, render_mode: CanvasRenderMode | None) -> tuple[int, int]:
        """Return the frame size streamed for a render mode."""
        stream = self.coordinator.stream_state
        if stream is None or render_mode is None:
            raise ServiceValidationError("Stream canvas information is unavailable")
        if render_mode == CanvasRenderMode.TRIANGLE:
            size, scale = stream.canvas.triangle.size, 2
        else:
            size, scale = stream.canvas.pixel.size, 1
        return size.width * scale, size.height * scale

    async def _async_resolve_mask(
        self,
        mask: str | None,
        render_mode: CanvasRenderMode | None,
        size: tuple[int, int],
        *,
        use_selected: bool,
    ) -> bytes | None:
        """Rasterize the requested mask; the selected mask applies when allowed."""
        if mask is None and use_selected and self.coordinator.selected_mask_id:
            if render_mode == CanvasRenderMode.TRIANGLE:
                mask = self.coordinator.selected_mask_id
        if mask is None or mask == STREAM_MASK_NONE:
            return None
        if render_mode != CanvasRenderMode.TRIANGLE:
            raise ServiceValidationError("Masks require triangle render mode")
        layout = await self.coordinator.async_get_sky_layout()
        return await self.coordinator.async_get_sky_mask(mask, layout, *size)

    async def _async_prepare_renderer(
        self, render_mode: CanvasRenderMode, options: dict[str, Any]
    ) -> dict[str, Any]:
        """Validate renderer options and load everything it needs before streaming."""
        options = dict(options)
        clock = options.pop(CONF_STREAM_CLOCK, False)
        clock_color = options.pop(CONF_STREAM_CLOCK_COLOR, None)
        if clock_color is not None and not clock:
            raise ServiceValidationError("clock_color requires clock to be enabled")
        mask = options.pop(CONF_STREAM_MASK, None)
        fps = options.pop(CONF_STREAM_FPS, MAX_FPS)
        motion_spec = options.pop(CONF_STREAM_MOTION, None)
        fading_spec = options.pop(CONF_STREAM_FADING_PIXELS, None)
        effect_name = options.pop(CONF_STREAM_EFFECT)
        width, height = self._canvas_size(render_mode)
        shown_options = {**options}  # as given (icon id, not its picture)
        await self._async_resolve_icon(options)
        await self._async_resolve_gif(options)
        try:
            check_frame_size(width, height)
            effect = EFFECTS[effect_name](width, height, options)
            if getattr(effect, "NEEDS_LAYOUT", False):
                sky = await self.coordinator.async_get_sky_layout()
                effect.grid = stream_grid(sky)  # type: ignore[attr-defined]
            motion = _build_motion(width, height, motion_spec)
            fading_pixels = _build_fading_pixels(width, height, fading_spec)
        except ValueError as error:
            raise ServiceValidationError(str(error)) from error
        layout = await self.coordinator.async_get_sky_layout() if clock else None
        cells = await self._async_resolve_mask(
            mask, render_mode, (width, height), use_selected=True
        )
        return {
            "name": effect_name,
            "colors": options.get(CONF_STREAM_COLORS),
            "effect_options": shown_options,
            "motion_spec": motion_spec,
            "fading_spec": fading_spec,
            "follows_mask": mask is None,
            "effect": effect,
            "fps": fps,
            "clock": clock,
            "clock_color": clock_color,
            "layout": layout,
            "mask": cells,
            "motion": motion,
            "fading_pixels": fading_pixels,
        }

    async def _start_renderer(self, session_id: str, prepared: dict[str, Any]) -> None:
        """Create and start the background renderer for a freshly started stream."""
        stream = self.coordinator.stream_state
        if stream is None:
            raise ServiceValidationError("Stream canvas information is unavailable")
        prepared = dict(prepared)
        name = prepared.pop("name")
        follows_mask = prepared.pop("follows_mask", False)
        colors = prepared.pop("colors", None)
        effect_options = prepared.pop("effect_options", {})
        motion_spec = prepared.pop("motion_spec", None)
        fading_spec = prepared.pop("fading_spec", None)
        try:
            renderer = SkyRenderer(
                self.hass,
                host=self.coordinator.device.host,
                port=stream.port,
                protocol=stream.protocol,
                version=int(str(stream.version.major)),
                session_id=session_id,
                on_stopped=self._renderer_stopped,
                **prepared,
            )
        except ValueError as error:
            raise ServiceValidationError(str(error)) from error
        # Register first: the renderer may report that it stopped while starting.
        self._renderer = renderer
        self._renderer_effect_name = name
        self.coordinator.stream_source = SOURCE_SCRIPT
        self.coordinator.stream_template = None
        self.coordinator.effect_output = OUTPUT_STREAM
        self.coordinator.stream_controls = _effect_controls(
            name,
            colors,
            prepared["effect"],
            effect_options,
            clock=bool(prepared.get("clock")),
            clock_color=prepared.get("clock_color"),
            motion=prepared.get("motion"),
            fading_pixels=prepared.get("fading_pixels"),
            motion_spec=motion_spec,
            fading_spec=fading_spec,
        )
        triangle = self._stream_render_mode == CanvasRenderMode.TRIANGLE

        def _frame() -> tuple[bytes, int, int, bool] | None:
            data = renderer.last_frame
            return None if data is None else (data, *renderer.size, triangle)

        self.coordinator.stream_frame = _frame
        self._renderer_follows_mask = follows_mask
        self._renderer_mask_id = self.coordinator.selected_mask_id
        try:
            await renderer.async_start()
        except ValueError as error:
            self._renderer = None
            raise ServiceValidationError(str(error)) from error
        except HomeAssistantError:
            self._renderer = None
            raise

    def _remember_sent_frame(self, rgb_data: bytes) -> None:
        """Keep a frame sent with send_stream_data for the stream preview."""
        mode = self._stream_render_mode
        if mode is None:
            return
        width, height = self._canvas_size(mode)
        triangle = mode == CanvasRenderMode.TRIANGLE
        if triangle and len(rgb_data) != width * height * 3:
            width, height = width // 2, height // 2  # one value per canvas cell
        if len(rgb_data) != width * height * 3:
            return
        sent = (rgb_data, width, height, triangle)
        self.coordinator.stream_frame = lambda: sent

    @callback
    def _handle_coordinator_update(self) -> None:
        """Also let a running renderer follow a new "Streaming mask" choice."""
        super()._handle_coordinator_update()
        renderer = self._renderer
        selected = self.coordinator.selected_mask_id
        if (
            renderer is not None
            and renderer.running
            and self._renderer_follows_mask
            and self._stream_render_mode == CanvasRenderMode.TRIANGLE
            and selected != self._renderer_mask_id
        ):
            self._renderer_mask_id = selected
            self.hass.async_create_task(
                self._async_follow_mask(renderer, selected),
                "lametric stream mask",
            )
        sacn = self._sacn_renderer
        if (
            sacn is not None
            and sacn.running
            and self._sacn_follows_mask
            and selected != self._sacn_mask_id
        ):
            self._sacn_mask_id = selected
            self.hass.async_create_task(
                self._async_follow_sacn_mask(sacn, selected), "lametric sacn mask"
            )

    async def _async_follow_sacn_mask(
        self, renderer: SkyRenderer, selected: str | None
    ) -> None:
        """Show the newly selected mask on the running sACN effect."""
        try:
            cells = await self._async_sacn_mask(selected, renderer.size)
        except (HomeAssistantError, ValueError) as error:
            LOGGER.warning("Mask not applied to the sACN effect: %s", error)
            return
        if renderer is self._sacn_renderer and renderer.running:
            renderer.set_mask(cells)

    async def _async_follow_mask(
        self, renderer: SkyRenderer, selected: str | None
    ) -> None:
        """Show the newly selected mask on the running renderer."""
        try:
            cells = await self._async_resolve_mask(
                selected or STREAM_MASK_NONE,
                self._stream_render_mode,
                renderer.size,
                use_selected=False,
            )
            if renderer is self._renderer and renderer.running:
                renderer.set_mask(cells)
        except (HomeAssistantError, ValueError) as error:
            LOGGER.warning("Could not show the selected streaming mask: %s", error)

    @callback
    def _renderer_stopped(self) -> None:
        """Forget a renderer that ended on its own."""
        self._renderer = None
        self.async_write_ha_state()
        self.hass.async_create_task(self._async_stop_stream())

    async def _async_stop_renderer(self, *, resume: bool = True) -> None:
        """Stop the background renderer, if any, and resume polling."""
        renderer, self._renderer = self._renderer, None
        if renderer is not None:
            await renderer.async_stop()
            if resume:
                await self.coordinator.async_set_stream_active(False)

    async def async_added_to_hass(self) -> None:
        """The SKY's own light is the one the "SKY Effects" device plays with."""
        await super().async_added_to_hass()
        if type(self) is LaMetricLightEntity:
            self.coordinator.stream_light = self
            # Home Assistant stopped during an effect: sACN settings as before
            self.async_on_remove(
                async_call_later(self.hass, 30, self._restore_after_restart)
            )

    @callback
    def _restore_after_restart(self, _now: Any) -> None:
        if not self.coordinator.effect_active:
            self.hass.async_create_task(self._async_release_dmx())

    async def async_will_remove_from_hass(self) -> None:
        """Stop rendering when the entity goes away."""
        if self.coordinator.stream_light is self:
            self.coordinator.stream_light = None
        had_stream = self._stream_session_id is not None
        await self._async_stop_sacn_renderer()
        await self._async_stop_renderer(resume=False)
        self.coordinator.stream_active = False
        if had_stream:
            # Leave the device idle so that the next coordinator, for example after
            # a reload, does not start by polling a device that is still streaming.
            try:
                await self.coordinator.device.stop_stream()
            except (LaMetricApiError, TimeoutError, aiohttp.ClientError) as error:
                LOGGER.debug("Could not stop the stream on removal: %s", error)
            self._stream_session_id = None
            self._stream_render_mode = None
        await super().async_will_remove_from_hass()

    @lametric_api_exception_handler(
        connection_error_message=(
            "Failed to connect to LaMetric device at {host} while stopping the "
            "pixel stream."
        ),
        api_error_message=(
            "API error while stopping the pixel stream on LaMetric device at {host}."
        ),
    )
    async def _async_stop_stream(self) -> None:
        """Stop an active pixel-streaming session; sACN as before the effects."""
        try:
            await self._async_end_stream()
        finally:
            await self._async_release_dmx()

    async def _async_end_stream(self) -> None:
        """Stop the stream (another effect or input follows)."""
        await self._async_stop_renderer(resume=False)
        try:
            await self.coordinator.device.stop_stream()
        finally:
            self._stream_session_id = None
            self._stream_render_mode = None
            await self.coordinator.async_set_stream_active(False)

    async def async_stop_effect(self) -> None:
        """Stop the running effect, stream or sACN; sACN as before."""
        if self._stream_session_id is not None or self._renderer is not None:
            await self._async_end_stream()
        await self._async_halt_sacn()
        await self._async_release_dmx()

    async def _async_update_effect(self, **options: Any) -> None:
        """Change options of the running renderer; omitted options stay as they are."""
        if "gif" in options and await self._async_restart_for_picture(options):
            return
        await self._async_apply_renderer_update(dict(options))
        controls = self.coordinator.stream_controls
        if CONF_STREAM_CLOCK in options:
            controls["clock"] = bool(options[CONF_STREAM_CLOCK])
        if CONF_STREAM_CLOCK_COLOR in options:
            controls["clock_color"] = options[CONF_STREAM_CLOCK_COLOR]
        if CONF_STREAM_MOTION in options:
            controls["waves"] = options[CONF_STREAM_MOTION] is not None
            if options[CONF_STREAM_MOTION] is not None:
                controls["wave_seconds"] = options[CONF_STREAM_MOTION][1].get(
                    "wave_seconds", controls.get("wave_seconds")
                )
        if CONF_STREAM_FADING_PIXELS in options:
            controls["sparkle"] = options[CONF_STREAM_FADING_PIXELS] is not None
        if CONF_STREAM_GRADIENT_ANGLE in options:
            controls["gradient_angle"] = options[CONF_STREAM_GRADIENT_ANGLE]
        if CONF_STREAM_COLORS in options:
            controls["colors"] = [list(color) for color in options[CONF_STREAM_COLORS]]
        if CONF_STREAM_MOTION in options:
            controls["motion"] = options[CONF_STREAM_MOTION]
        if CONF_STREAM_FADING_PIXELS in options:
            controls["fading_pixels"] = options[CONF_STREAM_FADING_PIXELS]
        shown = controls.setdefault("options", {})
        for key, value in options.items():
            if key not in (
                CONF_STREAM_CLOCK,
                CONF_STREAM_CLOCK_COLOR,
                CONF_STREAM_MASK,
                CONF_STREAM_FPS,
                CONF_STREAM_MOTION,
                CONF_STREAM_FADING_PIXELS,
            ):
                shown[key] = value
        self.coordinator.async_update_listeners()

    def _resolve_output(self, effect_name: str, output: str | None) -> str:
        """Stream or sACN for an effect ("auto": by what the effect shows)."""
        if output is None:
            output = str(
                self.coordinator.stream_custom.get("_settings", {}).get(
                    "output", OUTPUT_AUTO
                )
            )
        if output == OUTPUT_AUTO:
            if self.coordinator.app_settings is None:
                return OUTPUT_STREAM  # sACN needs the private API
            return OUTPUT_SACN if effect_name in SACN_EFFECTS else OUTPUT_STREAM
        if output == OUTPUT_SACN and self.coordinator.app_settings is None:
            raise ServiceValidationError("sACN needs the SKY's settings (private API)")
        return output

    async def _async_picture_fits(self, source: Any) -> bool:
        """Whether a picture file is drawn for exactly these panels ("✓")."""
        source = str(source or "").strip()
        if not source or not is_picture_file(source):
            return False
        grid = (await self.coordinator.async_get_sky_layout()).triangle
        data = await async_load_picture(self.hass, source)

        def check() -> bool:
            mask = panel_mask(grid)
            return mask is not None and fits_panels(io.BytesIO(data), mask)

        return await self.hass.async_add_executor_job(check)

    async def _async_choose_output(
        self, options: dict[str, Any], output: str | None
    ) -> str:
        """Stream or sACN; a picture drawn for these panels always by sACN.

        Such a picture has the size of the sACN matrix, the smaller stream
        canvas would show a part of it only. An ``output`` given with an
        action still counts.
        """
        chosen = self._resolve_output(options[CONF_STREAM_EFFECT], output)
        self.output_fixed = (
            output is None
            and self.coordinator.app_settings is not None
            and await self._async_picture_fits(options.get("gif"))
        )
        return OUTPUT_SACN if self.output_fixed else chosen

    async def _async_restart_for_picture(self, options: dict[str, Any]) -> bool:
        """Start the template again when its new picture needs the other output."""
        template = self.coordinator.stream_template
        if (
            template not in TEMPLATES
            or not self.coordinator.effect_active
            or self.coordinator.app_settings is None
        ):
            return False
        current = self.coordinator.effect_output
        fits = await self._async_picture_fits(options["gif"])
        if fits:
            restart = current == OUTPUT_STREAM
        else:
            # back to the output chosen, when only the picture before needed sACN
            effect_name = TEMPLATES[template][CONF_STREAM_EFFECT]
            restart = (
                self.output_fixed and self._resolve_output(effect_name, None) != current
            )
            self.output_fixed = False
        if restart:
            await self.async_start_template(
                template, self.coordinator.stream_source or SOURCE_TEMPLATE, options
            )
        elif fits:
            self.output_fixed = True
        return restart

    async def async_start_template(
        self,
        template: str,
        source: str = SOURCE_TEMPLATE,
        overrides: dict[str, Any] | None = None,
        output: str | None = None,
    ) -> None:
        """Start a template ("Off" stops the effect), by stream or sACN."""
        if template == TEMPLATE_OFF:
            await self.async_stop_effect()
            return
        if template not in TEMPLATES:
            raise ServiceValidationError(f"Unknown template: {template}")
        options = {
            **TEMPLATES[template],
            **self.coordinator.stream_custom.get(template, {}),
        }
        mask = options.pop("mask", _OMITTED)
        # the template's own values are checked like an action's; the
        # overrides come from an action and are checked already
        options = {**START_RENDERER_SCHEMA(options), **(overrides or {})}
        if CONF_STREAM_MASK in options:
            mask = options.pop(CONF_STREAM_MASK)
        chosen = await self._async_choose_output(options, output)
        if chosen == OUTPUT_SACN:
            if mask not in (_OMITTED, None):
                options[CONF_STREAM_MASK] = str(mask)
            await self._async_start_sacn_effect(**options)
        else:
            if mask is not _OMITTED:
                await self.coordinator.async_set_mask_selection(
                    None if mask in (None, STREAM_MASK_NONE) else str(mask)
                )
            await self._async_start_stream_effect(options)
        self.coordinator.stream_source = source
        self.coordinator.stream_template = template
        settings = self.coordinator.stream_custom.setdefault("_settings", {})
        if settings.get("last_template") != template:
            settings["last_template"] = template
            self.coordinator.save_stream_custom()
        self.coordinator.async_update_listeners()

    async def _async_start_stream_effect(
        self, options: dict[str, Any], config: StreamConfig | None = None
    ) -> None:
        """Start an effect as a stream (stopping an sACN effect first)."""
        if not self.coordinator.streaming:
            await self.coordinator.async_refresh_sky_layout()  # arrangement changed?
        if self._stream_session_id is not None:
            try:
                await self._async_end_stream()
            except HomeAssistantError as error:
                LOGGER.debug("Previous stream not stopped: %s", error)
        config = config or StreamConfig.from_dict(
            {
                "fill_type": "scale",
                "render_mode": "triangle",
                "post_process": {"type": "none"},
            }
        )
        result = await self._async_start_stream(config, options)
        if not result.get("success"):
            raise HomeAssistantError(result.get("message", "Stream not started"))

    async def _async_start_effect(
        self,
        template: str | None = None,
        output: str | None = None,
        source: str | None = None,
        stream_config: StreamConfig | None = None,
        **options: Any,
    ) -> None:
        """Action start_effect: a template or an effect, by stream or sACN."""
        if template is not None:
            if CONF_STREAM_EFFECT in options:
                raise ServiceValidationError("Give either template or effect")
            await self.async_start_template(
                template, source or SOURCE_SCRIPT, options, output
            )
            return
        if CONF_STREAM_EFFECT not in options:
            raise ServiceValidationError("Give a template or an effect")
        chosen = await self._async_choose_output(options, output)
        if chosen == OUTPUT_SACN:
            await self._async_start_sacn_effect(**options)
        else:
            await self._async_start_stream_effect(options, stream_config)
        self.coordinator.stream_source = source or SOURCE_SCRIPT
        self.coordinator.async_update_listeners()

    async def _async_apply_renderer_update(self, options: dict[str, Any]) -> None:
        """Change options of the running effect (update_effect)."""
        renderer = self._renderer
        sacn = False
        if (renderer is None or not renderer.running) and (
            self._sacn_renderer is not None and self._sacn_renderer.running
        ):
            renderer, sacn = self._sacn_renderer, True
        if renderer is None or not renderer.running:
            raise ServiceValidationError("No effect is running")
        clock = options.pop(CONF_STREAM_CLOCK, None)
        clock_color = options.pop(CONF_STREAM_CLOCK_COLOR, None)
        mask = options.pop(CONF_STREAM_MASK, None)
        fps = options.pop(CONF_STREAM_FPS, None)
        motion_spec = options.pop(CONF_STREAM_MOTION, _OMITTED)
        fading_spec = options.pop(CONF_STREAM_FADING_PIXELS, _OMITTED)
        if clock_color is not None and not (renderer.clock if clock is None else clock):
            raise ServiceValidationError("clock_color requires clock to be enabled")
        await self._async_resolve_icon(options)
        await self._async_resolve_gif(options)
        if unsupported := set(options) - renderer.effect.OPTIONS:
            raise ServiceValidationError(
                f"Unsupported options for this effect: {', '.join(sorted(unsupported))}"
            )
        layout = await self.coordinator.async_get_sky_layout() if clock else None
        if mask is None:
            cells = None
        elif sacn:
            cells = await self._async_sacn_mask(mask, renderer.size)
        else:
            cells = await self._async_resolve_mask(
                mask, self._stream_render_mode, renderer.size, use_selected=False
            )
        width, height = renderer.size
        try:
            if mask is not None:
                renderer.set_mask(cells)
                if not sacn:
                    self._renderer_follows_mask = False  # given explicitly
                else:
                    self._sacn_follows_mask = False
            if clock is not None or clock_color is not None:
                renderer.set_clock(
                    renderer.clock if clock is None else clock, clock_color, layout
                )
            if fps is not None:
                renderer.fps = fps
            if motion_spec is not _OMITTED:
                renderer.set_motion(_build_motion(width, height, motion_spec))
            if fading_spec is not _OMITTED:
                renderer.set_fading_pixels(
                    _build_fading_pixels(width, height, fading_spec)
                )
            renderer.update_effect(options)
        except ValueError as error:
            raise ServiceValidationError(str(error)) from error

    @lametric_api_exception_handler(
        connection_error_message=(
            "Failed to connect to LaMetric device at {host} while sending pixel "
            "stream data."
        ),
        api_error_message=(
            "API error while sending pixel stream data to LaMetric device at {host}."
        ),
    )
    async def _async_send_stream_data(
        self,
        session_id: str,
        rgb_data: bytes,
        clock: bool = False,
        clock_color: tuple[int, int, int] | None = None,
        mask: str | None = None,
    ) -> None:
        """Send RGB pixel data to an active streaming session (SKY only)."""
        try:
            rgb_data = await self._async_apply_stream_overlays(
                session_id, rgb_data, clock, clock_color, mask
            )
            await self.coordinator.device.send_stream_data(
                session_id=session_id,
                rgb888_data=rgb_data,
            )
            self._remember_sent_frame(rgb_data)
        except Exception as error:
            try:
                await self._async_stop_stream()
            except (
                HomeAssistantError,
                TimeoutError,
                aiohttp.ClientError,
            ) as stop_error:
                LOGGER.warning("Could not stop the failed stream: %s", stop_error)
            if isinstance(error, ValueError):
                raise ServiceValidationError(str(error)) from error
            raise

    async def _async_raw_area(self, triangle: bool = True) -> dict[str, Any]:
        """The freeform area of the raw layout (matrix size and offset)."""
        raw = await self.coordinator.private_device.get_layout()
        key = "triangulated" if triangle else "pixelated"
        areas = ((raw.get("areas") or {}).get("freeform") or {}).get(key) or [{}]
        return areas[0] if isinstance(areas[0], dict) else {}

    async def _async_sacn_matrix(self) -> Any:
        """Set sACN up as the matrix of the current layout and return it.

        The configuration before is kept and comes back when the effects end
        (dmx_takeover); a stream is stopped first (one input at a time).
        """
        settings = self.coordinator.app_settings
        if settings is None:
            raise ServiceValidationError("sACN needs the SKY's settings (private API)")
        if self._stream_session_id is not None or self._renderer is not None:
            await self._async_end_stream()
        current = await settings._async_read_dmx() or {}  # noqa: SLF001
        try:
            wanted = matrix_config(current, await self._async_raw_area())
        except ValueError as error:
            raise ServiceValidationError(str(error)) from error
        await self.coordinator.dmx_takeover.async_apply(
            settings, current if same_matrix(current, wanted) else wanted
        )
        try:
            return matrix_from_config(settings.dmx)
        except ValueError as error:
            raise ServiceValidationError(f"sACN matrix not usable: {error}") from error

    async def _async_dmx_off(self) -> None:
        """Switch sACN off for a stream, keeping the settings before."""
        settings = self.coordinator.app_settings
        if settings is None:
            return
        current = await settings._async_read_dmx() or {}  # noqa: SLF001
        if current.get("enabled"):
            await self.coordinator.dmx_takeover.async_apply(
                settings, {**current, "enabled": False}
            )

    async def _async_release_dmx(self) -> None:
        """The effects ended: sACN as it was before them."""
        settings = self.coordinator.app_settings
        if settings is None or not self.coordinator.dmx_takeover.active:
            return
        try:
            await self.coordinator.dmx_takeover.async_restore(settings)
        except (HomeAssistantError, LaMetricApiError) as error:
            LOGGER.warning("sACN settings not restored yet: %s", error)

    async def _async_sacn_send(self, matrix: Any, rgb: bytes) -> None:
        try:
            universes = frame_universes(matrix, rgb)
        except ValueError as error:
            raise ServiceValidationError(str(error)) from error
        await self._async_stop_sacn_renderer()
        sender = self.coordinator.sacn_sender
        if not isinstance(sender, SacnSender) or (
            sender.host != self.coordinator.device.host
        ):
            if isinstance(sender, SacnSender):
                await sender.async_stop()
            sender = SacnSender(
                self.coordinator.device.host, self.coordinator.config_entry.entry_id
            )
            self.coordinator.sacn_sender = sender
        await sender.async_send(universes)

    async def _async_send_sacn_frame(self, rgb_data: bytes) -> None:
        """Send one RGB frame (matrix width x height, row by row) by sACN."""
        matrix = await self._async_sacn_matrix()
        await self._async_sacn_send(matrix, rgb_data)

    async def _async_sacn_test_pattern(
        self,
        pattern: str,
        size: int = 2,
        color: tuple[int, int, int] | None = None,
    ) -> None:
        """Send a test pattern by sACN (panels, white, checker, gradient, off)."""
        matrix = await self._async_sacn_matrix()
        labels = None
        if pattern == "panels":
            grid = await self._async_sacn_grid(matrix)
            labels = panel_labels(grid, matrix.width, matrix.height, (0, 0))
        frame = pattern_frame(
            pattern,
            matrix.width,
            matrix.height,
            labels=labels,
            size=size,
            color=color or (255, 255, 255),
        )
        await self._async_sacn_send(matrix, frame)

    async def _async_halt_sacn(self) -> None:
        """Stop sending by sACN (another effect or input follows)."""
        await self._async_stop_sacn_renderer()
        if isinstance(sender := self.coordinator.sacn_sender, SacnSender):
            await sender.async_stop()

    async def _async_stop_sacn(self) -> None:
        """Action stop_sacn: stop sending; sACN settings as before the effects."""
        await self._async_halt_sacn()
        await self._async_release_dmx()

    async def _async_sacn_grid(self, matrix: SacnMatrix) -> Grid:
        """The panels in matrix coordinates (triangle or pixel grid)."""
        layout = await self.coordinator.async_get_sky_layout()
        area = await self._async_raw_area(matrix.triangle)
        return matrix_grid(
            layout.triangle if matrix.triangle else layout.pixel,
            (int(area.get("x") or 0), int(area.get("y") or 0)),
        )

    async def _async_sacn_mask(
        self, mask: str | None, size: tuple[int, int]
    ) -> bytes | None:
        """A mask rasterized on the sACN matrix (None: no mask)."""
        if mask is None or mask == STREAM_MASK_NONE or self._sacn_grid is None:
            return None
        layout = await self.coordinator.async_get_sky_layout()
        return await self.coordinator.async_get_sky_mask(
            mask, layout, *size, grid=self._sacn_grid
        )

    async def _async_start_sacn_effect(self, **options: Any) -> None:
        """Play an effect on the sACN matrix (every LED cell its own pixels)."""
        options = dict(options)
        clock = options.pop(CONF_STREAM_CLOCK, False)
        clock_color = options.pop(CONF_STREAM_CLOCK_COLOR, None)
        if clock_color is not None and not clock:
            raise ServiceValidationError("clock_color requires clock to be enabled")
        mask = options.pop(CONF_STREAM_MASK, None)
        fps = options.pop(CONF_STREAM_FPS, MAX_FPS)
        motion_spec = options.pop(CONF_STREAM_MOTION, None)
        fading_spec = options.pop(CONF_STREAM_FADING_PIXELS, None)
        effect_name = options.pop(CONF_STREAM_EFFECT)
        shown_options = dict(options)
        await self._async_resolve_icon(options)
        await self._async_resolve_gif(options)
        await self._async_halt_sacn()
        matrix = await self._async_sacn_matrix()
        await self.coordinator.async_refresh_sky_layout()  # arrangement changed?
        width, height = matrix.width, matrix.height
        grid = await self._async_sacn_grid(matrix)
        try:
            effect = EFFECTS[effect_name](width, height, options)
            if getattr(effect, "NEEDS_LAYOUT", False):
                effect.seams_right = True  # type: ignore[attr-defined]
                effect.grid = grid  # type: ignore[attr-defined]
            motion = _build_motion(width, height, motion_spec)
            fading_pixels = _build_fading_pixels(width, height, fading_spec)
        except ValueError as error:
            raise ServiceValidationError(str(error)) from error
        self._sacn_grid = grid
        # without a mask of its own the effect shows the one chosen in "Mask"
        self._sacn_follows_mask = mask is None
        self._sacn_mask_id = self.coordinator.selected_mask_id
        if mask is None:
            mask = self._sacn_mask_id
        cells = await self._async_sacn_mask(mask, (width, height))
        layout = await self.coordinator.async_get_sky_layout()
        # the clock is drawn on the pixel grid: where each matrix pixel lies there
        clock_map = await self.hass.async_add_executor_job(
            pixel_cell_map, layout, grid, width, height
        )
        try:
            address = await async_resolve(self.coordinator.device.host)
        except OSError as error:
            raise HomeAssistantError(
                f"Cannot resolve the SKY at {self.coordinator.device.host}: {error}"
            ) from error
        output = SacnOutput(address, self.coordinator.config_entry.entry_id, matrix)
        try:
            renderer = SkyRenderer(
                self.hass,
                effect=effect,
                fps=fps,
                mask=cells,
                layout=layout,
                clock=clock,
                clock_color=clock_color,
                clock_map=clock_map,
                motion=motion,
                fading_pixels=fading_pixels,
                output=output,
                on_stopped=self._sacn_renderer_stopped,
            )
            self._sacn_renderer = renderer
            self._sacn_effect_name = effect_name
            await renderer.async_start()
        except ValueError as error:
            self._sacn_renderer = None
            raise ServiceValidationError(str(error)) from error
        self.coordinator.effect_output = OUTPUT_SACN

        def _sacn_frame() -> tuple[bytes, int, int, bool, Grid] | None:
            data = renderer.last_frame
            if data is None:
                return None
            return (data, width, height, matrix.triangle, grid)

        self.coordinator.sacn_frame = _sacn_frame
        self.coordinator.stream_source = SOURCE_SCRIPT
        self.coordinator.stream_template = None
        self.coordinator.stream_controls = _effect_controls(
            effect_name,
            shown_options.get(CONF_STREAM_COLORS),
            effect,
            shown_options,
            clock=clock,
            clock_color=clock_color,
            motion=motion,
            fading_pixels=fading_pixels,
            motion_spec=motion_spec,
            fading_spec=fading_spec,
        )
        self.coordinator.async_update_listeners()
        self.async_write_ha_state()

    @callback
    def _sacn_renderer_stopped(self) -> None:
        """An sACN effect ended on its own: forget it, sACN as before."""
        self._sacn_renderer = None
        self._forget_sacn_effect()
        self.async_write_ha_state()
        self.hass.async_create_task(self._async_release_dmx())

    def _forget_sacn_effect(self) -> None:
        self.coordinator.sacn_frame = None
        if self.coordinator.effect_output == OUTPUT_SACN:
            self.coordinator.effect_output = None
            self.coordinator.stream_template = None
            self.coordinator.stream_source = None
            self.coordinator.stream_controls = {}
            self.coordinator.async_update_listeners()

    async def _async_stop_sacn_renderer(self) -> None:
        """Stop the effect running on the sACN matrix, if any."""
        renderer, self._sacn_renderer = self._sacn_renderer, None
        if renderer is not None:
            await renderer.async_stop()
        self._forget_sacn_effect()

    @property
    def active_renderer(self) -> SkyRenderer | None:
        """The renderer of the running effect (stream or sACN)."""
        for renderer in (self._renderer, self._sacn_renderer):
            if renderer is not None and renderer.running:
                return renderer
        return None

    async def _async_apply_stream_overlays(
        self,
        session_id: str,
        rgb_data: bytes,
        clock: bool,
        clock_color: tuple[int, int, int] | None,
        mask: str | None,
    ) -> bytes:
        """Apply the selected mask and clock to one complete frame."""
        if clock_color is not None and not clock:
            raise ServiceValidationError("clock_color requires clock to be enabled")
        if mask == STREAM_MASK_NONE:
            mask = None
        elif mask is None and self.coordinator.selected_mask_id is not None:
            if (
                session_id != self._stream_session_id
                or self._stream_render_mode is None
            ):
                raise ServiceValidationError(
                    "Mask selection requires a stream started by this integration"
                )
            if self._stream_render_mode == CanvasRenderMode.TRIANGLE:
                mask = self.coordinator.selected_mask_id
        if clock or mask is not None:
            if (
                session_id != self._stream_session_id
                or self._stream_render_mode is None
            ):
                raise ServiceValidationError(
                    "Rendering requires a stream started by this integration"
                )
            if (
                mask is not None
                and self._stream_render_mode != CanvasRenderMode.TRIANGLE
            ):
                raise ServiceValidationError("Masks require triangle render mode")
            stream = self.coordinator.stream_state
            if stream is None:
                raise ServiceValidationError("Stream canvas information is unavailable")
            canvas = (
                stream.canvas.triangle
                if self._stream_render_mode == CanvasRenderMode.TRIANGLE
                else stream.canvas.pixel
            )
            layout = await self.coordinator.async_get_sky_layout()
            width, height = canvas.size.width, canvas.size.height
            if len(rgb_data) != width * height * 3:
                raise ServiceValidationError(
                    "Frame size does not match the stream canvas"
                )
            if len(rgb_data) > 65535:
                raise ServiceValidationError("Frame exceeds the LMSP size limit")
            if mask is not None:
                cells = await self.coordinator.async_get_sky_mask(
                    mask, layout, width, height
                )
                output = bytearray(rgb_data)
                for index, value in enumerate(cells):
                    if not value:
                        output[index * 3 : index * 3 + 3] = b"\0\0\0"
                rgb_data = bytes(output)
            if clock:
                try:
                    rgb_data = render_clock(
                        rgb_data,
                        width,
                        height,
                        layout,
                        dt_util.now(),
                        clock_color or (255, 255, 255),
                    )
                except ValueError as error:
                    raise ServiceValidationError(str(error)) from error
        return rgb_data


class EffectSkyLight(LaMetricLightEntity):
    """The SKY light (on/off, brightness) repeated on every effect device.

    Controls the same SKY as the light on the SKY device itself, so the
    SKY can be switched and dimmed from each effect's device page. Streams
    stay with the SKY device's own light.
    """

    _attr_name = "SKY"

    def __init__(
        self,
        coordinator: LaMetricCoordinator,
        description: LightEntityDescription,
        ref: str,
        device_info: DeviceInfo,
    ) -> None:
        """Attach a copy of the SKY light to an effect device."""
        super().__init__(coordinator, description)
        self._attr_unique_id = f"{coordinator.data.serial_number}-{ref}-sky_light"
        self._attr_device_info = device_info

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Stream details stay on the SKY device's own light."""
        return {}

    async def async_will_remove_from_hass(self) -> None:
        """Nothing streams here: leave the SKY's stream alone."""
        await LaMetricEntity.async_will_remove_from_hass(self)
