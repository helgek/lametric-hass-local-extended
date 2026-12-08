"""Switches that show or hide a whole group of an app's / effect's entities.

Many entities of an app / effect start disabled (debug settings, gradient
colours 11-19, the integration's presets and pictures, the icon library,
Delete app / effect). Each **Show …** switch on the app's / effect's device
enables or disables its group at once, instead of one entity after the
other. Home Assistant reloads the integration once after entities were
enabled.

effect_entities imports this module only when building entities, so it can
use effect_entities' base class.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import CALLBACK_TYPE, Event, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_call_later

from .const import CONF_ICON_LIBRARY, CONF_ICON_LIBRARY_APPS
from .effect_entities import (
    NAME_FIELD,
    LaMetricEffectEntity,
    live_color_lists,
    preset_fields,
    preset_name,
    setting_id,
    setting_label,
)
from .effect_metadata import (
    KIND_CLOCK_ICON,
    KIND_GIF_LIST,
    KIND_GRADIENT,
    EffectMeta,
)
from .icon_library import FOLLOWERS, SEARCH_SUFFIX

if TYPE_CHECKING:
    from homeassistant.helpers.entity import Entity

    from .app_settings import SkyAppSettingsCoordinator
    from .coordinator import LaMetricCoordinator
    from .effect_entities import EffectPlace

_THEMES = r"(festival|pride|nature|city|art|sports|accessible)"
_ICON_TAILS = (SEARCH_SUFFIX, *(suffix for _, suffix in FOLLOWERS))


def _one_of(*tails: str) -> Callable[[str], bool]:
    """Member test: one of these unique-id tails."""
    return lambda tail: tail in tails


def _matching(pattern: re.Pattern[str], fid: str) -> Callable[[str], bool]:
    """Member test: the pattern matches, for this setting."""

    def member(tail: str) -> bool:
        match = pattern.match(tail)
        return bool(match and match[1] == fid)

    return member


def _upper_stops(fid: str) -> Callable[[str], bool]:
    """Member test: gradient colours 11-19 of this setting."""

    def member(tail: str) -> bool:
        match = _STOP.match(tail)
        return bool(match and match[1] == fid and int(match[2]) >= 10)

    return member


def _icon_library(fid: str) -> Callable[[str], bool]:
    """Member test: this setting's icon library entities."""
    return lambda tail: tail.startswith(f"{fid}-") and tail.endswith(_ICON_TAILS)


_STOP = re.compile(r"^(.*)-stop(\d+)$")
_THEME = re.compile(rf"^(.*)-{_THEMES}_preset(-overview)?$")
_FLAGS = re.compile(r"^(.*)-(country|pride)_flags(_preview|_overview)?$")


def _groups(ref: str, meta: EffectMeta) -> list[tuple[str, str, Callable[[str], bool]]]:
    """The groups an app / effect has: (key, switch name, member test).

    One switch per setting for the presets, named like the setting's
    dropdowns ("Show Background colors preset: countries (extra)"). The
    test gets the part of a unique id after "<serial>-<ref>-".
    """
    from .icon_library_entities import icon_library_name  # noqa: PLC0415

    fields = meta.fields
    groups: list[tuple[str, str, Callable[[str], bool]]] = []
    debug = {setting_id(f.key) for f in fields if f.debug}
    if debug:
        groups.append(("debug", "Show debug settings", lambda t: t in debug))
    colour_fields = [f for f in fields if preset_fields(f)]
    colour_fields += live_color_lists(ref, fields)
    for field in colour_fields:
        fid = setting_id(field.key)
        setting = setting_label(field)
        if field.kind == KIND_GRADIENT:
            groups += [
                (
                    f"{fid}-colors",
                    f"Show {field.label} - color 11-19",
                    _upper_stops(fid),
                ),
                (
                    f"{fid}-palettes",
                    f"Show {preset_name(setting, 'palettes')}",
                    _one_of(f"{fid}-color_preset", f"{fid}-color_preset-overview"),
                ),
            ]
        groups += [
            (
                f"{fid}-countries",
                f"Show {preset_name(setting, 'countries')}",
                _one_of(
                    f"{fid}-country_preset",
                    f"{fid}-country_preview",
                    f"{fid}-country_overview",
                ),
            ),
            (
                f"{fid}-themes",
                f"Show {preset_name(setting, 'themes')}",
                _matching(_THEME, fid),
            ),
        ]
    for field in fields:
        if field.kind not in (KIND_CLOCK_ICON, KIND_GIF_LIST):
            continue
        fid = setting_id(field.key)
        groups += [
            (
                f"{fid}-flags",
                f"Show {preset_name(setting_label(field), 'flags')}",
                _matching(_FLAGS, fid),
            ),
            (
                f"{fid}-icon_library",
                f"Show {icon_library_name(field)}",
                _icon_library(fid),
            ),
        ]
    groups.append(
        ("delete", "Show Delete app / effect", lambda t: t.endswith("-delete"))
    )
    return groups


def build_group_switches(
    coordinator: SkyAppSettingsCoordinator,
    parent: LaMetricCoordinator,
    ref: str,
    name: str,
    meta: EffectMeta,
    area: EffectPlace,
) -> list[Entity]:
    """The Show … switches of one app / effect."""
    return [
        EffectGroupSwitch(
            coordinator,
            parent,
            ref,
            name,
            NAME_FIELD,
            area=area,
            suffix=f"-show-{key}",
            name=label,
        ).use_group(key, member)
        for key, label, member in _groups(ref, meta)
    ]


class EffectGroupSwitch(LaMetricEffectEntity, SwitchEntity):
    """Show or hide one group of the app's / effect's entities.

    On while every entity of the group is enabled; turning it on enables
    them all (Home Assistant reloads the integration once), off disables
    them.
    """

    _attr_icon = "mdi:eye-plus-outline"
    _attr_entity_category = EntityCategory.CONFIG
    _group = ""
    _member: Callable[[str], bool] = staticmethod(lambda tail: False)
    _members: list[er.RegistryEntry] | None = None
    _refresh: CALLBACK_TYPE | None = None

    def use_group(self, key: str, member: Callable[[str], bool]) -> EffectGroupSwitch:
        """Bind to a group."""
        self._group = key
        self._member = member
        return self

    @property
    def _prefix(self) -> str:
        """Start of the unique ids of this app's / effect's entities."""
        return f"{self._parent.data.serial_number}-{self._ref}-"

    def _entries(self) -> list[er.RegistryEntry]:
        """The group's entities in the registry (kept until it changes)."""
        if self._members is None:
            registry = er.async_get(self.hass)
            prefix = self._prefix
            assert self.registry_entry is not None
            self._members = [
                entry
                for entry in er.async_entries_for_config_entry(
                    registry, self.registry_entry.config_entry_id or ""
                )
                if entry.unique_id.startswith(prefix)
                and entry.unique_id != self.unique_id
                and self._member(entry.unique_id.removeprefix(prefix))
            ]
        return self._members

    async def async_added_to_hass(self) -> None:
        """Follow changes of the registry (entities enabled elsewhere)."""
        await super().async_added_to_hass()
        self.async_on_remove(
            self.hass.bus.async_listen(
                er.EVENT_ENTITY_REGISTRY_UPDATED, self._registry_changed
            )
        )
        self.async_on_remove(self._cancel_refresh)

    @callback
    def _cancel_refresh(self) -> None:
        if self._refresh is not None:
            self._refresh()
            self._refresh = None

    @callback
    def _registry_changed(
        self, event: Event[er.EventEntityRegistryUpdatedData]
    ) -> None:
        # many changes come together (startup, a whole group): look once
        if self._refresh is not None:
            return

        @callback
        def refresh(_now: Any) -> None:
            self._refresh = None
            self._members = None
            self.async_write_ha_state()

        self._refresh = async_call_later(self.hass, 1, refresh)

    @property
    def available(self) -> bool:
        """While the app / effect exists and the group has entities."""
        return (
            self._device_online and self._settings is not None and bool(self._entries())
        )

    @property
    def is_on(self) -> bool:
        """Whether the whole group is shown."""
        entries = self._entries()
        return bool(entries) and all(e.disabled_by is None for e in entries)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """How many of the group's entities are enabled."""
        entries = self._entries()
        return {
            "enabled": sum(1 for e in entries if e.disabled_by is None),
            "entities": len(entries),
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable the group (Home Assistant reloads the integration once)."""
        entry = self.coordinator.config_entry
        assert entry is not None
        if self._group.endswith("-icon_library") and not entry.options.get(
            CONF_ICON_LIBRARY
        ):
            # switch the gallery search on: the integration reloads and
            # creates this app's / effect's icon library entities enabled
            apps = [
                r
                for r in entry.options.get(CONF_ICON_LIBRARY_APPS) or []
                if r != self._ref
            ]
            self.hass.config_entries.async_update_entry(
                entry,
                options={
                    **entry.options,
                    CONF_ICON_LIBRARY: True,
                    CONF_ICON_LIBRARY_APPS: [*apps, self._ref],
                },
            )
            return
        registry = er.async_get(self.hass)
        for member in self._entries():
            if member.disabled_by is not None:
                registry.async_update_entity(member.entity_id, disabled_by=None)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable the group."""
        registry = er.async_get(self.hass)
        for member in self._entries():
            if member.disabled_by is None:
                registry.async_update_entity(
                    member.entity_id,
                    disabled_by=er.RegistryEntryDisabler.INTEGRATION,
                )
