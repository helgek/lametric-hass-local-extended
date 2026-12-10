"""The "SKY Effects" device."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from custom_components.lametric_local_extended.stream_device import (
    StreamAngleNumber,
    StreamClockColorSelect,
    StreamSourceSensor,
    StreamTemplateSelect,
    StreamWavesSwitch,
    stream_device_info,
)


def _coordinator(streaming: bool = True) -> MagicMock:
    coordinator = MagicMock()
    coordinator.data.serial_number = "SERIAL"
    coordinator.data.name = "SKY"
    coordinator.data.wifi.mac = None
    coordinator.data.bluetooth.mac = None
    coordinator.config_entry.entry_id = "entry"
    coordinator.streaming = streaming
    coordinator.effect_active = streaming
    coordinator.last_update_success = True
    coordinator.stream_source = "music"
    coordinator.stream_template = "Music"
    coordinator.stream_controls = {
        "effect": "gradient",
        "clock": False,
        "clock_color": None,
        "waves": True,
        "sparkle": False,
        "gradient_angle": 45.0,
        "wave_seconds": 5.0,
    }
    light = MagicMock()
    light._renderer.running = True
    light.active_renderer = light._renderer
    light._async_update_effect = AsyncMock()
    light.async_start_template = AsyncMock()
    coordinator.stream_light = light
    return coordinator


def _make(cls, coordinator):
    hass = MagicMock()
    with patch(
        "custom_components.lametric_local_extended.stream_device.dr.async_get"
    ) as registry:
        registry.return_value.async_get_or_create.return_value.id = "sky-device"
        return cls(hass, coordinator)


def test_device_hangs_below_the_sky() -> None:
    coordinator = _coordinator()
    with patch(
        "custom_components.lametric_local_extended.stream_device.dr.async_get"
    ) as registry:
        registry.return_value.async_get_or_create.return_value.id = "sky-device"
        info = stream_device_info(MagicMock(), coordinator)
    assert info["identifiers"] == {("lametric_local_extended", "SERIAL-stream")}
    assert info["name"] == "SKY Effects"
    assert info["via_device_id"] == "sky-device"


def test_template_select_shows_and_starts_templates() -> None:
    coordinator = _coordinator()
    select = _make(StreamTemplateSelect, coordinator)
    assert select.current_option.endswith(" Music")  # numbered as the apps
    assert select.options[1] == "01 Starry sky"
    asyncio.run(select.async_select_option("01 Starry sky"))
    coordinator.stream_light.async_start_template.assert_awaited_once_with("Starry sky")
    asyncio.run(select.async_select_option("Break"))  # a plain name works too
    coordinator.stream_light.async_start_template.assert_awaited_with("Break")
    coordinator.streaming = coordinator.effect_active = False
    assert select.current_option == "Off"


def test_live_controls_change_the_running_renderer() -> None:
    coordinator = _coordinator()
    waves = _make(StreamWavesSwitch, coordinator)
    assert waves.available and waves.is_on
    asyncio.run(waves.async_turn_off())
    coordinator.stream_light._async_update_effect.assert_awaited_with(motion=None)
    angle = _make(StreamAngleNumber, coordinator)
    assert angle.native_value == 45.0
    asyncio.run(angle.async_set_native_value(90))
    kwargs = coordinator.stream_light._async_update_effect.await_args.kwargs
    assert kwargs["gradient_angle"] == 90.0
    assert kwargs["motion"][1]["gradient_angle"] == 90.0  # waves turn along
    color = _make(StreamClockColorSelect, coordinator)
    assert color.current_option == "Auto"
    asyncio.run(color.async_select_option("Amber"))
    coordinator.stream_light._async_update_effect.assert_awaited_with(
        clock=True, clock_color=(255, 110, 0)
    )
    coordinator.streaming = coordinator.effect_active = False
    assert not waves.available


def test_source_sensor() -> None:
    coordinator = _coordinator()
    sensor = _make(StreamSourceSensor, coordinator)
    assert sensor.native_value == "music"
    assert sensor.extra_state_attributes["template"] == "Music"
    coordinator.streaming = coordinator.effect_active = False
    assert sensor.native_value == "off"


def test_colours_change_live_and_are_kept_for_the_template() -> None:
    from custom_components.lametric_local_extended.stream_device import (
        StreamColorLight,
    )

    coordinator = _coordinator()
    coordinator.stream_controls["colors"] = [[255, 0, 0], [0, 0, 255]]
    coordinator.stream_custom = {}
    coordinator.stream_light._renderer.effect.OPTIONS = frozenset({"colors"})
    hass = MagicMock()
    with patch("custom_components.lametric_local_extended.stream_device.dr.async_get"):
        second = StreamColorLight(hass, coordinator, 1)
        third = StreamColorLight(hass, coordinator, 2)
    assert second.rgb_color == (0, 0, 255) and not third.is_on
    asyncio.run(third.async_turn_on(rgb_color=(0, 255, 0)))
    update = coordinator.stream_light._async_update_effect
    assert update.await_args.kwargs["colors"] == [(255, 0, 0), (0, 0, 255), (0, 255, 0)]
    # kept for the running template ("Music")
    assert coordinator.stream_custom["Music"]["colors"] == [
        [255, 0, 0],
        [0, 0, 255],
        [0, 255, 0],
    ]
    coordinator.save_stream_custom.assert_called()
    # a gradient keeps two colours
    try:
        asyncio.run(second.async_turn_off())
    except Exception as error:  # noqa: BLE001
        assert "at least 2" in str(error)
    else:
        raise AssertionError("removing below two colours must fail")


def test_music_player_and_start_button() -> None:
    from custom_components.lametric_local_extended.stream_device import (
        StreamMusicPlayerSelect,
        StreamStartButton,
    )

    coordinator = _coordinator()
    coordinator.stream_custom = {"_settings": {"last_template": "Fireworks"}}
    select = _make(StreamMusicPlayerSelect, coordinator)
    select.hass = MagicMock()
    select.hass.states.async_entity_ids.return_value = [
        "media_player.spotify",
        "media_player.sonos",
    ]
    select.async_write_ha_state = MagicMock()
    assert select.current_option == "media_player.spotify"
    asyncio.run(select.async_select_option("media_player.sonos"))
    assert (
        coordinator.stream_custom["_settings"]["music_player"] == "media_player.sonos"
    )
    button = _make(StreamStartButton, coordinator)
    asyncio.run(button.async_press())
    coordinator.stream_light.async_start_template.assert_awaited_with("Fireworks")


def test_active_effect_sensor_shows_the_stream() -> None:
    from custom_components.lametric_local_extended.sensor import (
        LaMetricActiveEffectSensor,
    )

    coordinator = _coordinator()
    coordinator.dmx_active = False
    sensor = LaMetricActiveEffectSensor(coordinator)
    assert sensor.native_value == "Stream: Music"
    assert sensor.extra_state_attributes == {
        "stream_source": "music",
        "stream_template": "Music",
    }
    coordinator.stream_template = None
    assert sensor.native_value == "Stream"


def test_colour_presets_set_and_show_the_colours() -> None:
    from custom_components.lametric_local_extended.color_presets import COLOR_PRESETS
    from custom_components.lametric_local_extended.stream_device import (
        PRESET_CUSTOM,
        StreamColorPresetSelect,
    )

    coordinator = _coordinator()
    coordinator.stream_custom = {}
    coordinator.stream_light._renderer.effect.OPTIONS = frozenset({"colors"})
    coordinator.stream_controls["colors"] = [[1, 2, 3]]
    hass = MagicMock()
    with patch("custom_components.lametric_local_extended.stream_device.dr.async_get"):
        palettes = StreamColorPresetSelect(hass, coordinator)
        countries = StreamColorPresetSelect(hass, coordinator, "countries")
    assert palettes.current_option == PRESET_CUSTOM
    name = next(iter(COLOR_PRESETS))
    assert name[:2].isdigit()  # numbered as in the apps
    asyncio.run(palettes.async_select_option(name))
    colors = coordinator.stream_light._async_update_effect.await_args.kwargs["colors"]
    coordinator.stream_controls["colors"] = [list(c) for c in colors]
    assert palettes.current_option == name
    assert not countries.entity_registry_enabled_default  # an "extra" group


def test_show_switch_groups() -> None:
    from custom_components.lametric_local_extended.stream_device import SHOW_GROUPS

    assert SHOW_GROUPS["colors_11_19"]("color_11")
    assert not SHOW_GROUPS["colors_11_19"]("color_10")
    assert not SHOW_GROUPS["colors_11_19"]("color_preset")
    assert SHOW_GROUPS["countries"]("color_preset_countries_overview")
    assert SHOW_GROUPS["themes"]("color_preset_festival")
    assert not SHOW_GROUPS["themes"]("color_preset")
