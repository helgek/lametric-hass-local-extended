"""Take over a device from the LaMetric Local integration (lametric_hass_local).

Set up through "Take over from LaMetric Local", a config entry of this
integration starts with the old entry's settings and, on its first start,
moves everything else over before anything is read from the device:

- the old entry is disabled (not deleted: it can be enabled again, or
  deleted once everything works);
- the stored data (settings analyses, colours switched off, display state,
  icon library, stream mask) is copied;
- the devices keep their registry entries, areas and names: they are moved
  to this entry;
- every entity gets the same entity id, name, icon, area, labels, aliases,
  options and enabled / hidden state as before, so automations, scripts,
  dashboards and the history keep working.

If the old entry was deleted instead (its devices and entities went with it),
Home Assistant still remembers the deleted entities for 30 days. Each entity
of this integration whose twin from the old integration is remembered gets
the twin's entity id, name, icon, area, labels, aliases, options and enabled /
hidden state back, once (also entities that appear later, such as effect
settings). Entity ids you change afterwards are kept.
"""

from __future__ import annotations

import json
from typing import Any

from homeassistant.components import persistent_notification
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigEntryDisabler,
    ConfigEntryState,
)
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import Undefined

from .const import DOMAIN, LOGGER

OLD_DOMAIN = "lametric_hass_local"
CONF_TAKEOVER = "takeover_from"

# Stored data of the old integration: key (with {entry} for the entry id)
_GLOBAL_STORES = (
    "settings_analysis",
    "icon_library",
    "icon_library_recent",
)
_ENTRY_STORES = (
    "switched_off_colors.{entry}",
    "{entry}.display",
    "sky_mask.{entry}",
)


def takeover_candidates(hass: HomeAssistant) -> list[ConfigEntry]:
    """Entries of the old integration whose device is not taken over yet."""
    taken = {entry.unique_id for entry in hass.config_entries.async_entries(DOMAIN)}
    return [
        entry
        for entry in hass.config_entries.async_entries(OLD_DOMAIN)
        if entry.unique_id not in taken
    ]


async def async_take_over(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Move the old entry's devices, entities and data to ``entry`` (once)."""
    old_id = entry.data.get(CONF_TAKEOVER)
    if not old_id:
        return
    old = hass.config_entries.async_get_entry(str(old_id))
    if old is not None and old.domain == OLD_DOMAIN:
        # stop it first: two integrations must not poll the same device
        if old.state is ConfigEntryState.LOADED:
            await hass.config_entries.async_unload(old.entry_id)
        await _async_copy_stores(hass, old.entry_id, entry.entry_id)
        moved = _move_entities(hass, old.entry_id, entry)
        devices = _move_devices(hass, old.entry_id, entry.entry_id)
        # disabled only now, so its devices and entities are not disabled with it
        if old.disabled_by is None:
            await hass.config_entries.async_set_disabled_by(
                old.entry_id, ConfigEntryDisabler.USER
            )
        LOGGER.warning(
            "Took over %s from LaMetric Local: %s devices, %s entities with their "
            "entity ids; the old entry is disabled",
            entry.title,
            devices,
            moved,
        )
        persistent_notification.async_create(
            hass,
            f"**{entry.title}** now runs in LaMetric Local Extended: {devices} "
            f"devices and {moved} entities were taken over with their entity ids, "
            "names, areas and settings, so automations and dashboards keep "
            "working.\n\nThe old LaMetric Local entry is disabled. Once "
            "everything works, delete it under Settings > Devices & services > "
            "LaMetric Local (its devices and entities are no longer part of it).",
            title="LaMetric Local Extended",
            notification_id=f"{DOMAIN}_takeover_{entry.entry_id}",
        )
    data = {key: value for key, value in entry.data.items() if key != CONF_TAKEOVER}
    hass.config_entries.async_update_entry(entry, data=data)


async def _async_copy_stores(hass: HomeAssistant, old_id: str, new_id: str) -> None:
    """Copy the old integration's stored data under this integration's keys."""
    for key in (*_GLOBAL_STORES, *_ENTRY_STORES):
        old_store: Store[Any] = Store(
            hass, 1, f"{OLD_DOMAIN}.{key.format(entry=old_id)}"
        )
        new_store: Store[Any] = Store(hass, 1, f"{DOMAIN}.{key.format(entry=new_id)}")
        try:
            data = await old_store.async_load()
        except Exception as error:  # noqa: BLE001 - a broken file stays behind
            LOGGER.warning("Could not read the stored %s: %s", key, error)
            continue
        if data is None or await new_store.async_load() is not None:
            continue
        # migration marks and the like name the entry: the new one now
        text = json.dumps(data).replace(old_id, new_id)
        await new_store.async_save(json.loads(text))


def _move_devices(hass: HomeAssistant, old_id: str, new_id: str) -> int:
    """Move the old entry's devices (they keep their id, area and name)."""
    registry = dr.async_get(hass)
    devices = dr.async_entries_for_config_entry(registry, old_id)
    for device in devices:
        identifiers = {
            (DOMAIN if domain == OLD_DOMAIN else domain, value)
            for domain, value in device.identifiers
        }
        registry.async_update_device(
            device.id, new_identifiers=identifiers, new_config_entry_id=new_id
        )
    return len(devices)


def _move_entities(hass: HomeAssistant, old_id: str, entry: ConfigEntry) -> int:
    """Recreate the old entities for this integration with the same entity id."""
    registry = er.async_get(hass)
    moved = 0
    for old in list(er.async_entries_for_config_entry(registry, old_id)):
        if old.platform != OLD_DOMAIN:
            continue
        registry.async_remove(old.entity_id)
        new = registry.async_get_or_create(
            old.domain,
            DOMAIN,
            old.unique_id,
            suggested_object_id=old.entity_id.partition(".")[2],
            config_entry=entry,
            device_id=old.device_id,
            # disabled with the old entry: enabled as it was before
            disabled_by=None
            if old.disabled_by is er.RegistryEntryDisabler.CONFIG_ENTRY
            else old.disabled_by,
            hidden_by=old.hidden_by,
            entity_category=old.entity_category,
            has_entity_name=old.has_entity_name,
            original_device_class=old.original_device_class,
            original_icon=old.original_icon,
            original_name=old.original_name,
            supported_features=old.supported_features,
            translation_key=old.translation_key,
            unit_of_measurement=old.unit_of_measurement,
        )
        if new.entity_id != old.entity_id and not registry.async_is_registered(
            old.entity_id
        ):
            registry.async_update_entity(new.entity_id, new_entity_id=old.entity_id)
        registry.async_update_entity(
            old.entity_id,
            name=old.name,
            icon=old.icon,
            area_id=old.area_id,
            aliases=old.aliases,
            labels=old.labels,
            device_class=old.device_class,
        )
        for domain, options in (old.options or {}).items():
            registry.async_update_entity_options(old.entity_id, domain, options)
        moved += 1
    return moved


_DERIVED = (er.RegistryEntryDisabler.CONFIG_ENTRY, er.RegistryEntryDisabler.DEVICE)


@callback
def restore_removed_entity(registry: er.EntityRegistry, entity_id: str) -> str | None:
    """Give an entity the entity id and settings of its deleted old twin (once).

    Returns the entity id it has afterwards, or None when nothing was restored.
    """
    entry = registry.async_get(entity_id)
    if entry is None or entry.platform != DOMAIN:
        return None
    key = (entry.domain, OLD_DOMAIN, entry.unique_id)
    old = registry.deleted_entities.get(key)
    if old is None:
        return None
    target = entry.entity_id
    if old.entity_id != target:
        if registry.async_is_registered(old.entity_id):
            return None  # taken by another entity for now: tried again later
        registry.async_update_entity(target, new_entity_id=old.entity_id)
        target = old.entity_id
    changes: dict[str, Any] = {
        "name": old.name,
        "icon": old.icon,
        "area_id": old.area_id,
        "labels": set(old.labels),
        "aliases": list(old.aliases),
        "device_class": old.device_class,
        "categories": dict(old.categories),
    }
    # Undefined: stored before Home Assistant remembered it
    disabled_by: Any = old.disabled_by
    hidden_by: Any = old.hidden_by
    stored_options: Any = old.options
    if disabled_by is not Undefined and disabled_by not in _DERIVED:
        changes["disabled_by"] = disabled_by
    if hidden_by is not Undefined:
        changes["hidden_by"] = hidden_by
    registry.async_update_entity(target, **changes)
    if stored_options is not Undefined:
        for domain, options in (stored_options or {}).items():
            registry.async_update_entity_options(target, domain, dict(options))
    # restored once: later changes of yours are not undone
    registry.deleted_entities.pop(key, None)
    registry.async_schedule_save()
    return target


@callback
def async_restore_removed(hass: HomeAssistant, entry: ConfigEntry) -> CALLBACK_TYPE:
    """Restore entity ids from a deleted LaMetric Local entry; follow new entities.

    Returns the function that stops following new entities.
    """
    registry = er.async_get(hass)
    restored = [
        (item.entity_id, new)
        for item in list(er.async_entries_for_config_entry(registry, entry.entry_id))
        if (new := restore_removed_entity(registry, item.entity_id))
        and new != item.entity_id
    ]
    _report(hass, entry, restored)

    @callback
    def _created(event: Event[er.EventEntityRegistryUpdatedData]) -> None:
        if event.data["action"] != "create":
            return
        item = registry.async_get(event.data["entity_id"])
        if item is None or item.config_entry_id != entry.entry_id:
            return
        new = restore_removed_entity(registry, item.entity_id)
        if new and new != item.entity_id:
            _report(hass, entry, [(item.entity_id, new)], notify=False)

    return hass.bus.async_listen(er.EVENT_ENTITY_REGISTRY_UPDATED, _created)


def _report(
    hass: HomeAssistant,
    entry: ConfigEntry,
    restored: list[tuple[str, str]],
    notify: bool = True,
) -> None:
    for new, old in restored:
        LOGGER.info("Entity id %s is %s again (as in LaMetric Local)", new, old)
    if not restored:
        return
    LOGGER.warning(
        "%s: %s entities got their entity ids from LaMetric Local back",
        entry.title,
        len(restored),
    )
    if notify:
        persistent_notification.async_create(
            hass,
            f"**{entry.title}**: {len(restored)} entities got back the entity ids "
            "(and names, icons, areas, labels) they had in LaMetric Local, so "
            "automations, scripts and dashboards that use them work again.\n\n"
            "Areas of devices are not restored: set the device's area again "
            "under Settings > Devices & services if it is missing.",
            title="LaMetric Local Extended",
            notification_id=f"{DOMAIN}_restore_{entry.entry_id}",
        )
