"""The LaMetric icon gallery (developer.lametric.com), searchable offline.

The gallery has tens of thousands of 8x8 icons, the same the LaMetric app
offers. Its list (id, title, picture address) is downloaded once, kept in
Home Assistant's storage and refreshed weekly; pictures are downloaded only
for the icons shown, and kept while Home Assistant runs. Search runs on the
stored list, ranked by popularity (the gallery's own order). This is the
only part of the integration that contacts LaMetric's server, and only when
the icon library is switched on under Configure.
"""

from __future__ import annotations

import asyncio
import re
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import aiohttp
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store

from .const import CONF_ICON_LIBRARY, DOMAIN, LOGGER

GALLERY_URL = "https://developer.lametric.com/api/v2/icons"
PICTURE_PREFIX = "https://developer.lametric.com/content/apps/icon_thumbs/"
REFRESH_SECONDS = 7 * 24 * 3600  # the list is read again after a week
RETRY_SECONDS = 600  # after a failed download
FETCH_PAGE_SIZE = 5000
MAX_PAGES = 100  # 500,000 icons at most
LIST_VERSION = 2  # lists of earlier versions are downloaded again
MAX_LIST_BYTES = 64 * 1024 * 1024
MAX_PICTURE_BYTES = 256 * 1024
KEPT_PICTURES = 600
KEPT_SEARCHES = 32
RECENT_COUNT = 24
PAGE_SIZE = 24  # icons per result page (adjustable: 6 to 96)
MIN_PAGE_SIZE = 6
MAX_PAGE_SIZE = 96

STORE_KEY = f"{DOMAIN}.icon_library"
RECENT_KEY = f"{DOMAIN}.icon_library_recent"
DATA_KEY = f"{DOMAIN}_icon_library"

SEARCH_SUFFIX = "-icon_search"
# the entities that are enabled / disabled together with the search
FOLLOWERS: tuple[tuple[str, str], ...] = (
    ("number", "-icon_page"),
    ("number", "-icon_per_page"),
    ("image", "-icon_results"),
    ("select", "-icon_choice"),
    ("button", "-icon_use"),
    ("sensor", "-icon_stats"),
    ("sensor", "-icon_matches"),
)


def follower_ids(search_id: str) -> list[tuple[str, str]]:
    """(platform, unique id) of the entities that follow a search entity."""
    if not search_id.endswith(SEARCH_SUFFIX):
        return []
    base = search_id.removesuffix(SEARCH_SUFFIX)
    return [(platform, f"{base}{suffix}") for platform, suffix in FOLLOWERS]


_ID_QUERY = re.compile(r"^#?\s*(\d+)$")


@dataclass(frozen=True, slots=True)
class GalleryIcon:
    """One icon of the gallery."""

    id: int
    title: str
    url: str
    rank: int  # 0 = most popular

    @property
    def label(self) -> str:
        """How it is shown: "#87 Smile"."""
        return f"#{self.id} {self.title}".rstrip()


def _pack(icon: dict[str, Any]) -> list[Any] | None:
    """[id, title, picture address (short when it has the usual form)]."""
    try:
        icon_id = int(icon["id"])
    except KeyError, TypeError, ValueError:
        return None
    url = str(icon.get("url") or "")
    if not url:
        return None
    short = url.removeprefix(PICTURE_PREFIX) if url.startswith(PICTURE_PREFIX) else url
    return [icon_id, str(icon.get("title") or "").strip(), short]


def _unpack(rank: int, packed: list[Any]) -> GalleryIcon:
    icon_id, title, url = packed
    full = url if "://" in url else f"{PICTURE_PREFIX}{url}"
    return GalleryIcon(int(icon_id), str(title), full, rank)


def _words(text: str) -> list[str]:
    return [w for w in re.split(r"[^\w]+", text.casefold()) if w]


class IconLibrary:
    """The gallery list, its search, the pictures and the recently used icons."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Nothing loaded yet."""
        self.hass = hass
        self._store: Store[dict[str, Any]] = Store(hass, 1, STORE_KEY)
        self._recent_store: Store[list[int]] = Store(hass, 1, RECENT_KEY)
        self.icons: list[GalleryIcon] = []
        self._by_id: dict[int, GalleryIcon] = {}
        self._titles: list[str] = []
        self.loaded_at: float | None = None
        self.error: str | None = None
        self._failed_at = 0.0
        self.recent: list[int] = []
        self._pictures: OrderedDict[int, bytes] = OrderedDict()
        self._results: OrderedDict[str, list[GalleryIcon]] = OrderedDict()
        self._lock = asyncio.Lock()
        self._listeners: list[Callable[[], None]] = []
        self._restored = False

    # Listeners ----------------------------------------------------------

    @callback
    def async_add_listener(self, update: Callable[[], None]) -> CALLBACK_TYPE:
        """Call ``update`` when the list or the recent icons change."""
        self._listeners.append(update)

        @callback
        def remove() -> None:
            if update in self._listeners:
                self._listeners.remove(update)

        return remove

    @callback
    def _notify(self) -> None:
        for update in list(self._listeners):
            update()

    # Loading ------------------------------------------------------------

    @property
    def ready(self) -> bool:
        """Whether the list is there to search."""
        return bool(self.icons)

    def _use(self, packed: list[list[Any]], loaded_at: float) -> None:
        self.icons = [_unpack(rank, p) for rank, p in enumerate(packed)]
        self._by_id = {i.id: i for i in self.icons}
        self._titles = [i.title.casefold() for i in self.icons]
        self.loaded_at = loaded_at
        self._results.clear()

    async def async_ensure_loaded(self) -> None:
        """Load the stored list; download it when missing or a week old."""
        async with self._lock:
            if not self._restored:
                self._restored = True
                stored = await self._store.async_load()
                if stored and isinstance(stored.get("icons"), list):
                    # an older list (first test builds stopped at 10,000
                    # icons) counts as outdated and is downloaded again
                    loaded_at = (
                        float(stored.get("loaded_at") or 0)
                        if stored.get("version") == LIST_VERSION
                        else 0.0
                    )
                    self._use(stored["icons"], loaded_at)
                self.recent = [
                    int(i) for i in (await self._recent_store.async_load() or [])
                ]
                if self.icons:
                    self._notify()
            now = time.time()
            fresh = self.loaded_at is not None and (
                now - self.loaded_at < REFRESH_SECONDS
            )
            if fresh or now - self._failed_at < RETRY_SECONDS:
                return
            try:
                packed = await self._async_download()
            except HomeAssistantError as error:
                self._failed_at = now
                self.error = str(error)
                LOGGER.warning("Could not load the LaMetric icon gallery: %s", error)
                self._notify()
                return
            self.error = None
            self._use(packed, now)
            await self._store.async_save(
                {"version": LIST_VERSION, "loaded_at": now, "icons": packed}
            )
            LOGGER.debug("LaMetric icon gallery: %s icons", len(self.icons))
            self._notify()

    async def _async_download(self) -> list[list[Any]]:
        """All icons, most popular first (page by page)."""
        session = async_get_clientsession(self.hass)
        packed: list[list[Any]] = []
        seen: set[int] = set()
        page = 0
        full = 0
        while True:
            params = {
                "page": str(page),
                "page_size": str(FETCH_PAGE_SIZE),
                "fields": "id,title,url",
                "order": "popular",
            }
            try:
                async with session.get(
                    GALLERY_URL,
                    params=params,
                    timeout=aiohttp.ClientTimeout(total=120),
                ) as response:
                    if response.status >= 400:
                        raise HomeAssistantError(
                            f"the gallery answered with {response.status}"
                        )
                    body = await _read_all(response, MAX_LIST_BYTES)
                    if body is None:
                        raise HomeAssistantError("the icon list is unexpectedly large")
                    data = await asyncio.get_running_loop().run_in_executor(
                        None, _json, body
                    )
            except (aiohttp.ClientError, TimeoutError) as error:
                raise HomeAssistantError(f"download failed: {error}") from error
            if not isinstance(data, dict) or not isinstance(data.get("data"), list):
                raise HomeAssistantError("unexpected answer from the gallery")
            items = data["data"]
            before = len(packed)
            for icon in items:
                entry = _pack(icon) if isinstance(icon, dict) else None
                if entry is not None and entry[0] not in seen:
                    seen.add(entry[0])
                    packed.append(entry)
            # The gallery may give fewer icons per page than asked for, and
            # its page count is not reliable: go on while pages come back
            # full and bring new icons.
            meta: dict[str, Any] = (
                data["meta"] if isinstance(data.get("meta"), dict) else {}
            )
            if page == 0:  # what a full page holds
                full = int(meta.get("page_size") or 0) or len(items)
            page += 1
            if (
                not items
                or len(packed) == before  # same icons again: no further pages
                or len(items) < full  # a short page is the last one
                or page >= MAX_PAGES
            ):
                break
        if not packed:
            raise HomeAssistantError("the gallery returned no icons")
        return packed

    # Search -------------------------------------------------------------

    def get(self, icon_id: int) -> GalleryIcon | None:
        """An icon by its gallery id."""
        return self._by_id.get(icon_id)

    def search(self, query: str) -> list[GalleryIcon]:
        """Icons whose title has every word of the query, most popular first.

        "#87" or "87" finds the icon with that id. An empty query gives the
        recently used icons, then the most popular ones. Results are kept
        until the list or the recent icons change: going through tens of
        thousands of titles for every entity update stalled Home Assistant.
        """
        query = query.strip()
        # the empty search shows the recent icons: they are part of its key
        key = query or "\x00" + ",".join(map(str, self.recent))
        cached = self._results.get(key)
        if cached is not None:
            self._results.move_to_end(key)
            return cached
        found = self._search(query)
        self._results[key] = found
        while len(self._results) > KEPT_SEARCHES:
            self._results.popitem(last=False)
        return found

    async def async_search(self, query: str) -> list[GalleryIcon]:
        """The same, with a new search run outside Home Assistant's event loop."""
        query = query.strip()
        key = query or "\x00" + ",".join(map(str, self.recent))
        if key not in self._results:
            found = await self.hass.async_add_executor_job(self._search, query)
            self._results[key] = found
            while len(self._results) > KEPT_SEARCHES:
                self._results.popitem(last=False)
        return self.search(query)

    def _search(self, query: str) -> list[GalleryIcon]:
        if not query:
            recent = [i for i in (self._by_id.get(r) for r in self.recent) if i]
            used = {i.id for i in recent}
            return recent + [i for i in self.icons[: PAGE_SIZE * 4] if i.id not in used]
        if match := _ID_QUERY.match(query):
            found = self._by_id.get(int(match.group(1)))
            if found is not None or query.startswith("#"):
                return [found] if found else []
        words = _words(query)
        if not words:
            return []
        return [
            icon
            for icon, title in zip(self.icons, self._titles, strict=True)
            if all(w in title for w in words)
        ]

    # Pictures -----------------------------------------------------------

    async def async_picture(self, icon: GalleryIcon) -> bytes | None:
        """The icon's 8x8 picture (downloaded once while Home Assistant runs)."""
        if icon.id in self._pictures:
            self._pictures.move_to_end(icon.id)
            return self._pictures[icon.id]
        session = async_get_clientsession(self.hass)
        try:
            async with session.get(
                icon.url, timeout=aiohttp.ClientTimeout(total=20)
            ) as response:
                if response.status >= 400:
                    return None
                data = await _read_all(response, MAX_PICTURE_BYTES)
                if data is None:
                    return None
        except (aiohttp.ClientError, TimeoutError) as error:
            LOGGER.debug("Could not load icon %s: %s", icon.id, error)
            return None
        self._pictures[icon.id] = data
        while len(self._pictures) > KEPT_PICTURES:
            self._pictures.popitem(last=False)
        return data

    async def async_pictures(self, icons: list[GalleryIcon]) -> dict[int, bytes]:
        """Several pictures, a few at a time."""
        limit = asyncio.Semaphore(6)

        async def one(icon: GalleryIcon) -> tuple[int, bytes | None]:
            async with limit:
                return icon.id, await self.async_picture(icon)

        results = await asyncio.gather(*(one(i) for i in icons))
        return {icon_id: data for icon_id, data in results if data}

    async def async_mark_used(self, icon_id: int) -> None:
        """Remember an icon as recently used (shown first for an empty search)."""
        self.recent = [icon_id, *(r for r in self.recent if r != icon_id)][
            :RECENT_COUNT
        ]
        await self._recent_store.async_save(self.recent)
        self._notify()


async def _read_all(response: aiohttp.ClientResponse, most: int) -> bytes | None:
    """The whole body (None when larger than ``most``): one read() only
    returns what has arrived so far."""
    body = bytearray()
    async for chunk in response.content.iter_chunked(64 * 1024):
        body.extend(chunk)
        if len(body) > most:
            return None
    return bytes(body)


def _json(body: bytes) -> Any:
    import json  # noqa: PLC0415

    return json.loads(body)


@callback
def icon_library(hass: HomeAssistant) -> IconLibrary:
    """The one icon library of this Home Assistant."""
    library: IconLibrary | None = hass.data.get(DATA_KEY)
    if library is None:
        library = hass.data[DATA_KEY] = IconLibrary(hass)
    return library


def icon_library_allowed(hass: HomeAssistant) -> bool:
    """Whether a LaMetric entry has the icon library switched on."""
    return any(
        entry.options.get(CONF_ICON_LIBRARY)
        for entry in hass.config_entries.async_entries(DOMAIN)
    )
