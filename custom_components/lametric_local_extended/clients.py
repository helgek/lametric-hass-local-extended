"""Device clients that never issue GET requests during a local stream."""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from aiohttp import hdrs
from homeassistant.exceptions import HomeAssistantError
from lametric import (
    LaMetricDevice,
    LaMetricPrivateApiError,
    LaMetricPrivateDevice,
    StreamState,
)
from lametric.private_api import JSONValue


def require_idle(streaming: bool) -> None:
    """Reject uncached reads while frames are being streamed."""
    if streaming:
        raise HomeAssistantError(
            "Device data is not cached; stop the stream before fetching it"
        )


@dataclass
class StreamingDevice(LaMetricDevice):
    """Use cached stream metadata and block all other GET requests."""

    is_streaming: Callable[[], bool] = lambda: False
    cached_stream_state: StreamState | None = None
    # set by the slow poll during a stream: device state and stream status
    # may be read then (every couple of minutes)
    reads_allowed: bool = False

    async def _handle_api_request(
        self,
        uri: str,
        method: str = hdrs.METH_GET,
        data: dict[str, Any] | None = None,
    ) -> Any:
        # lametric-py 3: every request goes through here (no retries inside)
        if method == hdrs.METH_GET and not self.reads_allowed:
            require_idle(self.is_streaming())
        return await super()._handle_api_request(uri=uri, method=method, data=data)

    @property
    async def stream_state(self) -> StreamState:
        """Serve the metadata fetched before start, including the library's read."""
        if self.is_streaming() and not self.reads_allowed:
            if self.cached_stream_state is None:
                raise HomeAssistantError("Stream canvas information is unavailable")
            return self.cached_stream_state
        return await super().stream_state


@dataclass
class StreamingPrivateDevice(LaMetricPrivateDevice):
    """Block private API GETs, including reads hidden inside write operations.

    Reads without authorisation (the login challenge) stay allowed during a
    stream. A key the SKY rejects (401/403) is retried once with the other
    credentials (web portal login <-> device API key); the ones that work are
    kept.
    """

    is_streaming: Callable[[], bool] = lambda: False
    fallback: tuple[str, str] | None = field(default=None, repr=False)

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,
        authorised: bool = True,
    ) -> JSONValue:
        if method == hdrs.METH_GET and authorised:
            require_idle(self.is_streaming())
        try:
            return await super()._request(
                method, path, json=json, authorised=authorised
            )
        except LaMetricPrivateApiError as error:
            if (
                not authorised
                or self.fallback is None
                or error.status
                not in (
                    401,
                    403,
                )
            ):
                raise
            (self.key, self.password), self.fallback = (
                self.fallback,
                (self.key, self.password),
            )
            return await super()._request(
                method, path, json=json, authorised=authorised
            )

    async def download(self, url: str, max_bytes: int = 512 * 1024) -> bytes:
        require_idle(self.is_streaming())
        return await super().download(url, max_bytes)
