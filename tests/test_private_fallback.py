"""Private API: a rejected key is retried with the other credentials."""

from __future__ import annotations

import asyncio
from unittest.mock import MagicMock, patch

import pytest
from lametric import LaMetricPrivateApiError, LaMetricPrivateDevice

from custom_components.lametric_local_extended.clients import StreamingPrivateDevice
from custom_components.lametric_local_extended.private_api import (
    LaMetricPrivateApi,
    LaMetricPrivateApiAuthError,
)


def test_private_api_switches_to_the_fallback_and_keeps_it() -> None:
    api = LaMetricPrivateApi(
        "sky", MagicMock(), key="portal", password="pw", fallback=("device", "")
    )
    used: list[str | None] = []

    async def request(method, path, json, authorised):
        used.append(api._key)
        if api._key == "portal":
            raise LaMetricPrivateApiAuthError("rejected", 401)
        return {"ok": True}

    api._do_request = request  # type: ignore[method-assign]
    assert asyncio.run(api._request("GET", "/api/v1/dmx")) == {"ok": True}
    assert asyncio.run(api._request("GET", "/api/v1/dmx")) == {"ok": True}
    assert used == ["portal", "device", "device"]


def test_private_api_without_fallback_raises() -> None:
    api = LaMetricPrivateApi("sky", MagicMock(), key="portal")

    async def request(*_args):
        raise LaMetricPrivateApiAuthError("rejected", 403)

    api._do_request = request  # type: ignore[method-assign]
    with pytest.raises(LaMetricPrivateApiAuthError):
        asyncio.run(api._request("GET", "/api/v1/dmx"))


def test_streaming_device_retries_with_the_fallback() -> None:
    device = StreamingPrivateDevice(
        host="sky", key="portal", password="pw", fallback=("device", "")
    )
    keys: list[str] = []

    async def request(self, method, path, *, json=None, authorised=True):
        keys.append(self.key)
        if self.key == "portal":
            raise LaMetricPrivateApiError("rejected", 401)
        return {"ok": True}

    with patch.object(LaMetricPrivateDevice, "_request", request):
        assert asyncio.run(device._request("GET", "/api/v1/layout")) == {"ok": True}
    assert keys == ["portal", "device"]
    assert device.key == "device"


def test_streaming_device_allows_the_login_challenge_while_streaming() -> None:
    device = StreamingPrivateDevice(host="sky", key="k", is_streaming=lambda: True)

    async def request(self, method, path, *, json=None, authorised=True):
        return {"state": "in-progress"}

    with patch.object(LaMetricPrivateDevice, "_request", request):
        assert asyncio.run(
            device._request("GET", "/api/v1/user/challenge/x", authorised=False)
        ) == {"state": "in-progress"}
        with pytest.raises(Exception, match="stop the stream"):
            asyncio.run(device._request("GET", "/api/v1/layout"))


def test_stream_ended_elsewhere_is_noticed_after_two_slow_polls() -> None:
    from unittest.mock import AsyncMock

    from custom_components.lametric_local_extended.coordinator import (
        LaMetricCoordinator,
    )

    coordinator = MagicMock()
    coordinator._stream_gone_polls = 0
    coordinator._async_fetch_device_state = AsyncMock()
    stream = MagicMock(status="idle")

    async def stream_state():
        assert coordinator.device.reads_allowed is True  # reads allowed now
        return stream

    type(coordinator.device).stream_state = property(lambda _self: stream_state())
    poll = LaMetricCoordinator._async_poll_during_stream
    last = MagicMock()
    # only the stream status is read; the device state stays as it was
    assert asyncio.run(poll(coordinator, last)) is last
    coordinator._async_fetch_device_state.assert_not_awaited()
    coordinator.config_entry.async_create_background_task.assert_not_called()
    assert coordinator.device.reads_allowed is False
    asyncio.run(poll(coordinator, MagicMock()))
    coordinator.config_entry.async_create_background_task.assert_called_once()
    coordinator._async_stream_ended.assert_called_once()
