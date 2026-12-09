"""LaMetric Local integration for Home Assistant.

Provides local polling of LaMetric devices via the device API and exposes
Button, Light (LaMetric SKY only), and Scene entity platforms.
"""

import re
from collections import Counter
from collections.abc import Callable

from homeassistant.components import persistent_notification
from homeassistant.components.notify.legacy import async_reload as notify_async_reload
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_API_KEY, CONF_NAME, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import discovery
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType
from homeassistant.util import slugify
from lametric import DeviceModels

from .app_settings import SkyAppSettingsCoordinator
from .const import (
    CONF_EFFECT_WIDGETS,
    CONF_PORTAL_KEY,
    CONF_PORTAL_PASSWORD,
    DOMAIN,
    LOGGER,
    PLATFORMS,
)
from .coordinator import (
    LaMetricConfigEntry,
    LaMetricCoordinator,
    forget_cached_state,
    sky_mask_store,
)
from .device_settings import NAMES as SETTING_NAMES
from .device_settings import privacy_note_wanted, retired_settings
from .effect_entities import (
    async_follow_dropdowns,
    async_remove_gone_effect_entities,
)
from .helpers import device_by_identifier
from .private_api import LaMetricPrivateApi
from .sacn import SacnSender
from .services import async_setup_services
from .setup_area import async_apply_setup_area, async_follow_parent_area
from .takeover import async_restore_removed, async_take_over

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

# Polls (30 s each) an effect must be missing before its device is removed
MISSING_POLLS = 3


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the LaMetric integration (config-entry only, no YAML setup)."""

    async_setup_services(hass)

    return True


async def async_setup_entry(
    hass: HomeAssistant, config_entry: LaMetricConfigEntry
) -> bool:
    """Initialize the coordinator and forward platform setup."""

    # first start after "Take over from LaMetric Local": devices, entities
    # and stored data of the old entry come over before anything is read
    await async_take_over(hass, config_entry)

    coordinator = LaMetricCoordinator(hass, config_entry)

    await coordinator.async_config_entry_first_refresh()
    if coordinator.data.model == DeviceModels.SKY:
        await coordinator.async_load_mask_selection()
        await coordinator.async_load_stream_custom()
        # masks must be here before a stream: nothing can be read during one
        coordinator.async_schedule_mask_prefetch()

    config_entry.runtime_data = coordinator

    await _async_setup_app_settings(hass, config_entry, coordinator)

    # the area chosen at setup, for the device and its apps / effects (once)
    config_entry.async_on_unload(async_apply_setup_area(hass, config_entry))
    # apps / effects follow the SKY's area (unless put elsewhere)
    config_entry.async_on_unload(async_follow_parent_area(hass, config_entry))
    await hass.config_entries.async_forward_entry_setups(config_entry, PLATFORMS)
    async_remove_gone_effect_entities(hass, config_entry)
    # entity ids of a deleted LaMetric Local entry come back (once per entity)
    config_entry.async_on_unload(async_restore_removed(hass, config_entry))
    if isinstance(coordinator.app_settings, SkyAppSettingsCoordinator):
        await _async_rename_entity_ids(hass, config_entry, coordinator.app_settings)

    config_entry.async_on_unload(config_entry.add_update_listener(_async_reload_entry))

    hass.async_create_task(
        discovery.async_load_platform(
            hass,
            Platform.NOTIFY,
            DOMAIN,
            {CONF_NAME: coordinator.data.name, "entry_id": config_entry.entry_id},
            {},
        )
    )

    return True


# Playlist entities of 4.1.0b23-b26 (feature removed)
_PLAYLIST_UNIQUE_ID = re.compile(
    r"-playlist(_\d+|_\d+_name|_shuffle|_active|_duration)?$"
)


@callback
def _async_remove_playlist_entities(
    hass: HomeAssistant, config_entry: LaMetricConfigEntry
) -> None:
    """Remove the registry entries of the removed playlist feature."""
    registry = er.async_get(hass)
    for entry in er.async_entries_for_config_entry(registry, config_entry.entry_id):
        if _PLAYLIST_UNIQUE_ID.search(entry.unique_id):
            registry.async_remove(entry.entity_id)


@callback
def _async_remove_unoffered_settings(
    hass: HomeAssistant,
    config_entry: LaMetricConfigEntry,
    coordinator: LaMetricCoordinator,
    app_settings: SkyAppSettingsCoordinator,
) -> None:
    """Remove device settings entities the SKY doesn't offer (any more).

    E.g. settings the SKY doesn't share with this key, or controls missing
    from its settings page. Only once the SKY's answers are known.
    """
    serial = coordinator.data.serial_number
    known = app_settings.settings_pages is not None or app_settings.refused
    gone = (
        set()
        if not known
        else {
            f"{serial}-{key}"
            for key, (page_class, _) in SETTING_NAMES.items()
            if not app_settings.offers(page_class)
        }
    )
    if known and not privacy_note_wanted(app_settings):
        gone.add(f"{serial}-privacy_note")
    retired = {
        (domain, f"{serial}-{key}") for domain, key in retired_settings(app_settings)
    }
    registry = er.async_get(hass)
    for entry in er.async_entries_for_config_entry(registry, config_entry.entry_id):
        if entry.unique_id in gone or (entry.domain, entry.unique_id) in retired:
            registry.async_remove(entry.entity_id)


# Gradient colours 11-19 ("-stop10" ... "-stop18")
_EXTRA_GRADIENT_SLOT = re.compile(r"-stop1[0-8]$")


@callback
def _async_disable_hidden_gradient_slots(
    hass: HomeAssistant, config_entry: LaMetricConfigEntry
) -> None:
    """Turn gradient colours 11-19 from hidden (4.1.0b22) into disabled.

    Only entries the integration hid are changed; entries you hid, disabled
    or enabled yourself stay as they are.
    """
    registry = er.async_get(hass)
    for entry in er.async_entries_for_config_entry(registry, config_entry.entry_id):
        if (
            entry.domain == "light"
            and entry.hidden_by is er.RegistryEntryHider.INTEGRATION
            and _EXTRA_GRADIENT_SLOT.search(entry.unique_id)
        ):
            registry.async_update_entity(
                entry.entity_id,
                hidden_by=None,
                disabled_by=entry.disabled_by or er.RegistryEntryDisabler.INTEGRATION,
            )


# Settings that turned out to be on the hidden Debug tab only (4.1.0b33):
# Ray Dance (com.lametric.effects.crossing.beams) Speed and Thickness
_NOW_DEBUG = re.compile(
    r"-com\.lametric\.effects\.crossing\.beams\|[^|]+-(speed|thickness)$"
)
_NOW_DEBUG_MIGRATION = "debug_settings_v1"


async def _async_disable_new_debug_settings(
    hass: HomeAssistant,
    config_entry: LaMetricConfigEntry,
    app_settings: SkyAppSettingsCoordinator,
) -> None:
    """Disable settings that are debug-only in the app, once.

    Debug settings start disabled; entities created before they were known
    as debug settings are disabled one time (re-enabling them is kept).
    """
    name = f"{config_entry.entry_id}:{_NOW_DEBUG_MIGRATION}"
    if name in app_settings.migrations:
        return
    registry = er.async_get(hass)
    for entry in er.async_entries_for_config_entry(registry, config_entry.entry_id):
        if entry.disabled_by is None and _NOW_DEBUG.search(entry.unique_id):
            registry.async_update_entity(
                entry.entity_id, disabled_by=er.RegistryEntryDisabler.INTEGRATION
            )
    await app_settings.async_mark_migrated(name)


_SETTING_ID_MIGRATION = "setting_ids_v1"
_DELETE_BUTTON_MIGRATION = "delete_buttons_disabled_v1"
# Raise when entity names change again: entity ids follow the names once
_ENTITY_ID_MIGRATION = "entity_ids_follow_names_v1"


async def _async_rename_entity_ids(
    hass: HomeAssistant,
    config_entry: LaMetricConfigEntry,
    app_settings: SkyAppSettingsCoordinator,
) -> None:
    """Give entities the entity id of their current name, once.

    Home Assistant keeps an entity id once created, so after entity names
    changed (shorter preset names, Device Mode, Show switches, ...) the ids
    still read like the old names. Only ids made of the device's part (as
    the device's other entities have it) and a name are changed, and only of
    entities you did not rename; ids you chose yourself stay. Each change is
    logged.
    """
    name = f"{config_entry.entry_id}:{_ENTITY_ID_MIGRATION}"
    if name in app_settings.migrations:
        return
    registry = er.async_get(hass)
    renamed = rename_entity_ids(
        registry, er.async_entries_for_config_entry(registry, config_entry.entry_id)
    )
    for old, new in renamed:
        LOGGER.warning("Entity id %s is now %s (follows its name)", old, new)
    if renamed:
        LOGGER.warning(
            "%s entity ids now follow their names; update automations and "
            "dashboards that use the old ids (listed above)",
            len(renamed),
        )
    await app_settings.async_mark_migrated(name)


def rename_entity_ids(
    registry: er.EntityRegistry, entries: list[er.RegistryEntry]
) -> list[tuple[str, str]]:
    """Rename entity ids that no longer follow their entity's name.

    The device's part of the ids is taken from its entities whose id still
    ends with their name ("living_room_sky_gifs_" of "…_activate").
    """
    by_device: dict[str, list[tuple[er.RegistryEntry, str]]] = {}
    for entry in entries:
        base = slugify(entry.original_name) if entry.original_name else ""
        if entry.name is None and entry.device_id and entry.has_entity_name and base:
            by_device.setdefault(entry.device_id, []).append((entry, base))
    renamed: list[tuple[str, str]] = []
    for members in by_device.values():
        prefixes = Counter(
            obj.removesuffix(base)
            for entry, base in members
            if (obj := entry.entity_id.partition(".")[2]).endswith(f"_{base}")
        )
        if not prefixes:
            continue
        prefix = prefixes.most_common(1)[0][0]
        for entry, base in members:
            domain, _, obj = entry.entity_id.partition(".")
            if obj.endswith(f"_{base}") or not obj.startswith(prefix):
                continue  # follows its name already, or an id you chose
            new_id = f"{domain}.{prefix}{base}"
            if registry.async_is_registered(new_id):
                continue  # taken by another entity
            registry.async_update_entity(entry.entity_id, new_entity_id=new_id)
            renamed.append((entry.entity_id, new_id))
    return renamed


async def _async_disable_delete_buttons(
    hass: HomeAssistant,
    config_entry: LaMetricConfigEntry,
    app_settings: SkyAppSettingsCoordinator,
) -> None:
    """Disable the Delete app / effect buttons once.

    They delete on one press now and start disabled; buttons created before
    are disabled one time (enabling one again is kept).
    """
    name = f"{config_entry.entry_id}:{_DELETE_BUTTON_MIGRATION}"
    if name in app_settings.migrations:
        return
    registry = er.async_get(hass)
    for entry in er.async_entries_for_config_entry(registry, config_entry.entry_id):
        if (
            entry.domain == "button"
            and entry.disabled_by is None
            and entry.unique_id.endswith("-delete")
            and "|" in entry.unique_id
        ):
            registry.async_update_entity(
                entry.entity_id, disabled_by=er.RegistryEntryDisabler.INTEGRATION
            )
    await app_settings.async_mark_migrated(name)


async def _async_move_reserved_setting_ids(
    hass: HomeAssistant,
    config_entry: LaMetricConfigEntry,
    app_settings: SkyAppSettingsCoordinator,
) -> None:
    """Give settings named like the integration's own entities their new id, once.

    Stick's "Mode" setting used "<serial>-<effect>-mode", the id of the copy of
    the SKY's mode select, which was then left out. The setting keeps its
    entity (and history) under "<serial>-<effect>-setting-mode".
    """
    name = f"{config_entry.entry_id}:{_SETTING_ID_MIGRATION}"
    if name in app_settings.migrations:
        return
    registry = er.async_get(hass)
    for entry in er.async_entries_for_config_entry(registry, config_entry.entry_id):
        if entry.domain != "select" or entry.translation_key == "mode":
            continue
        head, _, key = entry.unique_id.rpartition("-")
        if key == "mode" and "|" in head:
            registry.async_update_entity(
                entry.entity_id, new_unique_id=f"{head}-setting-mode"
            )
    await app_settings.async_mark_migrated(name)


async def _async_setup_app_settings(
    hass: HomeAssistant,
    config_entry: LaMetricConfigEntry,
    coordinator: LaMetricCoordinator,
) -> None:
    """Set up the SKY's private-API features (effect settings, DMX).

    Uses the device API key, which the private API accepts as its key. A
    failing first read does not block the integration; the affected entities
    are unavailable until the next successful poll.
    """
    if coordinator.data.model != DeviceModels.SKY:
        return

    _async_remove_playlist_entities(hass, config_entry)
    _async_disable_hidden_gradient_slots(hass, config_entry)

    selected = list(config_entry.options.get(CONF_EFFECT_WIDGETS) or [])
    _async_remove_deselected_effects(hass, config_entry, coordinator, selected)
    _async_suggest_choosing_effects(hass, config_entry, selected)

    api = LaMetricPrivateApi(
        coordinator.device.host,
        async_get_clientsession(hass),
        key=config_entry.data.get(CONF_PORTAL_KEY) or config_entry.data[CONF_API_KEY],
        password=(
            config_entry.data.get(CONF_PORTAL_PASSWORD, "")
            if config_entry.data.get(CONF_PORTAL_KEY)
            else ""
        ),
        # the device API key when the web portal login is rejected
        fallback=(config_entry.data[CONF_API_KEY], "")
        if config_entry.data.get(CONF_PORTAL_KEY)
        else None,
    )
    api.lab = coordinator.lab
    app_settings = SkyAppSettingsCoordinator(hass, config_entry, api, selected)
    app_settings.lab = coordinator.lab
    app_settings.display_on = lambda: (
        coordinator.data.display.on if coordinator.data is not None else None
    )
    app_settings.visible_ref = coordinator.visible_ref
    app_settings.read_visible = coordinator.async_read_visible_ref
    app_settings.show_ref = coordinator.async_show_ref
    app_settings.streaming = lambda: coordinator.streaming
    app_settings.on_login_rejected = lambda: _async_drop_portal_login(
        hass, config_entry
    )
    app_settings.before_show = coordinator.async_ensure_on
    await app_settings.async_load_metadata()
    await _async_disable_new_debug_settings(hass, config_entry, app_settings)
    await _async_move_reserved_setting_ids(hass, config_entry, app_settings)
    await _async_disable_delete_buttons(hass, config_entry, app_settings)
    await app_settings.async_refresh()
    coordinator.app_settings = app_settings
    _async_remove_unoffered_settings(hass, config_entry, coordinator, app_settings)
    config_entry.async_on_unload(app_settings.async_close)
    config_entry.async_on_unload(async_follow_dropdowns(hass, config_entry.entry_id))
    # Reading the settings pages can take minutes on a small machine (new
    # apps, new app versions, a new analysis version): it runs after setup,
    # the entities start with what is known and are rebuilt once it is done
    config_entry.async_create_background_task(
        hass,
        _async_analyse_in_background(hass, config_entry, app_settings),
        "lametric_local_extended settings analysis",
    )
    if selected:
        config_entry.async_on_unload(
            coordinator.async_add_listener(
                _removed_effects_watcher(hass, config_entry, coordinator, selected)
            )
        )


ANALYSIS_NOTIFICATION = "lametric_local_extended_settings_analysis"


def _app_name(app_settings: SkyAppSettingsCoordinator, package: str) -> str:
    """Name in the LaMetric app together with the package id."""
    title = app_settings.titles.get(package)
    return f"{title} ({package})" if title and title != package else package


async def _async_analyse_in_background(
    hass: HomeAssistant,
    config_entry: LaMetricConfigEntry,
    app_settings: SkyAppSettingsCoordinator,
    *,
    force: bool = False,
) -> None:
    """Analyse what is pending; reload the entry when descriptions changed.

    A notification shows while settings pages are read and says what came
    out of it; nothing is shown when every description was up to date.
    """
    read: list[str] = []

    def started(package: str) -> None:
        read.append(package)
        persistent_notification.async_create(
            hass,
            "Reading the settings pages of the selected apps / effects in the "
            "background. The app / effect entities are rebuilt when this is done; "
            "until then they use what is already known.\n\n"
            f"Now reading: {_app_name(app_settings, package)} "
            f"({len(read)} so far)",
            title="LaMetric SKY: reading app / effect settings",
            notification_id=ANALYSIS_NOTIFICATION,
        )

    app_settings.on_analysis_start = started
    try:
        changed = await app_settings.async_analyse_pending(force=force)
    finally:
        app_settings.on_analysis_start = None
    errors = app_settings.analysis_errors
    if read or errors:
        lines = [f"- {_app_name(app_settings, p)}" for p in read if p not in errors]
        text = f"Read the settings pages of {len(lines)} app(s) / effect(s):\n" + (
            "\n".join(lines) or "- none"
        )
        if errors:
            text += (
                "\n\nCould not be read (the previous reading or basic "
                "settings are used):\n"
            )
            text += "\n".join(
                f"- {_app_name(app_settings, p)}: {reason}"
                for p, reason in sorted(errors.items())
            )
        if changed:
            text += "\n\nThe app / effect entities are being rebuilt now."
        persistent_notification.async_create(
            hass,
            text,
            title="LaMetric SKY: app / effect settings read",
            notification_id=ANALYSIS_NOTIFICATION,
        )
    if changed:
        LOGGER.info(
            "Read the settings pages of %s app(s) / effect(s); rebuilding the entities",
            changed,
        )
        hass.config_entries.async_schedule_reload(config_entry.entry_id)


def _removed_effects_watcher(
    hass: HomeAssistant,
    config_entry: LaMetricConfigEntry,
    coordinator: LaMetricCoordinator,
    selected: list[str],
) -> Callable[[], None]:
    """Drop selected effects that were deleted on the SKY.

    An effect counts as deleted when the SKY's app list (read every poll)
    no longer contains it for MISSING_POLLS polls in a row; one empty or
    failed read never removes anything. Its device is then removed and a
    notification says which effects went away.
    """
    missing_polls: dict[str, int] = {}

    @callback
    def _check() -> None:
        apps = coordinator.apps
        if not coordinator.last_update_success or not apps:
            return
        for ref in selected:
            package, _, widget = ref.partition("|")
            app = apps.get(package)
            if app is not None and widget in app.widgets:
                missing_polls.pop(ref, None)
            else:
                missing_polls[ref] = missing_polls.get(ref, 0) + 1
        gone = [ref for ref, n in missing_polls.items() if n >= MISSING_POLLS]
        if not gone:
            return

        serial = coordinator.data.serial_number
        names = []
        for ref in gone:
            device = device_by_identifier(
                hass, (DOMAIN, f"{serial}-{ref}"), config_entry.entry_id
            )
            names.append(device.name if device and device.name else ref)
        persistent_notification.async_create(
            hass,
            "These apps / effects were deleted on the SKY, so their devices were "
            "removed from Home Assistant:\n\n"
            + "\n".join(f"- {name}" for name in names),
            title="LaMetric SKY apps / effects removed",
            notification_id=f"{DOMAIN}_{config_entry.entry_id}_removed_effects",
        )
        remaining = [ref for ref in selected if ref not in gone]
        selected[:] = remaining
        for ref in gone:
            missing_polls.pop(ref, None)
        hass.config_entries.async_update_entry(
            config_entry,
            options={**config_entry.options, CONF_EFFECT_WIDGETS: remaining},
        )

    return _check


def _async_remove_deselected_effects(
    hass: HomeAssistant,
    config_entry: LaMetricConfigEntry,
    coordinator: LaMetricCoordinator,
    selected: list[str],
) -> None:
    """Remove devices (and their entities) of effects no longer selected."""
    device_registry = dr.async_get(hass)
    prefix = f"{coordinator.data.serial_number}-"
    keep = {f"{prefix}{ref}" for ref in selected}
    for device in dr.async_entries_for_config_entry(
        device_registry, config_entry.entry_id
    ):
        effect_ids = {
            ident
            for domain, ident in device.identifiers
            if domain == DOMAIN and ident.startswith(prefix) and "|" in ident
        }
        if effect_ids and not effect_ids & keep:
            device_registry.async_remove_device(device.id)


LOGIN_NOTIFICATION = "lametric_local_extended_portal_login"
NO_EFFECTS_ISSUE = "no_effects_{entry_id}"


@callback
def _async_suggest_choosing_effects(
    hass: HomeAssistant, config_entry: LaMetricConfigEntry, selected: list[str]
) -> None:
    """No effects chosen yet: a repair says where to choose them (and can).

    Shown under Settings > Repairs until effects are chosen (or it is
    ignored there).
    """
    issue_id = NO_EFFECTS_ISSUE.format(entry_id=config_entry.entry_id)
    if selected:
        ir.async_delete_issue(hass, DOMAIN, issue_id)
        return
    ir.async_create_issue(
        hass,
        DOMAIN,
        issue_id,
        is_fixable=True,
        is_persistent=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key="no_effects",
        translation_placeholders={"name": config_entry.title},
        data={"entry_id": config_entry.entry_id},
    )


@callback
def _async_drop_portal_login(
    hass: HomeAssistant, config_entry: LaMetricConfigEntry
) -> None:
    """The SKY refused the web portal login: back to the device API key.

    The login was removed on the SKY or the SKY was reset. The entities that
    need the login (Device Sharing switch, Privacy) adapt on the reload.
    """
    LOGGER.warning(
        "The SKY no longer accepts the web portal login; using the device API key"
    )
    data = {
        key: value
        for key, value in config_entry.data.items()
        if key not in (CONF_PORTAL_KEY, CONF_PORTAL_PASSWORD)
    }
    hass.config_entries.async_update_entry(config_entry, data=data)
    persistent_notification.async_create(
        hass,
        "The SKY no longer accepts Home Assistant's web portal login (it was "
        "removed on the SKY, or the SKY was reset). Home Assistant uses the "
        "device API key again: Device Sharing is read only and the Privacy "
        "settings are hidden.\n\nTo log in again: open the LaMetric integration, "
        '**Configure**, tick "Log in like the SKY\'s web portal" and press a '
        "button on the SKY.",
        title="LaMetric SKY: web portal login lost",
        notification_id=LOGIN_NOTIFICATION,
    )
    if config_entry.state is not ConfigEntryState.LOADED:
        # during setup: the update listener is not there yet
        hass.config_entries.async_schedule_reload(config_entry.entry_id)


async def _async_reload_entry(
    hass: HomeAssistant, config_entry: LaMetricConfigEntry
) -> None:
    """Reload after the options changed (effect selection, private API key)."""
    await hass.config_entries.async_reload(config_entry.entry_id)


async def async_unload_entry(
    hass: HomeAssistant, config_entry: LaMetricConfigEntry
) -> bool:
    """Unload all platforms for the given config entry."""
    sender = getattr(config_entry.runtime_data, "sacn_sender", None)
    if isinstance(sender, SacnSender):
        await sender.async_stop()

    if unload_ok := await hass.config_entries.async_unload_platforms(
        config_entry, PLATFORMS
    ):
        await notify_async_reload(hass, DOMAIN)

    return unload_ok


async def async_remove_entry(
    hass: HomeAssistant, config_entry: LaMetricConfigEntry
) -> None:
    """Remove only this entry's saved streaming mask selection."""
    forget_cached_state(hass, config_entry.entry_id)
    await sky_mask_store(hass, config_entry.entry_id).async_remove()
