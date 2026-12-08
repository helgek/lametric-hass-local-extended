"""Taking a device over from LaMetric Local (lametric_hass_local)."""

from __future__ import annotations

from unittest.mock import patch

from homeassistant.config_entries import ConfigEntryDisabler
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store
from pytest_homeassistant.common import MockConfigEntry

from custom_components.lametric_local_extended.const import DOMAIN
from custom_components.lametric_local_extended.takeover import (
    CONF_TAKEOVER,
    OLD_DOMAIN,
    async_restore_removed,
    async_take_over,
    takeover_candidates,
)

SERIAL = "SA150700000001"


def _old_install(hass: HomeAssistant) -> MockConfigEntry:
    """A LaMetric Local entry with a SKY device and a few entities."""
    old = MockConfigEntry(
        domain=OLD_DOMAIN,
        unique_id=SERIAL,
        title="Living Room SKY",
        data={"host": "192.168.0.99", "api_key": "key"},
        options={"effect_widgets": ["com.lametric.clock|w1"]},
    )
    old.add_to_hass(hass)
    devices = dr.async_get(hass)
    sky = devices.async_get_or_create(
        config_entry_id=old.entry_id,
        identifiers={(OLD_DOMAIN, SERIAL)},
        name="Living Room SKY",
    )
    area = ar.async_get(hass).async_get_or_create("Living Room")
    devices.async_update_device(sky.id, name_by_user="SKY", area_id=area.id)
    entities = er.async_get(hass)
    light = entities.async_get_or_create(
        "light",
        OLD_DOMAIN,
        f"{SERIAL}-sky_light",
        suggested_object_id="living_room_sky_light",
        config_entry=old,
        device_id=sky.id,
    )
    entities.async_update_entity(light.entity_id, name="My SKY", icon="mdi:star")
    entities.async_update_entity_options(light.entity_id, "light", {"x": 1})
    delete = entities.async_get_or_create(
        "button",
        OLD_DOMAIN,
        f"{SERIAL}-com.lametric.clock|w1-_title-delete",
        suggested_object_id="living_room_sky_clock_delete",
        config_entry=old,
        device_id=sky.id,
        disabled_by=er.RegistryEntryDisabler.INTEGRATION,
    )
    assert delete.disabled_by is er.RegistryEntryDisabler.INTEGRATION
    return old


async def test_takeover_keeps_entity_ids_and_settings(hass: HomeAssistant) -> None:
    """Devices and entities move over unchanged; the old entry is disabled."""
    old = _old_install(hass)
    await Store(hass, 1, f"{OLD_DOMAIN}.settings_analysis").async_save(
        {"migrations": [f"{old.entry_id}:entity_ids_follow_names_v1"]}
    )
    await Store(hass, 1, f"{OLD_DOMAIN}.{old.entry_id}.display").async_save(
        {"on": False}
    )
    assert [e.entry_id for e in takeover_candidates(hass)] == [old.entry_id]

    new = MockConfigEntry(
        domain=DOMAIN,
        unique_id=SERIAL,
        title=old.title,
        data={**old.data, CONF_TAKEOVER: old.entry_id},
        options=dict(old.options),
    )
    new.add_to_hass(hass)
    with patch(
        "custom_components.lametric_local_extended.takeover.persistent_notification"
    ):
        await async_take_over(hass, new)

    entities = er.async_get(hass)
    light = entities.async_get("light.living_room_sky_light")
    assert light is not None
    assert (light.platform, light.config_entry_id) == (DOMAIN, new.entry_id)
    assert (light.name, light.icon, light.disabled_by) == ("My SKY", "mdi:star", None)
    assert light.options["light"] == {"x": 1}
    delete = entities.async_get("button.living_room_sky_clock_delete")
    assert delete is not None and delete.platform == DOMAIN
    assert delete.disabled_by is er.RegistryEntryDisabler.INTEGRATION

    device = dr.async_get(hass).async_get(light.device_id or "")
    assert device is not None
    assert device.identifiers == {(DOMAIN, SERIAL)}
    assert device.config_entry_id == new.entry_id
    assert (device.name_by_user, device.area_id) == ("SKY", "living_room")
    assert ar.async_get(hass).async_get_area("living_room") is not None
    assert device.disabled_by is None

    assert old.disabled_by is ConfigEntryDisabler.USER
    assert CONF_TAKEOVER not in new.data
    assert takeover_candidates(hass) == []
    analysis = await Store(hass, 1, f"{DOMAIN}.settings_analysis").async_load()
    assert analysis == {"migrations": [f"{new.entry_id}:entity_ids_follow_names_v1"]}
    display = await Store(hass, 1, f"{DOMAIN}.{new.entry_id}.display").async_load()
    assert display == {"on": False}


async def test_no_takeover_without_the_mark(hass: HomeAssistant) -> None:
    """A normal entry leaves LaMetric Local alone."""
    old = _old_install(hass)
    new = MockConfigEntry(domain=DOMAIN, unique_id="other", data={"host": "h"})
    new.add_to_hass(hass)
    await async_take_over(hass, new)
    assert old.disabled_by is None
    light = er.async_get(hass).async_get("light.living_room_sky_light")
    assert light is not None and light.platform == OLD_DOMAIN


async def test_restore_after_old_entry_was_deleted(hass: HomeAssistant) -> None:
    """Entities of a deleted LaMetric Local entry give their ids back, once."""
    old = _old_install(hass)
    await hass.config_entries.async_remove(old.entry_id)
    await hass.async_block_till_done()
    entities = er.async_get(hass)
    assert not entities.async_is_registered("light.living_room_sky_light")

    new = MockConfigEntry(domain=DOMAIN, unique_id=SERIAL, title="SKY")
    new.add_to_hass(hass)
    light = entities.async_get_or_create(
        "light",
        DOMAIN,
        f"{SERIAL}-sky_light",
        suggested_object_id="sky",
        config_entry=new,
    )
    assert light.entity_id == "light.sky"
    stop = async_restore_removed(hass, new)
    restored = entities.async_get("light.living_room_sky_light")
    assert restored is not None
    assert restored.unique_id == f"{SERIAL}-sky_light"
    assert restored.name == "My SKY"
    assert restored.icon == "mdi:star"
    assert restored.options["light"] == {"x": 1}

    # entities that appear later are restored too, with their disabled state
    button = entities.async_get_or_create(
        "button",
        DOMAIN,
        f"{SERIAL}-com.lametric.clock|w1-_title-delete",
        suggested_object_id="sky_clock_delete",
        config_entry=new,
    )
    await hass.async_block_till_done()
    assert entities.async_get(button.entity_id) is None
    later = entities.async_get("button.living_room_sky_clock_delete")
    assert later is not None
    assert later.disabled_by is er.RegistryEntryDisabler.INTEGRATION

    # once only: an id you change afterwards stays
    entities.async_update_entity(
        "light.living_room_sky_light", new_entity_id="light.my_choice"
    )
    stop()
    async_restore_removed(hass, new)()
    assert entities.async_is_registered("light.my_choice")
