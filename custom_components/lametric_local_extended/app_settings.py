"""Coordinator for the settings of the selected SKY effects (private API)."""

from __future__ import annotations

import asyncio
import copy
import hashlib
import json
import time
from collections import defaultdict
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Any
from urllib.parse import urlsplit

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util
from lametric import LaMetricApiError

from .const import (
    APP_SETTINGS_REFRESH_INTERVAL,
    CONF_EFFECT_WIDGETS,
    CONF_PORTAL_KEY,
    DOMAIN,
    LOGGER,
)
from .coordinator import failure_reason
from .effect_metadata import (
    KIND_CLOCK_ICON,
    KIND_FLAG_LIST,
    LIVE_KINDS,
    EffectField,
    EffectMeta,
    fallback_metadata,
)
from .live_page import ControlState
from .page_worker import PageWorker, PageWorkerError
from .private_api import (
    LaMetricPrivateApi,
    LaMetricPrivateApiAuthError,
    LaMetricPrivateApiConnectionError,
    LaMetricPrivateApiError,
)
from .settings_analysis import (
    ANALYSIS_VERSION,
    DeviceFacts,
    from_json,
    page_sources,
    to_json,
)

NO_MASK: dict[str, Any] = {"id": "-1", "image": None, "name": "NONE"}
FLAGS_ACTION = "settings.flags"  # used when the page's action is not known
# How an effect's settings are known
SUPPORT_ANALYSED = "Analysed"  # read from the app's settings page
SUPPORT_BASIC = "Basic"  # guessed from the current values
ANALYSIS_STORE = f"{DOMAIN}.settings_analysis"
SWITCHED_OFF_STORE = f"{DOMAIN}.switched_off_colors"
# Every poll reads only the visible effect; all selected effects are read
# again at least this often
FULL_REFRESH_SECONDS = 300

# errors while reading / showing the effect on screen (best effort)
_DISPLAY_ERRORS = (
    HomeAssistantError,
    LaMetricApiError,
    LaMetricPrivateApiError,
    OSError,
    TimeoutError,
)


def default_dmx_config(
    layout: dict[str, Any], panels: list[dict[str, Any]]
) -> dict[str, Any]:
    """DMX configuration the SKY web admin creates when none exists.

    Whole SKY as one RGB fixture on universe 1, channels 1-3; per-panel
    mapping with 3 channels per panel; pixel matrix of the freeform area.
    """
    pixelated = (
        ((layout.get("areas") or {}).get("freeform") or {}).get("pixelated") or [{}]
    )[0]
    panel_mapping: dict[str, Any] = {}
    address = 1
    for panel in panels:
        if panel.get("uuid"):
            panel_mapping[panel["uuid"]] = {"uni": 1, "address": address, "len": 3}
            address += 3
    return {
        "enabled": False,
        "fixture_mode": "one_color",
        "one_color_mapping": {"uni": 1, "address": 1, "len": 3},
        "panel_color_mapping": panel_mapping,
        "matrix_mapping": {
            "display_mode": "pixalated",
            "matrix_size": {
                "width": pixelated.get("width", 0),
                "height": pixelated.get("height", 0),
            },
            "data_direction": "rows",
        },
        "post_process_params": {
            "effect_params": {"pixel_base": 0.45},
            "render_mode": "triangle",
            "effect_type": "none",
        },
    }


# controls with another name on some devices
PAGE_CLASS_ALIASES = {
    "screen_saver_sleep_mode": ("screen_saver_sleep_mode", "screen_saver"),
}


def _facts_summary(facts: DeviceFacts | None) -> dict[str, Any] | None:
    """Stored with an analysis; a change means analysing again."""
    if facts is None:
        return None
    return {
        "model": facts.model,
        "screen_type": facts.screen_type,
        "screen_width": facts.screen_width,
        "features": sorted(facts.features),
    }


def _plain(value: Any) -> Any:
    """As stored: tuples become lists, keys strings (a stored and a fresh
    reading are compared like this)."""
    return json.loads(json.dumps(value, sort_keys=True, default=str))


def _same_result(before: Any, after: Any) -> bool:
    """Whether two readings of a settings page describe the same settings."""
    return bool(_plain(before) == _plain(after))


def _result_change(before: Any, after: Any) -> str:
    """What changed between two readings, briefly (for the log)."""
    if not isinstance(before, dict):
        return "first reading"
    if not isinstance(after, dict):
        return "no result"
    old = {f.get("key"): f for f in before.get("fields") or [] if isinstance(f, dict)}
    new = {f.get("key"): f for f in after.get("fields") or [] if isinstance(f, dict)}
    parts = []
    if added := sorted(str(k) for k in new.keys() - old.keys()):
        parts.append("new settings: " + ", ".join(added))
    if removed := sorted(str(k) for k in old.keys() - new.keys()):
        parts.append("settings gone: " + ", ".join(removed))
    if differ := sorted(
        str(k) for k in new.keys() & old.keys() if _plain(new[k]) != _plain(old[k])
    ):
        parts.append("settings changed: " + ", ".join(differ))
    others = sorted(
        k
        for k in (before.keys() | after.keys()) - {"fields"}
        if _plain(before.get(k)) != _plain(after.get(k))
    )
    if others:
        parts.append("also: " + ", ".join(others))
    return "; ".join(parts) or "details only"


def _pack_presets(analyses: dict[str, Any]) -> dict[str, Any]:
    """Store identical preset lists once (most gradient apps share one)."""
    shared: dict[str, list[Any]] = {}
    apps: dict[str, Any] = {}
    for package, entry in analyses.items():
        result = entry.get("result")
        presets = result.get("presets") if isinstance(result, dict) else None
        if not presets or not isinstance(presets, list):
            apps[package] = entry
            continue
        digest = hashlib.sha256(
            json.dumps(presets, sort_keys=True).encode()
        ).hexdigest()[:16]
        shared[digest] = presets
        apps[package] = {**entry, "result": {**result, "presets": digest}}
    return {"apps": apps, "presets": shared}


def _unpack_presets(stored: dict[str, Any]) -> dict[str, dict[str, Any]]:
    shared = stored.get("presets") or {}
    apps: dict[str, dict[str, Any]] = {}
    for package, entry in (stored.get("apps") or {}).items():
        result = entry.get("result") if isinstance(entry, dict) else None
        if isinstance(result, dict) and isinstance(result.get("presets"), str):
            presets = shared.get(result["presets"], [])
            entry = {**entry, "result": {**result, "presets": presets}}
        apps[package] = entry
    return apps


def _facts_dict(facts: DeviceFacts | None) -> dict[str, Any] | None:
    """Device facts as plain data for the helper process."""
    if facts is None:
        return None
    return {
        "features": sorted(facts.features),
        "model": facts.model,
        "screen_type": facts.screen_type,
        "screen_width": facts.screen_width,
    }


def _like_time(current: Any, new: str) -> str:
    """ "22:30" written like the SKY stored it ("22:30" or "22:30:00")."""
    if isinstance(current, str) and current.count(":") == 2 and new.count(":") == 1:
        return f"{new}:00"
    if isinstance(current, str) and current.count(":") == 1 and new.count(":") == 2:
        return new.rsplit(":", 1)[0]
    return new


def split_ref(ref: str) -> tuple[str, str]:
    """Split "package|widget" into its parts."""
    package, _, widget = ref.partition("|")
    return package, widget


class SkyAppSettingsCoordinator(DataUpdateCoordinator[dict[str, dict[str, Any]]]):
    """Polls the settings of the selected effect widgets and the DMX config.

    ``data`` maps "package|widget" to the widget's complete settings object;
    ``dmx`` holds the DMX configuration (empty dict if never configured).
    """

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: ConfigEntry,
        api: LaMetricPrivateApi,
        selected: list[str],
    ) -> None:
        """Set up polling for the selected widgets."""
        super().__init__(
            hass,
            LOGGER,
            name=f"{DOMAIN}_app_settings",
            config_entry=config_entry,
            update_interval=APP_SETTINGS_REFRESH_INTERVAL,
        )
        self.api = api
        self.selected = list(dict.fromkeys(selected))
        self.masks: list[dict[str, Any]] = []
        # pictures the SKY serves (style previews), by path
        self._pictures: dict[str, bytes] = {}
        self.dmx: dict[str, Any] | None = None
        self.titles: dict[str, str] = {}
        # app icon as the SKY lists it (an address on the SKY), by package
        self.app_icons: dict[str, str] = {}
        # entities built in this setup (to remove those no longer provided)
        self.built_refs: set[str] = set()
        self.provided_ids: set[str] = set()
        self.device_icons: list[dict[str, Any]] = []
        # Flags an app offers ({"image", "name"}) by package; read through the
        # app action its settings page uses (Flags of the World)
        self.flags: dict[str, list[dict[str, Any]]] = {}
        # GIF folder import state per GIFs widget (see effect_entities)
        self.gif_folders: dict[str, Any] = {}
        # icon library search per Clock / GIFs widget (icon_library_entities)
        self.icon_searches: dict[str, Any] = {}
        # Ref of the effect on screen (the only one read on most polls)
        self.visible_ref: Callable[[], str | None] | None = None
        # Asking an app (invoke_action) brings it to the screen: the effect on
        # screen is read before and shown again afterwards
        self.read_visible: Callable[[], Awaitable[str | None]] | None = None
        self.show_ref: Callable[[str], Awaitable[None]] | None = None
        # Widgets changed while not on screen: some apps (Clock) only take
        # changes while shown, so these are written again once shown
        self.changed_hidden: set[str] = set()
        self._last_full = 0.0
        self._force_full = False
        self.lab: Any = None  # polling values (polling.py)
        # one write at a time per app / effect instance: each write re-reads
        # and writes the complete object, so two at once would lose a change
        self._write_locks: dict[str, asyncio.Lock] = {}
        self._settings_pages_tried = False
        self.display_on: Callable[[], bool | None] | None = None
        # a stream runs: the SKY answers slowly, so nothing is read meanwhile
        self.streaming: Callable[[], bool] = lambda: False
        # Turns the SKY on before something is shown (DMX input); settings
        # are written without turning it on
        self.before_show: Callable[[], Awaitable[None]] | None = None
        # Settings-page analyses per package (stored across restarts)
        self._store: Store[dict[str, Any]] = Store(hass, 1, ANALYSIS_STORE)
        self.analyses: dict[str, dict[str, Any]] = {}
        self._device_info: dict[str, Any] | None = None
        self._device_layout: dict[str, Any] | None = None
        # one-time changes already made ("<entry id>:<name>")
        self.migrations: set[str] = set()
        self._analysed: dict[str, EffectMeta] = {}
        self._hidden: dict[str, frozenset[str]] = {}
        # what the analysis found per package: the app's own gradient presets
        # and where the choices of a setting come from (action/resource)
        self._presets: dict[str, tuple[dict[str, Any], ...]] = {}
        self._options_from: dict[str, dict[str, str]] = {}
        # settings worked out by running the page (live_page): the page per
        # package, what its controls show per widget, and the answers of the
        # app actions pages ask for (rules such as the Flags "Center")
        self._live_args: dict[str, bool] = {}
        # pages are parsed, analysed and run in a helper process
        self.pages: Any = PageWorker()
        self._live_seen: dict[str, str] = {}
        self.live_states: dict[str, dict[tuple[str, ...], ControlState]] = {}
        self.page_answers: dict[str, dict[str, Any]] = {}
        # answers of app actions ("package|action"), kept across restarts:
        # asking an app brings it to the screen (Flags of the World)
        self.action_answers: dict[str, Any] = {}
        # SKY settings of the LaMetric app's device page: text animation,
        # device sharing, sleep mode (read on every poll; the list once)
        self.display: dict[str, Any] | None = None
        self.text_animations: list[dict[str, Any]] = []
        self.status: dict[str, Any] | None = None
        self.screensaver: dict[str, Any] | None = None
        # the device's settings page (GET /api/v1/device/settings): which
        # settings it offers and their titles; None while unknown
        self.settings_pages: list[dict[str, Any]] | None = None
        self.privacy: dict[str, Any] | None = None
        self.clock: dict[str, Any] | None = None
        self.locale: dict[str, Any] | None = None
        # logged in like the SKY's web portal: full rights (e.g. sharing)
        # (config entry data is a read-only mapping, not a dict)
        data = getattr(config_entry, "data", None)
        self.portal_login = isinstance(data, Mapping) and bool(
            data.get(CONF_PORTAL_KEY)
        )
        # called once when the SKY refuses the web portal login
        self.on_login_rejected: Callable[[], None] | None = None
        self._login_rejected = False
        # colours switched off, to bring back on turning on: (ref, key, slot);
        # kept across restarts
        self.switched_off_colors: dict[tuple[str, str, int], Any] = {}
        entry_id = str(getattr(config_entry, "entry_id", "") or "")
        self._colors_store: Store[dict[str, Any]] = Store(
            hass, 1, f"{SWITCHED_OFF_STORE}.{entry_id}"
        )
        # Time Server "Other" chosen, own servers not entered yet
        self.ntp_other_chosen = False
        # controls whose settings the SKY refuses to this key (not shown)
        self.refused: set[str] = set()
        # Shape (read only): the panel layout and the panels
        self.layout: dict[str, Any] | None = None
        self.panels: list[dict[str, Any]] = []
        # called when a settings page is really read (not taken from the store)
        self.on_analysis_start: Callable[[str], None] | None = None
        self.analysing = False  # pages are being read (start or button)
        # apps whose analysis failed in the last run: package -> reason
        self.analysis_errors: dict[str, str] = {}

    async def async_load_metadata(self) -> None:
        """Load the stored analyses of the settings pages."""
        stored = await self._store.async_load()
        self.analyses = _unpack_presets(stored or {})
        self.migrations = set((stored or {}).get("migrations") or [])
        # flag lists read before (asking the app again would show it)
        self.flags = {
            package: flags
            for package, flags in ((stored or {}).get("flags") or {}).items()
            if isinstance(flags, list) and flags
        }
        answers = (stored or {}).get("actions")
        self.action_answers = dict(answers) if isinstance(answers, dict) else {}
        for package, entry in self.analyses.items():
            self._use_analysis(package, entry)
        colors = await self._colors_store.async_load()
        for item in (colors or {}).get("colors") or []:
            if isinstance(item, list) and len(item) == 4:
                ref, key, slot, value = item
                self.switched_off_colors[(str(ref), str(key), int(slot))] = value

    def _use_analysis(self, package: str, entry: dict[str, Any]) -> None:
        """Use a stored analysis; an older format is used until it is read again."""
        if "result" not in entry:
            self._analysed.pop(package, None)
            return
        title = self.titles.get(package) or entry.get("title") or package
        result = from_json(entry["result"])
        self._analysed[package] = result.as_meta(package, title)
        self._hidden[package] = frozenset(result.hidden)
        self._presets[package] = tuple(result.presets)
        self._options_from[package] = dict(result.options_from)

    def presets_for(self, package: str) -> tuple[dict[str, Any], ...]:
        """The named gradients the app's own settings page offers.

        Empty until the page was analysed (only "Custom" is offered then).
        """
        return self._presets.get(package, ())

    def flag_action(self, package: str, key: str) -> str:
        """The app action the settings page calls for the flag choices."""
        source = self._options_from.get(package, {}).get(key, "")
        kind, _, name = source.partition(":")
        return name if kind == "action" and name else FLAGS_ACTION

    def flags_for(self, package: str) -> list[dict[str, Any]]:
        """Flags (pictures from the app's files) an app offers."""
        return self.flags.get(package, [])

    def support_of(self, package: str) -> str:
        """Where an effect's settings description comes from."""
        return SUPPORT_ANALYSED if package in self._analysed else SUPPORT_BASIC

    def needs_analysis(self, package: str) -> bool:
        """No analysis of the app yet, or one in an older format."""
        entry = self.analyses.get(package)
        return entry is None or entry.get("version") != ANALYSIS_VERSION

    async def async_analyse_pending(self, *, force: bool = False) -> int:
        """Analyse the selected apps whose description is missing or outdated.

        Runs in the background after setup (``force``: every app, from the
        "Analyse all apps / effects" button); returns how many apps got a new
        description (the entities are rebuilt then). Failures keep the app's
        previous description (basic settings if there is none) and are retried
        on the next start.
        """
        packages = {split_ref(ref)[0] for ref in self.selected}
        changed = 0
        self.analysis_errors = {}
        self.analysing = True
        try:
            for package in sorted(packages):
                changed += await self._async_analyse_one(package, force)
        finally:
            self.analysing = False
        return changed

    async def _async_analyse_one(self, package: str, force: bool) -> int:
        """1 when the app's description changed (its entities are rebuilt),
        else 0 - also when it was read again with the same outcome (e.g. after
        the app's screen type on the SKY changed), so nothing reloads then."""
        before = self.analyses.get(package)
        try:
            entry = await self.async_analyse(package, force=force)
        except HomeAssistantError as error:
            LOGGER.warning("Could not analyse the settings of %s: %s", package, error)
            self.analysis_errors[package] = str(error)
            return 0
        if entry is before:
            return 0
        if before is not None and _same_result(
            before.get("result"), entry.get("result")
        ):
            return 0
        LOGGER.warning(
            "Settings of %s read again with a different outcome (%s); its "
            "entities are rebuilt",
            package,
            _result_change(
                before.get("result") if before else None, entry.get("result")
            ),
        )
        return 1

    async def async_analyse(
        self, package: str, *, force: bool = False
    ) -> dict[str, Any]:
        """Read an app's settings page and store what it describes.

        Unchanged pages (same script) are not analysed again unless forced.
        """
        facts, app_version = await self._async_device_facts(package)
        device = _facts_summary(facts)
        cached = self.analyses.get(package)
        if (
            not force
            and cached
            and app_version is not None
            and cached.get("version") == ANALYSIS_VERSION
            and cached.get("app_version") == app_version
            and cached.get("device") == device
        ):
            return cached  # same app version and device: nothing to redo
        try:
            page = await self.api.get_settings_page(package)
            settings = await self._settings_sample(package)
        except LaMetricPrivateApiError as error:
            raise HomeAssistantError(
                f"Could not read the settings page: {error}"
            ) from error
        if page is None:
            raise HomeAssistantError(
                "This app / effect has no settings page to analyse"
            )
        script, source = page
        if (
            not force
            and cached
            and cached.get("script") == script
            and cached.get("version") == ANALYSIS_VERSION
            and cached.get("device") == device
        ):
            return cached
        if self.on_analysis_start is not None:
            self.on_analysis_start(package)
        # a new analysis asks the app's actions again (once)
        for key in [k for k in self.action_answers if k.startswith(f"{package}|")]:
            del self.action_answers[key]
        data = await self._async_page_data(package, page_sources(source))
        try:  # in the helper process (see page_worker)
            result = from_json(
                await self.hass.async_add_executor_job(
                    self.pages.call,
                    "analyse",
                    source,
                    settings,
                    _facts_dict(facts),
                    data,
                    self.titles.get(package, package),
                    self._device_layout,
                )
            )
        except PageWorkerError as error:  # parser errors on unexpected pages
            raise HomeAssistantError(
                f"Could not analyse the settings page: {error}"
            ) from error
        entry = {
            "version": ANALYSIS_VERSION,
            "script": script,
            "title": self.titles.get(package, package),
            "analysed": dt_util.utcnow().isoformat(),
            "app_version": app_version,
            "device": device,
            "result": to_json(result),
        }
        self.analyses[package] = entry
        self._use_analysis(package, entry)
        self.flags.pop(package, None)  # read again for the (updated) app
        await self._async_save_store()
        return entry

    async def _async_device_facts(
        self, package: str
    ) -> tuple[DeviceFacts | None, str | None]:
        """What the settings pages ask about this SKY, and the app version.

        Capabilities and model from /api/v1/info, the layout, and the screen
        type of the app instance ("frame" for the Clock on a tile layout,
        "screen" when the tiles form an info screen).
        """
        try:
            if self._device_info is None:
                self._device_info = await self.api.get_info()
                self._device_layout = await self.api.get_layout()
            app = await self.api.get_app(package)
        except LaMetricPrivateApiError as error:
            LOGGER.debug("No device facts for the analysis: %s", error)
            return None, None
        version = app.get("version")
        app_version = f"{version}/{app.get('version_code')}" if version else None
        selected = {
            split_ref(r)[1] for r in self.selected if split_ref(r)[0] == package
        }
        widgets = [w for w in app.get("widgets") or [] if isinstance(w, dict)]
        widget = next((w for w in widgets if w.get("uuid") in selected), None)
        if widget is None and widgets:
            widget = widgets[0]
        screen_type = widget.get("current_screen_type") if widget else None
        facts = DeviceFacts.from_device(
            self._device_info, self._device_layout, screen_type
        )
        return facts, app_version

    def _widget_of(self, package: str) -> str | None:
        """A selected instance of the app (app actions run on one)."""
        return next(
            (split_ref(r)[1] for r in self.selected if split_ref(r)[0] == package),
            None,
        )

    async def _async_page_data(
        self, package: str, sources: tuple[list[str], list[str]]
    ) -> dict[str, Any]:
        """Answers of the app actions and the app files a settings page loads.

        The page asks for these when it opens (they only read).
        """
        actions, resources = sources
        data: dict[str, Any] = {}
        for path in resources:
            try:
                data[f"resource:{path}"] = await self.api.get_app_resource(
                    package, path.lstrip("/").removeprefix("res/")
                )
            except LaMetricPrivateApiError as error:
                LOGGER.debug("No file %s of %s: %s", path, package, error)
        widget = self._widget_of(package)
        for name in actions:
            if widget is None:
                break
            try:
                data[f"action:{name}"] = await self._async_action(package, widget, name)
            except LaMetricPrivateApiError as error:
                LOGGER.debug("No answer for %s of %s: %s", name, package, error)
        return data

    async def _async_live_page(self, package: str) -> bool:
        """Hand an app's settings page to the helper for live use (once)."""
        if package in self._live_args:
            return self._live_args[package]
        ready = False
        try:
            page = await self.api.get_settings_page(package)
            if page is not None:
                source = page[1]
                facts, _ = await self._async_device_facts(package)
                self.pages.prepare(
                    package,
                    source,
                    await self._async_page_data(package, page_sources(source)),
                    self.titles.get(package, package),
                    sorted(facts.features) if facts else [],
                    (facts.screen_type or "freeform") if facts else "freeform",
                    dict(self._device_layout or {}),
                )
                ready = True
        except LaMetricPrivateApiError as error:
            LOGGER.warning("Could not load the settings page of %s: %s", package, error)
        self._live_args[package] = ready
        return ready

    async def async_close(self) -> None:
        """Stop the helper process (integration unloaded)."""
        await self.hass.async_add_executor_job(self.pages.close)

    def _live_fields(self, ref: str) -> list[EffectField]:
        meta = self.metadata_for(ref)
        return [f for f in (meta.fields if meta else ()) if f.kind in LIVE_KINDS]

    async def _async_refresh_live(self, data: dict[str, dict[str, Any]]) -> None:
        """What the live controls show for the current settings."""
        for ref, settings in data.items():
            fields = self._live_fields(ref)
            if not fields:
                continue
            seen = json.dumps(settings, sort_keys=True, default=str)
            if self._live_seen.get(ref) == seen and ref in self.live_states:
                continue
            package = split_ref(ref)[0]
            if not await self._async_live_page(package):
                continue
            try:
                raw = await self.hass.async_add_executor_job(
                    self.pages.live,
                    "snapshot",
                    package,
                    settings,
                    [f.locator for f in fields],
                )
            except PageWorkerError as error:
                LOGGER.debug("Could not run the settings page for %s: %s", ref, error)
                continue
            self.live_states[ref] = {
                locator: ControlState(value, list(choices), list(items), list(groups))
                for locator, (value, choices, items, groups) in raw.items()
            }
            self._live_seen[ref] = seen

    async def _async_refresh_answers(self) -> None:
        """Answers of app actions that decide whether settings are shown."""
        for ref in self.selected:
            meta = self.metadata_for(ref)
            sources = {
                rule.lstrip("!")[1:].partition("|")[0]
                for f in (meta.fields if meta else ())
                for rule in f.requires_all
                if rule.lstrip("!").startswith("@")
            }
            package, widget = split_ref(ref)
            answers: dict[str, Any] = {}
            for source in sorted(sources):
                kind, _, name = source.partition(":")
                if kind != "action":
                    continue
                try:
                    answers[source] = await self._async_action(package, widget, name)
                except LaMetricPrivateApiError as error:
                    LOGGER.debug("No answer for %s of %s: %s", name, ref, error)
            if answers:
                self.page_answers[ref] = answers

    async def async_live_set(
        self, ref: str, locator: tuple[str, ...], value: Any
    ) -> None:
        """Change a live setting as the LaMetric app would (with its corrections)."""
        package = split_ref(ref)[0]
        if not await self._async_live_page(package):
            raise HomeAssistantError(
                "The settings page of this app / effect is not available"
            )
        settings = (self.data or {}).get(ref) or {}
        try:
            changes = await self.hass.async_add_executor_job(
                self.pages.live, "perform", package, settings, locator, value
            )
        except PageWorkerError as error:
            if error.kind == "LivePageError":
                raise HomeAssistantError(str(error)) from error
            raise HomeAssistantError(f"The settings page failed: {error}") from error
        if changes:
            await self.async_set(ref, changes)

    async def _async_save_store(self) -> None:
        await self._store.async_save(
            {
                **_pack_presets(self.analyses),
                "migrations": sorted(self.migrations),
                "flags": {p: f for p, f in self.flags.items() if f},
                "actions": self.action_answers,
            }
        )

    def remember_switched_off(self, key: tuple[str, str, int], value: Any) -> None:
        """Keep the colour of a colour switched off (saved for restarts)."""
        self.switched_off_colors[key] = value
        self._save_switched_off()

    def _save_switched_off(self) -> None:
        self._colors_store.async_delay_save(
            lambda: {"colors": [[*k, v] for k, v in self.switched_off_colors.items()]},
            5,
        )

    def forget_switched_off(self, key: tuple[str, str, int]) -> None:
        """A colour switched off is back on."""
        if self.switched_off_colors.pop(key, None) is not None:
            self._save_switched_off()

    def stored_analyses(self) -> dict[str, Any]:
        """The analyses as stored (identical preset lists only once)."""
        return _pack_presets(self.analyses)

    async def async_mark_migrated(self, name: str) -> None:
        """Remember that a one-time change was made."""
        self.migrations.add(name)
        await self._async_save_store()

    async def _settings_sample(self, package: str) -> dict[str, Any]:
        """Current settings of one instance of the app."""
        for ref, settings in (self.data or {}).items():
            if split_ref(ref)[0] == package and settings:
                return settings
        app = await self.api.get_app(package)
        widgets = app.get("widgets")
        items = widgets.values() if isinstance(widgets, dict) else widgets or []
        for widget in items:
            if isinstance(widget, dict) and isinstance(widget.get("settings"), dict):
                return dict(widget["settings"])
        return {}

    def metadata_for(self, ref: str) -> EffectMeta | None:
        """Return the settings description for a widget."""
        package, _ = split_ref(ref)
        if package in self._analysed:
            return self._analysed[package]
        settings = (self.data or {}).get(ref)
        if settings is None:
            return None
        return fallback_metadata(package, self.titles.get(package, package), settings)

    async def _async_update_data(self) -> dict[str, dict[str, Any]]:
        if self.streaming() and self.data is not None:
            return self.data  # a stream runs: keep the settings as they are
        by_package: dict[str, set[str]] = defaultdict(set)
        for ref in self.selected:
            package, widget = split_ref(ref)
            by_package[package].add(widget)

        lab = self.lab
        full_seconds = FULL_REFRESH_SECONDS
        parallel = 1
        if lab is not None:
            await lab.async_refresh()
            self.update_interval = timedelta(
                seconds=max(5, int(lab.get("settings_interval")))
            )
            full_seconds = max(30, int(lab.get("full_refresh")))
            parallel = max(1, int(lab.get("parallel")))
        now = time.monotonic()
        full = (
            self.data is None
            or self._force_full
            or now - self._last_full >= full_seconds
        )
        if (
            not full
            and lab is not None
            and lab.get("skip_when_off")
            and self.display_on is not None
            and self.display_on() is False
        ):
            return self.data  # SKY off: nothing on screen changes
        if full:
            data: dict[str, dict[str, Any]] = {}
            packages = by_package
        else:
            # only the effect on screen; the rest keeps its last state
            data = dict(self.data or {})
            visible = self.visible_ref() if self.visible_ref else None
            on_screen = split_ref(visible)[0] if visible else ""
            packages = (
                {on_screen: by_package[on_screen]} if on_screen in by_package else {}
            )
        try:
            await self._async_read_dmx()
            await self._async_read_device_settings(full)
            if by_package and not self.masks:
                self.masks = await self.api.get_panel_masks()
            # the SKY's icon catalog, for apps with an icon setting (Clock)
            icon_packages = {
                split_ref(ref)[0]
                for ref in self.selected
                if (meta := self.metadata_for(ref)) is not None
                and any(f.kind == KIND_CLOCK_ICON for f in meta.fields)
            }
            if icon_packages and (full or icon_packages & set(packages)):
                try:
                    self.device_icons = await self.api.get_device_icons()
                except LaMetricPrivateApiError as error:
                    LOGGER.debug("Could not read the SKY's icons: %s", error)
            # apps that offer flags: read the list as their settings page does
            for ref in self.selected:
                package, widget = split_ref(ref)
                if package in self.flags or (meta := self.metadata_for(ref)) is None:
                    continue
                for field in meta.fields:
                    if field.kind == KIND_FLAG_LIST:
                        await self._async_load_flags(package, widget, field.key)
                        break

            async def _read_app(package: str) -> dict[str, Any] | None:
                try:
                    return await self.api.get_app(package)
                except LaMetricPrivateApiError as error:
                    if error.status not in (400, 404):
                        raise
                    # app was uninstalled on the SKY: its widgets are gone
                    LOGGER.debug("App / effect %s is no longer installed", package)
                    return None

            names = list(packages)
            read_apps: dict[str, dict[str, Any] | None] = {}
            for start in range(0, len(names), parallel):
                chunk = names[start : start + parallel]
                results = await asyncio.gather(*(_read_app(p) for p in chunk))
                read_apps.update(zip(chunk, results, strict=True))
            for package, widgets in packages.items():
                app = read_apps.get(package)
                if app is None:
                    continue
                if app.get("title"):
                    self.titles[package] = app["title"]
                if isinstance(app.get("icon"), str) and app["icon"]:
                    self.app_icons[package] = app["icon"]
                for widget in app.get("widgets") or []:
                    if isinstance(widget, dict) and widget.get("uuid") in widgets:
                        data[f"{package}|{widget['uuid']}"] = (
                            widget.get("settings") or {}
                        )
        except LaMetricPrivateApiAuthError as error:
            if self.portal_login and self.on_login_rejected is not None:
                if not self._login_rejected:
                    self._login_rejected = True
                    self.on_login_rejected()  # back to the device API key
                raise UpdateFailed(
                    "The SKY no longer accepts the web portal login; "
                    "Home Assistant goes back to the device API key"
                ) from error
            raise UpdateFailed(
                "The SKY rejected the app-settings key; authorise again in the "
                "integration options"
            ) from error
        except LaMetricPrivateApiError as error:
            raise UpdateFailed(
                f"Failed to read app / effect settings: {failure_reason(error)}"
            ) from error
        if full:
            self._last_full = now
            self._force_full = False
            await self._async_refresh_answers()
        await self._async_refresh_live(data)
        return data

    def async_request_full(self) -> None:
        """Read every effect on the next poll, starting now."""
        self._force_full = True
        assert self.config_entry is not None
        self.config_entry.async_create_background_task(
            self.hass, self.async_request_refresh(), "lametric full refresh"
        )

    async def async_full_refresh(self) -> None:
        """Read all selected effects now (e.g. after changes in the app)."""
        self._force_full = True
        await self.async_request_refresh()

    def _write_lock(self, ref: str) -> asyncio.Lock:
        """The lock that keeps writes to one instance in order."""
        return self._write_locks.setdefault(ref, asyncio.Lock())

    async def async_set(self, ref: str, changes: dict[str, Any]) -> None:
        """Change settings of one widget (re-read, merge, write complete object)."""
        package, widget = split_ref(ref)
        try:
            async with self._write_lock(ref):
                written = await self.api.update_widget_settings(
                    package, widget, changes
                )
        except LaMetricPrivateApiError as error:
            title = self.titles.get(package, package)
            raise HomeAssistantError(
                f"Could not change the settings of {title}: {error}"
            ) from error
        if self.visible_ref is not None and self.visible_ref() == ref:
            self.changed_hidden.discard(ref)
        else:
            self.changed_hidden.add(ref)
        await self._async_refresh_live({ref: written})
        self.async_set_updated_data({**(self.data or {}), ref: written})

    async def async_apply_on_show(self, ref: str) -> None:
        """Write a widget's settings again now that it is on screen.

        The Clock, for one, keeps the settings it had while not shown and
        ignores changes written in the meantime; written while shown, it
        takes them at once.
        """
        if ref not in self.changed_hidden:
            return
        self.changed_hidden.discard(ref)
        package, widget = split_ref(ref)
        try:
            async with self._write_lock(ref):
                written = await self.api.update_widget_settings(package, widget, {})
        except LaMetricPrivateApiError as error:
            LOGGER.debug("Could not apply the settings of %s again: %s", ref, error)
            return
        LOGGER.debug("Applied settings of %s again now that it is shown", ref)
        self.async_set_updated_data({**(self.data or {}), ref: written})

    async def _async_action(self, package: str, widget: str, name: str) -> Any:
        """An app action's answer, asked once and then kept (also across
        restarts) until the app's page is analysed again: every ask brings the
        app to the screen for a moment."""
        key = f"{package}|{name}"
        if key in self.action_answers:
            return self.action_answers[key]
        async with self.display_kept():
            answer = await self.api.invoke_action(package, widget, name)
        self.action_answers[key] = answer
        await self._async_save_store()
        return answer

    @asynccontextmanager
    async def display_kept(self) -> AsyncIterator[None]:
        """Show the effect that was on screen again after asking an app.

        The SKY brings an app to the screen when one of its actions is
        invoked (Flags of the World's flag list): what was shown before is
        activated again.
        """
        before: str | None = None
        if self.read_visible is not None:
            try:
                before = await self.read_visible()
            except _DISPLAY_ERRORS as error:
                LOGGER.debug("Effect on screen not read: %s", error)
        try:
            yield
        finally:
            if before is not None and self.read_visible and self.show_ref:
                try:
                    await asyncio.sleep(0.5)
                    if await self.read_visible() != before:
                        await self.show_ref(before)
                        LOGGER.debug("Showed %s again after asking an app", before)
                except _DISPLAY_ERRORS as error:
                    LOGGER.debug("Effect %s not shown again: %s", before, error)

    async def _async_load_flags(self, package: str, widget: str, key: str) -> None:
        """Ask the app for its flag list (with the action its page calls)."""
        action = self.flag_action(package, key)
        try:
            async with self.display_kept():
                result = await self.api.invoke_action(package, widget, action)
        except LaMetricPrivateApiError as error:
            LOGGER.debug("Could not read the flag list of %s: %s", package, error)
            self.flags[package] = []  # not asked again until the next start
            return
        data = result.get("data", result) if isinstance(result, dict) else {}
        lists = [data.get("flags")] if isinstance(data, dict) else []
        if isinstance(data, dict):  # any list of {"image", "name"} entries
            lists += [v for k, v in data.items() if k != "flags"]
        elif isinstance(data, list):
            lists = [data]
        for flags in lists:
            if not isinstance(flags, list):
                continue
            found = [
                {"image": f["image"], "name": f["name"]}
                for f in flags
                if isinstance(f, dict) and f.get("name") and f.get("image")
            ]
            if found:
                self.flags[package] = found
                await self._async_save_store()
                return
        self.flags[package] = []

    async def async_download_icon(self, url: str) -> bytes:
        """Download an icon image from the SKY."""
        try:
            return await self.api.download(url)
        except LaMetricPrivateApiError as error:
            raise HomeAssistantError(f"Could not load the icon: {error}") from error

    def _widget_ids(self, app: dict[str, Any]) -> set[str]:
        return {
            w["uuid"]
            for w in app.get("widgets") or []
            if isinstance(w, dict) and w.get("uuid")
        }

    def _set_selection(self, selected: list[str]) -> None:
        """Store the selected effects (the integration reloads)."""
        entry = self.config_entry
        assert entry is not None
        self.hass.config_entries.async_update_entry(
            entry, options={**entry.options, CONF_EFFECT_WIDGETS: selected}
        )

    async def async_clone_widget(self, ref: str) -> str | None:
        """Copy an effect; the copy is added to the selected effects."""
        package, widget = split_ref(ref)
        try:
            before = await self.api.get_app(package)
            limit = before.get("widget_install_limit")
            if isinstance(limit, int) and len(self._widget_ids(before)) >= limit:
                raise HomeAssistantError(
                    f"{before.get('title', package)} allows at most {limit} copies"
                )
            await self.api.clone_widget(package, widget)
            after = await self.api.get_app(package)
        except LaMetricPrivateApiError as error:
            raise HomeAssistantError(
                f"Could not copy the app / effect: {error}"
            ) from error
        new = sorted(self._widget_ids(after) - self._widget_ids(before))
        if not new:
            return None
        new_ref = f"{package}|{new[0]}"
        self._set_selection([*self.selected, new_ref])
        return new_ref

    async def async_delete_widget(self, ref: str) -> None:
        """Delete an effect from the SKY and drop it from the selection."""
        package, widget = split_ref(ref)
        try:
            app = await self.api.get_app(package)
            minimum = app.get("widget_min_limit")
            if isinstance(minimum, int) and len(self._widget_ids(app)) <= minimum:
                raise HomeAssistantError(
                    f"{app.get('title', package)} needs at least {minimum} instance(s)"
                )
            await self.api.delete_widget(package, widget)
        except LaMetricPrivateApiError as error:
            raise HomeAssistantError(
                f"Could not delete the app / effect: {error}"
            ) from error
        self._set_selection([r for r in self.selected if r != ref])

    async def async_move_widget(self, widget: str, position: int) -> list[str]:
        """Move a widget to a 1-based position in the display order.

        Re-reads the order first so changes made in the LaMetric app are kept;
        returns the order that was written.
        """
        try:
            order = await self.api.get_app_order()
            if widget not in order:
                raise HomeAssistantError(
                    f"Widget {widget} is not in the app / effect order"
                )
            order.remove(widget)
            order.insert(max(0, min(position - 1, len(order))), widget)
            await self.api.put_app_order(order)
        except LaMetricPrivateApiError as error:
            raise HomeAssistantError(f"Could not change the order: {error}") from error
        return order

    async def async_picture(self, url: str) -> bytes | None:
        """A picture the SKY serves (e.g. a style preview), kept once read.

        Read from the SKY's current address: stored links may name an old one.
        """
        path = urlsplit(url).path if "://" in url else url
        if not path.startswith("/"):
            return None
        if path not in self._pictures:
            try:
                self._pictures[path] = await self.api.get_raw(path, 2 * 1024 * 1024)
            except LaMetricPrivateApiError as error:
                LOGGER.debug("Could not load the picture %s: %s", path, error)
                return None
        return self._pictures[path]

    def settings_page(self, page_class: str) -> dict[str, Any] | None:
        """The device's settings page entry for a control ("sacn", ...)."""
        names = PAGE_CLASS_ALIASES.get(page_class, (page_class,))
        return next(
            (p for p in self.settings_pages or [] if p.get("class") in names), None
        )

    def lists(self, page_class: str) -> bool:
        """Whether the device's settings page lists this control (even if the
        SKY refuses it to this key); True while the page is unknown."""
        return self.settings_pages is None or self.settings_page(page_class) is not None

    def offers(self, page_class: str) -> bool:
        """Whether the device's settings page has this control.

        While the page is unknown (older firmware, read error) the known
        controls are offered and show as unavailable when they can't be read.
        """
        if page_class in self.refused:
            return False
        return self.lists(page_class)

    async def _async_read_device_settings(self, full: bool) -> None:
        """Settings of the device's settings page that Home Assistant shows.

        Which ones exist comes from the device (``/api/v1/device/settings``).
        Values that change often are read on every poll, the rest on a full
        refresh. Errors keep the last values; they never make the effects
        unavailable.
        """
        # without a page (the SKY refuses it with 401 without a portal login)
        # it is asked again only on full refreshes, not on every poll
        if full or (self.settings_pages is None and not self._settings_pages_tried):
            self._settings_pages_tried = True
            pages = await self._async_read(
                "settings page", self.api.get_device_settings
            )
            if pages:
                self.settings_pages = pages
        # (control, attribute, read, read on every poll)
        reads: list[tuple[str, str, Callable[[], Awaitable[Any]], bool]] = [
            ("text_style", "display", self.api.get_display, True),
            ("device_sharing", "status", self.api.get_status, True),
            ("screen_saver_sleep_mode", "screensaver", self.api.get_screensaver, True),
            ("text_style", "text_animations", self.api.get_text_animations, False),
            ("privacy", "privacy", self.api.get_privacy, False),
            ("time_source", "clock", self.api.get_clock, False),
            ("locale_timezone", "clock", self.api.get_clock, False),
            ("locale_region", "locale", self.api.get_locale, False),
            ("layout_shape", "status", self.api.get_status, True),
            ("layout_shape", "layout", self.api.get_layout, False),
            ("layout_shape", "panels", self.api.get_layout_panels, False),
            ("sacn", "layout", self.api.get_layout, False),
            ("sacn", "panels", self.api.get_layout_panels, False),
        ]
        done: set[str] = set()
        for page_class, attr, read, every_poll in reads:
            if attr in done or not self.offers(page_class):
                continue
            if not (every_poll or full or not getattr(self, attr)):
                continue
            done.add(attr)
            value = await self._async_read(attr, read, page_class)
            if value is not None:
                setattr(self, attr, value)
        if full or self._device_info is None:
            info = await self._async_read("info", self.api.get_info)
            if info is not None:
                self._device_info = info

    async def _async_read(
        self,
        what: str,
        read: Callable[[], Awaitable[Any]],
        page_class: str | None = None,
    ) -> Any:
        """One read of a device setting; None when the device refused it.

        Some settings are refused to the app-settings key (HTTP 401/403).
        That only hides those settings; a key the SKY rejects as a whole
        shows up when the effects are read.
        """
        try:
            return await read()
        except LaMetricPrivateApiConnectionError:
            raise
        except LaMetricPrivateApiAuthError as error:
            if page_class is not None and page_class not in self.refused:
                self.refused.add(page_class)
                LOGGER.info(
                    "The SKY does not share its %s settings with this key (%s); "
                    "they are left out",
                    page_class,
                    error,
                )
            else:
                LOGGER.debug("The SKY refused its %s: %s", what, error)
            return None
        except LaMetricPrivateApiError as error:
            LOGGER.debug("Could not read the SKY's %s: %s", what, error)
            return None

    async def _async_write(
        self,
        what: str,
        write: Awaitable[Any],
        attr: str | None = None,
        read: Callable[[], Awaitable[Any]] | None = None,
    ) -> None:
        """Change a device setting, then read it back."""
        try:
            await write
            if attr is not None and read is not None:
                setattr(self, attr, await read())
        except LaMetricPrivateApiAuthError as error:
            raise HomeAssistantError(
                f"The SKY does not let Home Assistant change {what} (HTTP "
                f"{error.status}). In the integration's options, tick \"Log in "
                f"like the SKY's web portal\" and press a button on the SKY"
            ) from error
        except LaMetricPrivateApiError as error:
            raise HomeAssistantError(f"Could not change {what}: {error}") from error
        self.async_update_listeners()

    async def async_set_privacy(
        self, analytics: bool | None = None, crashes: bool | None = None
    ) -> None:
        """Share analytics / crash reports, as the device's page does.

        Turning analytics off turns crash reports off too.
        """
        current = self.privacy or {}
        body: dict[str, Any] = {}
        if analytics is not None:
            body["allow_send_stats"] = analytics
            body["auto_send_crash"] = (
                bool(current.get("auto_send_crash")) if analytics else False
            )
        if crashes is not None:
            body["auto_send_crash"] = crashes
        await self._async_write(
            "privacy", self.api.set_privacy(body), "privacy", self.api.get_privacy
        )

    async def async_set_clock(self, **values: Any) -> None:
        """Timezone (``timezone``) or time servers (``ntp_servers``)."""
        await self._async_write(
            "the time settings",
            self.api.set_clock(values),
            "clock",
            self.api.get_clock,
        )

    async def async_set_device_shared(self, shared: bool) -> None:
        """Share the SKY (public) or make it private (needs the portal login)."""
        await self._async_write(
            "device sharing",
            self.api.set_device_shared(shared),
            "status",
            self.api.get_status,
        )

    async def async_locate_panel(self, panel: str) -> None:
        """Light one panel up yellow (the web portal's Locate)."""
        await self._async_write("sACN", self.api.highlight_panel(panel))

    async def async_change_dmx(
        self,
        change: Callable[[dict[str, Any], dict[str, Any], list[dict[str, Any]]], None],
    ) -> None:
        """Change the sACN configuration, written whole as the web portal does.

        ``change(config, layout, panels)`` edits a copy; a SKY without a
        configuration starts from the web portal's default.
        """
        try:
            config = copy.deepcopy(await self._async_read_dmx() or {})
            layout = self._device_layout or await self.api.get_layout()
            panels = await self.api.get_layout_panels()
            if not config:
                config = default_dmx_config(layout, panels)
            change(config, layout, panels)
            await self.api.put_dmx(config)
        except LaMetricPrivateApiError as error:
            raise HomeAssistantError(f"Could not change sACN: {error}") from error
        self.dmx = config
        self.async_update_listeners()

    async def async_set_text_animation(
        self, scroll_type: str, scroll_speed: float | None = None
    ) -> None:
        """Change the text animation (and speed) as the LaMetric app does."""
        try:
            await self.api.set_text_animation(scroll_type, scroll_speed)
            self.display = await self.api.get_display()
        except LaMetricPrivateApiError as error:
            raise HomeAssistantError(
                f"Could not change the text animation: {error}"
            ) from error
        if scroll_speed is not None:
            for animation in self.text_animations:
                if animation.get("scroll_type") == scroll_type:
                    animation["scroll_speed"] = scroll_speed
        self.async_update_listeners()

    @property
    def features(self) -> frozenset[str]:
        """Capabilities the SKY reports ("sensor.light", "audio.out", ...)."""
        info = self._device_info or {}
        return frozenset(str(f) for f in info.get("features") or [])

    async def async_set_sleep(
        self,
        mode: str | None = None,
        start: str | None = None,
        end: str | None = None,
    ) -> None:
        """Change the sleep mode ("off"/"time_based") or its times ("HH:MM").

        Written as the SKY's page writes it: the whole screensaver object
        with only the chosen parts changed.
        """
        try:
            config = copy.deepcopy(await self.api.get_screensaver())
            modes = config.setdefault("modes", {})
            timed = modes.setdefault("time_based", {})
            if mode is not None:
                config["enabled"] = mode != "off"
                for name, values in modes.items():
                    if isinstance(values, dict):
                        values["enabled"] = name == mode
            if start is not None:
                timed["local_start_time"] = _like_time(
                    timed.get("local_start_time"), start
                )
            if end is not None:
                timed["local_end_time"] = _like_time(timed.get("local_end_time"), end)
            await self.api.set_screensaver(config)
            self.screensaver = await self.api.get_screensaver()
        except LaMetricPrivateApiError as error:
            raise HomeAssistantError(
                f"Could not change the sleep mode: {error}"
            ) from error
        self.async_update_listeners()

    async def _async_read_dmx(self) -> dict[str, Any] | None:
        """Read the DMX configuration, keeping the last one on device errors.

        The SKY sometimes answers ``GET /api/v1/dmx`` with HTTP 500 ("Failed
        to get dmx state"); that must not make all effect entities
        unavailable.
        """
        try:
            self.dmx = await self.api.get_dmx()
        except LaMetricPrivateApiAuthError, LaMetricPrivateApiConnectionError:
            raise
        except LaMetricPrivateApiError as error:
            LOGGER.debug("Could not read the DMX configuration: %s", error)
        return self.dmx

    async def async_leave_dmx(self) -> bool:
        """Switch DMX input off if it is on; return whether it was on."""
        try:
            config = await self._async_read_dmx()
        except LaMetricPrivateApiError as error:
            LOGGER.debug(
                "Could not check DMX before activating an app / effect: %s", error
            )
            return False
        if not config or not config.get("enabled"):
            return False
        await self.async_set_dmx_enabled(False)
        return True

    async def async_write_dmx(self, config: dict[str, Any]) -> None:
        """Write a whole sACN/DMX configuration (an effect's or a kept one)."""
        if config.get("enabled") and self.before_show is not None:
            await self.before_show()  # DMX input is only visible while on
        try:
            await self.api.put_dmx(config)
        except LaMetricPrivateApiError as error:
            raise HomeAssistantError(f"Could not change DMX: {error}") from error
        self.dmx = config
        self.async_update_listeners()

    async def async_set_dmx_enabled(self, enabled: bool) -> None:
        """Switch sACN/DMX input on or off.

        Re-reads the configuration first; if the SKY has none yet, the web
        admin's default configuration is created.
        """
        if enabled and self.before_show is not None:
            await self.before_show()  # DMX input is only visible while on
        try:
            config = await self._async_read_dmx() or {}
            if not config:
                config = default_dmx_config(
                    await self.api.get_layout(), await self.api.get_layout_panels()
                )
            config = {**config, "enabled": enabled}
            await self.api.put_dmx(config)
        except LaMetricPrivateApiError as error:
            raise HomeAssistantError(f"Could not change DMX: {error}") from error
        self.dmx = config
        self.async_update_listeners()
