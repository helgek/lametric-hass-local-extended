"""The "SKY Stream" device."""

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
    light._async_update_stream_renderer = AsyncMock()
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
    assert info["name"] == "SKY Stream"
    assert info["via_device_id"] == "sky-device"


def test_template_select_shows_and_starts_templates() -> None:
    coordinator = _coordinator()
    select = _make(StreamTemplateSelect, coordinator)
    assert select.current_option == "Music"
    asyncio.run(select.async_select_option("Starry sky"))
    coordinator.stream_light.async_start_template.assert_awaited_once_with("Starry sky")
    coordinator.streaming = False
    assert select.current_option == "Off"


def test_live_controls_change_the_running_renderer() -> None:
    coordinator = _coordinator()
    waves = _make(StreamWavesSwitch, coordinator)
    assert waves.available and waves.is_on
    asyncio.run(waves.async_turn_off())
    coordinator.stream_light._async_update_stream_renderer.assert_awaited_with(
        motion=None
    )
    angle = _make(StreamAngleNumber, coordinator)
    assert angle.native_value == 45.0
    asyncio.run(angle.async_set_native_value(90))
    kwargs = coordinator.stream_light._async_update_stream_renderer.await_args.kwargs
    assert kwargs["gradient_angle"] == 90.0
    assert kwargs["motion"][1]["gradient_angle"] == 90.0  # waves turn along
    color = _make(StreamClockColorSelect, coordinator)
    assert color.current_option == "Auto"
    asyncio.run(color.async_select_option("Amber"))
    coordinator.stream_light._async_update_stream_renderer.assert_awaited_with(
        clock=True, clock_color=(255, 110, 0)
    )
    coordinator.streaming = False
    assert not waves.available


def test_source_sensor() -> None:
    coordinator = _coordinator()
    sensor = _make(StreamSourceSensor, coordinator)
    assert sensor.native_value == "music"
    assert sensor.extra_state_attributes == {"template": "Music", "effect": "gradient"}
    coordinator.streaming = False
    assert sensor.native_value == "off"
