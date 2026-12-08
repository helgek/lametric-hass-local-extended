"""How often and how gently the SKY is asked: fixed values.

Found in a polling experiment on a SKY (04.-11.11.2026): the SKY's HTTPS API
stalls for 10-35 s now and then by itself; load from the integration does not
cause it, long pauses between polls make it worse. Frequent light polls keep
it responsive, and short stalls are bridged by retries and by keeping the
last state for a few failed polls.

``Polling`` keeps the interface of the experiment's tuning object (``get``
plus measurement hooks that do nothing now), so the coordinators read their
values in one place.
"""

from __future__ import annotations

from typing import Any

POLLING: dict[str, Any] = {
    # device API (/api/v2) poll
    "main_interval": 12,  # seconds
    "apps_every_poll": False,  # installed apps on every poll (else every 180 s)
    "stream_state": True,  # read the stream state on every poll
    # private API (/api/v1) poll
    "settings_interval": 60,  # seconds
    "full_refresh": 1800,  # seconds between reads of all apps / effects
    "request_gap": 0.2,  # pause before every private API request (s)
    "parallel": 1,  # apps read at the same time on a full refresh
    # while the SKY is off: no apps / stream reads, no settings polls
    # (full refreshes still run every full_refresh)
    "skip_when_off": True,
    # device API: retries within one poll, and failed polls in a row that
    # keep the last state before the SKY is shown unavailable
    "retries": 1,
    "retry_delay": 2.0,
    "tolerate_failures": 2,
}


class Polling:
    """The fixed polling values of one SKY."""

    def get(self, key: str) -> Any:
        """One value."""
        return POLLING[key]

    async def async_refresh(self) -> None:
        """Nothing to re-read: the values are fixed."""

    def record(self, kind: str, seconds: float, error: str | None) -> None:
        """No measurements are kept."""

    def record_v1(
        self, method: str, path: str, seconds: float, error: str | None
    ) -> None:
        """No measurements are kept."""

    def poll_failed(self, reason: str) -> None:
        """No measurements are kept."""

    def mark_shown(self) -> None:
        """No measurements are kept."""

    def poll_ok(self, came_back_on: bool | None = None) -> None:
        """No measurements are kept."""

    async def async_tick(self, poll_seconds: float) -> None:
        """No measurements are kept."""
