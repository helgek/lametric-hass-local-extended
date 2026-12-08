"""Setup: choose all apps / effects; one area for the device and its apps."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant.common import MockConfigEntry

from custom_components.lametric_local_extended.const import (
    CONF_ALL_EFFECTS,
    CONF_AREA,
    CONF_EFFECT_WIDGETS,
    DOMAIN,
)
from custom_components.lametric_local_extended.options_flow import chosen_effects
from custom_components.lametric_local_extended.setup_area import (
    async_apply_setup_area,
    async_follow_parent_area,
)


def test_chosen_effects() -> None:
    """ "Choose all" takes every app / effect, otherwise the list."""
    choices = ["a|1", "b|2", "c|3"]
    assert chosen_effects({CONF_ALL_EFFECTS: True}, choices) == choices
    assert chosen_effects({CONF_EFFECT_WIDGETS: ["b|2"]}, choices) == ["b|2"]
    assert chosen_effects({}, choices) == []


async def test_setup_area_for_all_devices(hass: HomeAssistant) -> None:
    """Devices there and added later get the area, once; set areas stay."""
    area = ar.async_get(hass).async_get_or_create("Living Room")
    other = ar.async_get(hass).async_get_or_create("Office")
    entry = MockConfigEntry(domain=DOMAIN, data={"host": "x", CONF_AREA: area.id})
    entry.add_to_hass(hass)
    devices = dr.async_get(hass)
    sky = devices.async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={(DOMAIN, "sky")}
    )
    kept = devices.async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={(DOMAIN, "kept")}
    )
    devices.async_update_device(kept.id, area_id=other.id)

    stop = async_apply_setup_area(hass, entry)
    assert CONF_AREA not in entry.data
    effect = devices.async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={(DOMAIN, "sky-effect")}
    )
    await hass.async_block_till_done()
    assert devices.async_get(sky.id).area_id == area.id
    assert devices.async_get(effect.id).area_id == area.id
    assert devices.async_get(kept.id).area_id == other.id
    stop()
    # used once: a second start changes nothing
    async_apply_setup_area(hass, entry)()


async def test_apps_follow_the_sky_area(hass: HomeAssistant) -> None:
    """Apps / effects without an area (or the SKY's old one) move with it."""
    areas = ar.async_get(hass)
    living = areas.async_get_or_create("Living Room")
    office = areas.async_get_or_create("Office")
    kitchen = areas.async_get_or_create("Kitchen")
    entry = MockConfigEntry(domain=DOMAIN, data={"host": "x"})
    entry.add_to_hass(hass)
    devices = dr.async_get(hass)
    sky = devices.async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={(DOMAIN, "sky")}
    )

    def child(name: str) -> dr.DeviceEntry:
        return devices.async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={(DOMAIN, name)},
            via_device_id=sky.id,
        )

    free, elsewhere = child("free"), child("elsewhere")
    devices.async_update_device(elsewhere.id, area_id=kitchen.id)
    stop = async_follow_parent_area(hass, entry)

    devices.async_update_device(sky.id, area_id=living.id)
    await hass.async_block_till_done()
    assert devices.async_get(free.id).area_id == living.id
    assert devices.async_get(elsewhere.id).area_id == kitchen.id

    devices.async_update_device(sky.id, area_id=office.id)
    await hass.async_block_till_done()
    assert devices.async_get(free.id).area_id == office.id
    assert devices.async_get(elsewhere.id).area_id == kitchen.id
    stop()
