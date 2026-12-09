"""Borrow the SKY's sACN/DMX configuration for an effect and give it back.

An effect needs sACN set up in a certain way: a stream needs sACN off, an
sACN effect needs it on in mode Matrix with the panels of the current layout.
Before the first change the whole configuration is kept - on or off, the
mode (Matrix, Panel Lamp, Shape Lamp), the universes and addresses of every
mode and the SKY's own sACN effect - and written back when the effects end.

The kept configuration is stored, so it comes back after a restart of Home
Assistant during an effect too. If the configuration was changed by someone
else while the effect ran (the SKY's web admin, the sACN entities), that
change stays: nothing is written back over it.
"""

from __future__ import annotations

import copy
from typing import Any, Final

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN, LOGGER

UNIVERSE_CHANNELS: Final = 510  # 170 RGB pixels a universe


def matrix_config(
    current: dict[str, Any], area: dict[str, Any], *, triangle: bool = True
) -> dict[str, Any]:
    """``current`` switched on in mode Matrix for ``area`` of the layout.

    Universe and address of the first pixel group stay as they are (1 / 1 by
    default); the pixel groups follow one another, 170 pixels a universe.
    """
    width, height = int(area.get("width") or 0), int(area.get("height") or 0)
    if width <= 0 or height <= 0:
        raise ValueError("The layout has no area for the sACN matrix")
    mapping = dict(current.get("matrix_mapping") or {})
    groups = mapping.get("data_mapping") or []
    first = groups[0] if groups and isinstance(groups[0], dict) else {}
    universe = int(first.get("uni") or 1)
    address = int(first.get("address") or 1)
    channels = width * height * 3
    data_mapping = []
    while channels > 0:
        room = UNIVERSE_CHANNELS - (address - 1)
        if room < 3:  # no whole pixel left in this universe
            universe, address = universe + 1, 1
            continue
        length = min(room - room % 3, channels)
        data_mapping.append({"uni": universe, "address": address, "len": length})
        channels -= length
        universe, address = universe + 1, 1
    mapping |= {
        "display_mode": "triangulated" if triangle else "pixalated",
        "matrix_size": {"width": width, "height": height},
        "data_direction": "rows",
        "data_mapping": data_mapping,
    }
    return {
        **current,
        "enabled": True,
        "fixture_mode": "matrix",
        "matrix_mapping": mapping,
    }


def same_matrix(current: dict[str, Any], wanted: dict[str, Any]) -> bool:
    """Whether ``current`` already is the matrix ``wanted`` asks for."""
    if not current.get("enabled") or current.get("fixture_mode") != "matrix":
        return False
    have = current.get("matrix_mapping") or {}
    want = wanted.get("matrix_mapping") or {}
    if any(
        have.get(key) != want.get(key)
        for key in ("display_mode", "matrix_size", "data_direction")
    ):
        return False
    covered = sum(
        int(group.get("len") or 0) for group in have.get("data_mapping") or []
    )
    size = want["matrix_size"]
    return covered >= int(size["width"]) * int(size["height"]) * 3


class DmxTakeover:
    """Keeps the configuration from before the effects of one SKY."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        """Prepare the store of the kept configuration."""
        self._store: Store[dict[str, Any]] = Store(
            hass, 1, f"{DOMAIN}.dmx_takeover.{entry_id}", atomic_writes=True
        )
        self._loaded = False
        self.kept: dict[str, Any] | None = None  # before the effects
        self.applied: dict[str, Any] | None = None  # as the effects left it

    async def _async_load(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        stored = await self._store.async_load()
        if isinstance(stored, dict) and isinstance(stored.get("kept"), dict):
            self.kept = stored["kept"]
            applied = stored.get("applied")
            self.applied = applied if isinstance(applied, dict) else None

    async def _async_save(self) -> None:
        if self.kept is None:
            await self._store.async_remove()
        else:
            await self._store.async_save({"kept": self.kept, "applied": self.applied})

    @property
    def active(self) -> bool:
        """Whether a configuration is (or may be, not loaded yet) kept."""
        return not self._loaded or self.kept is not None

    async def async_apply(self, settings: Any, wanted: dict[str, Any]) -> None:
        """Write ``wanted``, keeping the configuration before the first change."""
        await self._async_load()
        current = await settings._async_read_dmx() or {}  # noqa: SLF001
        if self.kept is None:
            self.kept = copy.deepcopy(current)
        if current != wanted:
            await settings.async_write_dmx(wanted)
            current = await settings._async_read_dmx() or wanted  # noqa: SLF001
        self.applied = copy.deepcopy(current)
        await self._async_save()

    async def async_restore(self, settings: Any) -> bool:
        """Write the kept configuration back; False if there was none.

        Not written back when the configuration was changed meanwhile.
        """
        await self._async_load()
        if self.kept is None:
            return False
        current = await settings._async_read_dmx() or {}  # noqa: SLF001
        if self.applied is not None and current != self.applied:
            LOGGER.info(
                "sACN settings were changed during the effect; they stay as they are"
            )
        elif current != self.kept:
            await settings.async_write_dmx(self.kept)  # kept if this fails
        self.kept = self.applied = None
        await self._async_save()
        return True
