"""Picture library of the SKY Effects device: search, preview, show, import.

The GIFs and Clock apps can search the LaMetric icon gallery (8x8 only) and
import a folder of 8x8 GIF/PNG files. The SKY Effects' ``gif`` effect is not
limited to 8x8, so its library searches three sources and keeps any picture
it can play:

- **LaMetric icons**: the icon gallery (words, or "#87")
- **Divoom gallery**: 16x16 / 32x32 / 64x64 pixel art (size chosen) of the
  Divoom app, no account (words; "category:nature"; empty: the recommended
  artworks)
- **Folder**: the picture folder (file names), any GIF, PNG / APNG, WebP,
  JPEG or BMP up to 4 MB, also sprite sheets

Entities ("Picture library: …", on the SKY Effects device):

- **source** (select), **search** (text), **page** (number)
- **results** (picture): the page in a grid, animated where the picture is
- **choice** (select): the page's pictures by label
- **show on SKY** (button): play the chosen picture with the Pixel art
  template (or in the running picture effect)
- **save to folder** (button): import the chosen picture into the folder,
  where it stays available without the internet (Divoom artworks are saved
  as animated PNG)
- **folder** (text): the picture folder, ``/config/www/lametric_sky/sky_effects``
  at first (any folder Home Assistant may read)
- **matches** (sensor): how many pictures the search finds; errors and the
  last import in the details
"""

from __future__ import annotations

import asyncio
import base64
import io
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, BinaryIO

from homeassistant.components.button import ButtonEntity
from homeassistant.components.image import ImageEntity
from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.components.select import SelectEntity
from homeassistant.components.sensor import SensorEntity
from homeassistant.components.text import TextEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util import dt as dt_util
from homeassistant.util import slugify
from PIL import Image, ImageSequence

from .const import LOGGER
from .divoom import DivoomArt, divoom_allowed, divoom_gallery
from .effect_entities import pixel_art_svg
from .icon_library import icon_library, icon_library_allowed
from .picture_source import MAX_BYTES, async_load_picture
from .stream_device import StreamEntity, stream_settings
from .stream_templates import TEMPLATES

SOURCE_ICONS = "LaMetric icons"
SOURCE_DIVOOM = "Divoom gallery"
SOURCE_FOLDER = "Folder"
SOURCES = (SOURCE_DIVOOM, SOURCE_ICONS, SOURCE_FOLDER)

# Divoom artwork sizes to search ("Any size": all three)
SIZE_ANY = "Any size"
SIZE_CHOICES = {SIZE_ANY: (16, 32, 64), "16×16": (16,), "32×32": (32,), "64×64": (64,)}

PICTURE_SUFFIXES = (".gif", ".png", ".apng", ".webp", ".jpg", ".jpeg", ".bmp")
PER_PAGE = 24
THUMB_SIDE = 64  # larger pictures are shown as a still of this size
THUMB_RAW_BYTES = 48 * 1024  # smaller files are shown as they are (animated)
DIVOOM_RESULTS = 100
PIXEL_ART_TEMPLATE = "Pixel art"
NO_PICTURES = "No pictures"


def enabled_sources(hass: HomeAssistant) -> list[str]:
    """The sources switched on under Configure (the folder always)."""
    sources = []
    if divoom_allowed(hass):
        sources.append(SOURCE_DIVOOM)
    if icon_library_allowed(hass):
        sources.append(SOURCE_ICONS)
    return [*sources, SOURCE_FOLDER]


def current_source(hass: HomeAssistant, state: PictureSearch) -> str:
    """The chosen source, or the first one switched on."""
    sources = enabled_sources(hass)
    return state.source if state.source in sources else sources[0]


def default_picture_folder(hass: HomeAssistant) -> str:
    """<config>/www/lametric_sky/sky_effects."""
    return str(Path(hass.config.path("www", "lametric_sky", "sky_effects")))


@dataclass(frozen=True)
class LibraryPicture:
    """One match: how it is shown and what the ``gif`` option gets."""

    key: str  # unique within the source
    label: str
    source: str  # value for the gif option
    fits: bool = False  # drawn for exactly this panel arrangement


@dataclass
class PictureSearch:
    """What the picture library shows (one per SKY)."""

    folder: str
    source: str = SOURCE_DIVOOM
    size: str = SIZE_ANY  # Divoom: artwork size searched
    query: str = ""
    page: int = 1
    choice: str | None = None  # LibraryPicture.key
    matches: list[LibraryPicture] = field(default_factory=list)
    searching: bool = False
    searched: bool = False  # a search ran since Home Assistant started
    error: str | None = None
    last_saved: str | None = None
    thumbs: dict[str, str] = field(default_factory=dict)  # key -> data URI
    grid: Any = None  # the SKY's triangle grid (sACN matrix), when known
    fit_cache: dict[tuple[str, float, int], bool] = field(default_factory=dict)
    queries: dict[str, str] = field(default_factory=dict)  # last words per source
    loading_done: int = 0  # previews of the page loaded so far
    loading_total: int = 0  # previews of the page being loaded (0: none)
    loading_task: Any = None
    loading_key: Any = None
    listeners: list[Callable[[], None]] = field(default_factory=list)

    @callback
    def notify(self) -> None:
        """Tell the library's entities."""
        for update in list(self.listeners):
            update()

    def pages(self) -> int:
        """Pages of the matches."""
        return max(1, -(-len(self.matches) // PER_PAGE))

    def shown(self) -> list[LibraryPicture]:
        """The page's pictures."""
        page = min(self.page, self.pages())
        return self.matches[(page - 1) * PER_PAGE : page * PER_PAGE]

    def chosen(self) -> LibraryPicture | None:
        """The chosen picture."""
        return next((m for m in self.matches if m.key == self.choice), None)

    def numbered(self, picture: LibraryPicture) -> str:
        """The picture's label with its number in the results ("12. …")."""
        number = next(
            (n for n, m in enumerate(self.matches, 1) if m.key == picture.key), 0
        )
        return f"{number}. {picture.label}" if number else picture.label


def picture_search(hass: HomeAssistant, coordinator: Any) -> PictureSearch:
    """The picture library state of a SKY (kept while Home Assistant runs)."""
    state: PictureSearch | None = getattr(coordinator, "picture_search", None)
    if state is None:
        saved = stream_settings(coordinator)
        source = str(saved.get("picture_source") or "")
        state = PictureSearch(
            folder=str(saved.get("picture_folder") or default_picture_folder(hass)),
            source=source if source in SOURCES else SOURCE_DIVOOM,
        )
        size = str(saved.get("picture_size") or "")
        state.size = size if size in SIZE_CHOICES else SIZE_ANY
        coordinator.picture_search = state
    layout = getattr(coordinator, "sky_layout", None)
    if layout is not None and layout.triangle != state.grid:
        # other panels (or first known): mark the folder's pictures again
        state.grid = layout.triangle
        if state.source == SOURCE_FOLDER:
            state.searched = False
    return state


# ---------------------------------------------------------------------------
# searching


def _divoom_picture(art: DivoomArt) -> LibraryPicture:
    kind = "animated" if art.animated else "still"
    name = art.name or art.file_id.rsplit("/", 1)[-1]
    return LibraryPicture(
        key=art.file_id,
        label=f"{name} ({art.size}×{art.size}, {kind})"[:60],
        source=art.source,
    )


FIT_MARK = "✓ "
FIT_CAPTION = {
    "en": "✓ = drawn for exactly this panel arrangement (1:1 on the LEDs)",
    "de": "✓ = genau für diese Panel-Anordnung gezeichnet (1:1 auf den LEDs)",
}
MIN_FIT_SHARE = 0.95  # lit pixels on panels for a picture to count as made for them


def panel_mask(grid: Any) -> Image.Image | None:
    """The LEDs of the sACN matrix (the triangle grid's size), 255 = LED."""
    from .sky_pixels import PanelGeometry  # noqa: PLC0415

    if grid is None or not getattr(grid, "panels", None):
        return None
    geometry = PanelGeometry(grid, grid.width, grid.height, seams_right=True)
    return geometry.coverage.point(lambda value: 255 if value else 0)


def fits_panels(file: Path | BinaryIO, mask: Image.Image) -> bool:
    """Whether a picture was drawn for exactly these panels (blocking).

    It must have the matrix size, and in a few of its frames nearly all lit
    pixels must lie on LEDs.
    """
    try:
        with Image.open(file) as picture:
            if picture.size != mask.size:
                return False
            frames = max(1, getattr(picture, "n_frames", 1))
            on = lit = 0
            for index in sorted({0, frames // 3, 2 * frames // 3, frames - 1}):
                picture.seek(index)
                grey = picture.convert("L").point(lambda v: 255 if v > 10 else 0)
                lit += grey.histogram()[255]
                inside = Image.composite(grey, Image.new("L", grey.size), mask)
                on += inside.histogram()[255]
    except OSError, ValueError, EOFError:
        return False
    return lit > 0 and on / lit >= MIN_FIT_SHARE


def ensure_folder(folder: str) -> None:
    """Create the picture folder (blocking)."""
    Path(folder).mkdir(parents=True, exist_ok=True)


def scan_pictures(
    folder: str,
    query: str,
    grid: Any = None,
    cache: dict[tuple[str, float, int], bool] | None = None,
) -> list[LibraryPicture]:
    """Picture files of the folder whose name has every word (blocking).

    Pictures drawn for exactly these panels (``grid``) are marked "✓" and
    listed first.
    """
    path = Path(folder)
    if not path.is_dir():
        return []
    words = query.lower().split()
    mask = panel_mask(grid)
    fingerprint = hash(mask.tobytes()) if mask is not None else 0
    cache = {} if cache is None else cache
    found = []
    for file in sorted(path.iterdir(), key=lambda f: f.name.lower()):
        if (
            not file.is_file()
            or file.name.startswith(".")
            or file.suffix.lower() not in PICTURE_SUFFIXES
        ):
            continue
        if not all(word in file.name.lower() for word in words):
            continue
        fits = False
        if mask is not None:
            stat = file.stat()
            key = (f"{file}|{fingerprint}", stat.st_mtime, stat.st_size)
            if key not in cache:
                cache[key] = fits_panels(file, mask)
            fits = cache[key]
        label = f"{FIT_MARK}{file.name}" if fits else file.name
        found.append(
            LibraryPicture(key=file.name, label=label, source=str(file), fits=fits)
        )
    found.sort(key=lambda picture: not picture.fits)  # stable: names stay sorted
    return found


async def async_run_search(
    hass: HomeAssistant, state: PictureSearch, query: str
) -> None:
    """Search the chosen source; the first match is chosen."""
    state.source = current_source(hass, state)
    state.query = query.strip()
    state.queries[state.source] = state.query
    state.page = 1
    state.error = None
    state.searched = True
    state.searching = True
    state.notify()
    try:
        if state.source == SOURCE_FOLDER:
            if not hass.config.is_allowed_path(state.folder):
                raise ServiceValidationError(
                    f"Home Assistant may not read {state.folder}"
                )
            state.matches = await hass.async_add_executor_job(
                scan_pictures, state.folder, state.query, state.grid, state.fit_cache
            )
        elif state.source == SOURCE_ICONS:
            library = icon_library(hass)
            await library.async_ensure_loaded()
            if not library.ready:
                raise ServiceValidationError(
                    f"The LaMetric icon gallery is not available: "
                    f"{library.error or 'not loaded'}"
                )
            icons = await library.async_search(state.query)
            state.matches = [
                LibraryPicture(key=str(i.id), label=i.label[:60], source=str(i.id))
                for i in icons
            ]
        else:
            query = state.query
            category = None
            if query.lower().startswith("category:"):
                category, query = query.split(":", 1)[1].strip(), ""
            elif not query:
                category = "recommend"
            arts = await divoom_gallery(hass).async_find(
                query=query or None,
                category=category,
                sizes=SIZE_CHOICES.get(state.size, SIZE_CHOICES[SIZE_ANY]),
                limit=DIVOOM_RESULTS,
            )
            state.matches = [_divoom_picture(art) for art in arts]
    except (HomeAssistantError, OSError) as error:
        state.matches = []
        state.error = str(error)
        raise
    finally:
        state.searching = False
        first = state.shown()
        state.choice = first[0].key if first else None
        state.notify()
    start_thumbnails(hass, state)


async def async_refresh_folder(hass: HomeAssistant, state: PictureSearch) -> None:
    """Look at the folder again (new or removed files); page and choice stay."""
    if (
        state.source != SOURCE_FOLDER
        or state.searching
        or not state.searched
        or not hass.config.is_allowed_path(state.folder)
    ):
        return
    state.searching = True
    try:
        matches = await hass.async_add_executor_job(
            scan_pictures, state.folder, state.query, state.grid, state.fit_cache
        )
    except OSError as error:
        LOGGER.debug("Picture folder not read: %s", error)
        return
    finally:
        state.searching = False
    if matches == state.matches:
        return
    state.matches = matches
    state.page = min(state.page, state.pages())
    if state.chosen() is None:
        first = state.shown()
        state.choice = first[0].key if first else None
    state.notify()
    start_thumbnails(hass, state)


# ---------------------------------------------------------------------------
# pictures


def thumbnail_uri(data: bytes) -> str:
    """A data URI to show a picture in the results (blocking).

    Small GIF / PNG files are shown as they are (animations play); larger
    or other pictures as a still of at most THUMB_SIDE pixels.
    """
    head = data[:12]
    if len(data) <= THUMB_RAW_BYTES and (head[:3] == b"GIF" or head[:4] == b"\x89PNG"):
        kind = "gif" if head[:3] == b"GIF" else "png"
        return f"data:image/{kind};base64,{base64.b64encode(data).decode()}"
    with Image.open(io.BytesIO(data)) as picture:
        frame = next(ImageSequence.Iterator(picture)).convert("RGBA")
    if max(frame.size) > THUMB_SIDE:
        frame.thumbnail((THUMB_SIDE, THUMB_SIDE), Image.Resampling.NEAREST)
    out = io.BytesIO()
    frame.save(out, "PNG")
    return f"data:image/png;base64,{base64.b64encode(out.getvalue()).decode()}"


async def async_picture_bytes(hass: HomeAssistant, picture: LibraryPicture) -> bytes:
    """The picture's file (Divoom: animated PNG; icons: GIF / PNG)."""
    return await async_load_picture(hass, picture.source)


async def async_thumbnails(
    hass: HomeAssistant, state: PictureSearch, pictures: list[LibraryPicture]
) -> None:
    """Load the thumbnails still missing (a few at a time), counting progress."""
    limit = asyncio.Semaphore(6)
    missing = [p for p in pictures if f"{state.source}:{p.key}" not in state.thumbs]
    state.loading_done, state.loading_total = 0, len(missing)
    if missing:
        state.notify()

    async def one(picture: LibraryPicture) -> None:
        key = f"{state.source}:{picture.key}"
        async with limit:
            try:
                data = await async_picture_bytes(hass, picture)
                state.thumbs[key] = await hass.async_add_executor_job(
                    thumbnail_uri, data
                )
            except Exception as error:  # noqa: BLE001 - one bad picture only
                LOGGER.debug("No thumbnail for %s: %s", picture.label, error)
                state.thumbs[key] = ""
        state.loading_done += 1
        state.notify()

    try:
        await asyncio.gather(*(one(p) for p in missing))
    finally:
        state.loading_done = state.loading_total = 0
        if missing:
            state.notify()
    # keep the cache small
    if len(state.thumbs) > 400:
        for key in list(state.thumbs)[:200]:
            state.thumbs.pop(key, None)


def start_thumbnails(hass: HomeAssistant, state: PictureSearch) -> Any:
    """Load the page's previews in the background (one task per page)."""
    page = state.shown()
    key = (state.source, tuple(p.key for p in page))
    task = state.loading_task
    if task is not None and not task.done() and state.loading_key == key:
        return task
    state.loading_key = key
    state.loading_task = hass.async_create_background_task(
        async_thumbnails(hass, state, page), "lametric picture previews"
    )
    return state.loading_task


def _suffix(data: bytes) -> str:
    if data[:3] == b"GIF":
        return ".gif"
    if data[:4] == b"\x89PNG":
        return ".png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    if data[:2] == b"\xff\xd8":
        return ".jpg"
    if data[:2] == b"BM":
        return ".bmp"
    raise ValueError("not a picture Home Assistant can keep")


def save_picture(folder: str, name: str, data: bytes) -> str:
    """Write a picture into the folder (blocking); its file name."""
    path = Path(folder)
    path.mkdir(parents=True, exist_ok=True)
    stem = slugify(name) or "picture"
    file = path / f"{stem}{_suffix(data)}"
    if file.exists() and file.read_bytes() != data:
        number = 2
        while (candidate := path / f"{stem}_{number}{file.suffix}").exists():
            number += 1
        file = candidate
    file.write_bytes(data)
    return file.name


# ---------------------------------------------------------------------------
# entities


class _LibraryEntity(StreamEntity):
    """Base: the SKY's picture library."""

    _attr_entity_category: EntityCategory | None = None

    @property
    def _state(self) -> PictureSearch:
        return picture_search(self.hass, self.coordinator)

    async def async_added_to_hass(self) -> None:
        """Follow the library."""
        await super().async_added_to_hass()
        listeners = self._state.listeners
        update = self._library_update
        listeners.append(update)
        self.async_on_remove(lambda: listeners.remove(update))

    @callback
    def _library_update(self) -> None:
        self.async_write_ha_state()


class PictureSourceSelect(_LibraryEntity, SelectEntity):
    """Where the library searches."""

    _key = "picture_source"
    _attr_icon = "mdi:image-multiple"

    @property
    def options(self) -> list[str]:
        """The sources switched on under Configure, and the folder."""
        return enabled_sources(self.hass)

    @property
    def current_option(self) -> str:
        """The source."""
        return current_source(self.hass, self._state)

    async def async_select_option(self, option: str) -> None:
        """Search another source with the words last used there.

        Each source keeps its own search ("sakura" in the Divoom gallery does
        not filter the folder's file names).
        """
        if option not in enabled_sources(self.hass):
            raise ServiceValidationError(f"Unknown source {option}")
        state = self._state
        state.queries[state.source] = state.query
        state.source = option
        stream_settings(self.coordinator)["picture_source"] = option
        self.coordinator.save_stream_custom()
        await async_run_search(self.hass, state, state.queries.get(option, ""))


class PictureSizeSelect(_LibraryEntity, SelectEntity):
    """Divoom gallery: which artwork size is searched."""

    _key = "picture_size"
    _attr_icon = "mdi:resize"
    _attr_options = list(SIZE_CHOICES)

    @property
    def available(self) -> bool:
        """For the Divoom gallery."""
        return super().available and (
            current_source(self.hass, self._state) == SOURCE_DIVOOM
        )

    @property
    def current_option(self) -> str:
        """The size searched."""
        return self._state.size

    async def async_select_option(self, option: str) -> None:
        """Search again with this size."""
        if option not in SIZE_CHOICES:
            raise ServiceValidationError(f"Unknown size {option}")
        state = self._state
        state.size = option
        stream_settings(self.coordinator)["picture_size"] = option
        self.coordinator.save_stream_custom()
        await async_run_search(self.hass, state, state.query)


class PictureSearchText(_LibraryEntity, TextEntity, RestoreEntity):
    """Words to search; Divoom also "category:nature"."""

    _key = "picture_search"
    _attr_icon = "mdi:magnify"
    _attr_native_max = 100

    async def async_added_to_hass(self) -> None:
        """Restore the words (the search runs when something is changed)."""
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        state = self._state
        if (
            last is not None
            and last.state not in ("unknown", "unavailable")
            and not state.query
        ):
            state.query = last.state

    @property
    def native_value(self) -> str:
        """The words."""
        return self._state.query

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """How to search."""
        return {
            "how_to": "LaMetric icons: words or #87 · Divoom gallery: words, "
            "category:<new, default, character, emoji, daily, nature, icon, "
            "pattern, season, recommend>, empty = recommended · Folder: part "
            "of the file name, empty = all"
        }

    async def async_set_value(self, value: str) -> None:
        """Search."""
        await async_run_search(self.hass, self._state, value)


class PicturePageNumber(_LibraryEntity, NumberEntity):
    """Page of the matches (24 each)."""

    _key = "picture_page"
    _attr_icon = "mdi:book-open-page-variant"
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 1
    _attr_native_step = 1

    @property
    def native_max_value(self) -> float:
        """As many pages as the matches need."""
        return float(self._state.pages())

    @property
    def native_value(self) -> float:
        """Page shown."""
        return float(min(self._state.page, self._state.pages()))

    async def async_set_native_value(self, value: float) -> None:
        """Show another page (its first picture chosen)."""
        state = self._state
        state.page = max(1, min(int(value), state.pages()))
        first = state.shown()
        state.choice = first[0].key if first else None
        state.notify()
        start_thumbnails(self.hass, state)


RESULTS_WAIT_SECONDS = 6
# a grey tile for previews still loading
LOADING_URI = (
    "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAAAAAA6fptVAAAACklEQVR4"
    "nGNoAAAAggCBd81ytgAAAABJRU5ErkJggg=="
)


class PictureResultsImage(_LibraryEntity, ImageEntity):
    """The page's pictures in a grid; the chosen one framed."""

    _key = "picture_results"
    _attr_icon = "mdi:image-search"
    _attr_content_type = "image/svg+xml"

    def __init__(self, hass: HomeAssistant, coordinator: Any) -> None:
        """An image entity on the SKY Effects device."""
        StreamEntity.__init__(self, hass, coordinator)
        ImageEntity.__init__(self, hass)
        self._shown: Any = None

    @callback
    def _library_update(self) -> None:
        state = self._state
        page = state.shown()
        loaded = sum(f"{state.source}:{p.key}" in state.thumbs for p in page)
        # drawn again while previews arrive (every 6) and when all are there
        progress = loaded if loaded == len(page) else loaded // 6
        shown = (state.source, tuple(p.key for p in page), state.choice, progress)
        if shown != self._shown:
            self._shown = shown
            self._attr_image_last_updated = dt_util.utcnow()
        self.async_write_ha_state()

    async def async_added_to_hass(self) -> None:
        """Draw the first page."""
        await super().async_added_to_hass()
        self._library_update()

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """The pictures shown."""
        state = self._state
        return {"pictures": [state.numbered(p) for p in state.shown()]}

    async def async_image(self) -> bytes | None:
        """The page's pictures (animated ones move), as an SVG grid."""
        state = self._state
        if not state.searching and (
            not state.searched or current_source(self.hass, state) != state.source
        ):
            # first look after a restart, or the source was switched off
            try:
                await async_run_search(self.hass, state, state.query)
            except (HomeAssistantError, OSError) as error:
                LOGGER.debug("Picture library search failed: %s", error)
        page = state.shown()
        # Home Assistant gives a picture 10 s: wait a little, then show what
        # is there (the picture is drawn again as the rest arrives)
        task = start_thumbnails(self.hass, state)
        if isinstance(task, asyncio.Future):
            await asyncio.wait({task}, timeout=RESULTS_WAIT_SECONDS)
        images = []
        for p in page:
            uri = state.thumbs.get(f"{state.source}:{p.key}")
            if uri is None:
                images.append((f"… {state.numbered(p)}", LOADING_URI))
            elif uri:
                images.append((state.numbered(p), uri))
        chosen = state.chosen()
        marked = any(p.fits for p in page)
        svg = pixel_art_svg(
            images,
            labels=True,
            selected=state.numbered(chosen) if chosen else None,
            per_row=6,
            label_max=20,
            caption=(
                FIT_CAPTION.get(self.hass.config.language[:2], FIT_CAPTION["en"])
                if marked
                else None
            ),
        )
        return None if svg is None else svg.encode()


class PictureTemplateImage(_LibraryEntity, ImageEntity):
    """The LEDs of the sACN matrix as a picture of its exact size.

    White = LED, black = none: the template to draw animations for exactly
    this panel arrangement (open the picture and save it; 1 pixel = 1
    matrix pixel, 1 LED cell = 2 x 2 pixels).
    """

    _key = "picture_template"
    _attr_icon = "mdi:grid"
    _attr_content_type = "image/png"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, hass: HomeAssistant, coordinator: Any) -> None:
        """An image entity on the SKY Effects device."""
        StreamEntity.__init__(self, hass, coordinator)
        ImageEntity.__init__(self, hass)
        self._grid: Any = None

    @callback
    def _library_update(self) -> None:
        grid = self._state.grid
        if grid != self._grid:
            self._grid = grid
            self._attr_image_last_updated = dt_util.utcnow()
        self.async_write_ha_state()

    async def async_added_to_hass(self) -> None:
        """Draw it once the layout is known."""
        await super().async_added_to_hass()
        self._library_update()

    def _handle_coordinator_update(self) -> None:
        picture_search(self.hass, self.coordinator)  # takes a new layout
        super()._handle_coordinator_update()
        self._library_update()

    @property
    def available(self) -> bool:
        """Once the layout is known."""
        return super().available and self._state.grid is not None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Size and how to use it."""
        grid = self._state.grid
        if grid is None:
            return {}
        return {
            "width": grid.width,
            "height": grid.height,
            "how_to": "Draw animations of exactly this size (white = LEDs); "
            "they are shown 1:1 by sACN and marked ✓ in the picture library",
        }

    async def async_image(self) -> bytes | None:
        """The mask as PNG of the matrix size."""
        grid = self._state.grid

        def draw() -> bytes | None:
            mask = panel_mask(grid)
            if mask is None:
                return None
            out = io.BytesIO()
            mask.save(out, "PNG")
            return out.getvalue()

        return await self.hass.async_add_executor_job(draw)


class PictureChoiceSelect(_LibraryEntity, SelectEntity):
    """The page's pictures by label."""

    _key = "picture_choice"
    _attr_icon = "mdi:image-check"

    @property
    def options(self) -> list[str]:
        """The pictures of the page shown (and the chosen one)."""
        state = self._state
        labels = [state.numbered(p) for p in state.shown()]
        chosen = state.chosen()
        if chosen is not None and state.numbered(chosen) not in labels:
            labels.insert(0, state.numbered(chosen))
        return labels or [NO_PICTURES]

    @property
    def current_option(self) -> str | None:
        """The chosen picture."""
        chosen = self._state.chosen()
        return self._state.numbered(chosen) if chosen else NO_PICTURES

    async def async_select_option(self, option: str) -> None:
        """Choose a picture of the page."""
        state = self._state
        picture = next((p for p in state.shown() if state.numbered(p) == option), None)
        if picture is None:
            if option == NO_PICTURES:
                return
            raise ServiceValidationError(f"{option} is not on this page")
        state.choice = picture.key
        state.notify()


class PictureShowButton(_LibraryEntity, ButtonEntity):
    """Play the chosen picture on the SKY."""

    _key = "picture_show"
    _attr_icon = "mdi:play-box-outline"

    @property
    def available(self) -> bool:
        """Once a picture is chosen."""
        return super().available and self._state.chosen() is not None

    async def async_press(self) -> None:
        """In the running picture effect, else with the Pixel art template."""
        picture = self._state.chosen()
        if picture is None:
            raise ServiceValidationError("Choose a picture first")
        await async_show_picture(self.hass, self.coordinator, picture.source)
        if self._state.source == SOURCE_ICONS:
            await icon_library(self.hass).async_mark_used(int(picture.key))


async def async_show_picture(
    hass: HomeAssistant, coordinator: Any, source: str
) -> None:
    """Show a picture source with the running picture effect or Pixel art."""
    light = coordinator.stream_light
    if light is None:
        raise HomeAssistantError("The SKY's light is not ready yet")
    renderer = getattr(light, "active_renderer", None)
    effect = getattr(renderer, "effect", None)
    template = coordinator.stream_template
    if (
        coordinator.effect_active
        and "gif" in getattr(effect, "OPTIONS", ())
        and template in TEMPLATES
    ):
        await light._async_update_effect(gif=source)  # noqa: SLF001
    else:
        template = PIXEL_ART_TEMPLATE
        await light.async_start_template(template, overrides={"gif": source})
    coordinator.stream_custom.setdefault(template, {})["gif"] = source
    coordinator.save_stream_custom()


class PictureSaveButton(_LibraryEntity, ButtonEntity):
    """Import the chosen picture into the folder."""

    _key = "picture_save"
    _attr_icon = "mdi:folder-download"

    @property
    def available(self) -> bool:
        """Not for pictures that are in the folder already (greyed out)."""
        return (
            super().available
            and current_source(self.hass, self._state) != SOURCE_FOLDER
            and self._state.chosen() is not None
        )

    async def async_press(self) -> None:
        """Download (or decode) and write it as a file."""
        state = self._state
        picture = state.chosen()
        if picture is None:
            raise ServiceValidationError("Choose a picture first")
        if state.source == SOURCE_FOLDER:
            raise ServiceValidationError("The picture is in the folder already")
        if not self.hass.config.is_allowed_path(state.folder):
            raise ServiceValidationError(
                f"Home Assistant may not write to {state.folder}; use a folder "
                "below /config or add it to allowlist_external_dirs"
            )
        data = await async_picture_bytes(self.hass, picture)
        if len(data) > MAX_BYTES:
            raise ServiceValidationError("The picture is larger than 4 MB")
        name = re.sub(r"\s*\(.*\)$", "", picture.label).lstrip("#")
        prefix = "divoom" if state.source == SOURCE_DIVOOM else "lametric"
        file = await self.hass.async_add_executor_job(
            save_picture, state.folder, f"{prefix} {name} {picture.key[-6:]}", data
        )
        state.last_saved = f"{dt_util.now():%Y-%m-%d %H:%M} {file}"
        state.notify()


class PictureFolderText(_LibraryEntity, TextEntity):
    """The picture folder (source "Folder" and where pictures are saved)."""

    _key = "picture_folder"
    _attr_icon = "mdi:folder-image"
    _attr_native_max = 255

    async def async_added_to_hass(self) -> None:
        """Create the folder, so files can be copied into it."""
        await super().async_added_to_hass()
        await _async_create_folder(self.hass, self._state.folder)

    @property
    def native_value(self) -> str:
        """Absolute folder path."""
        return self._state.folder

    async def async_set_value(self, value: str) -> None:
        """Use another folder (empty = the default folder)."""
        folder = value.strip().rstrip("/") or default_picture_folder(self.hass)
        if not folder.startswith("/"):
            raise ServiceValidationError("Use an absolute path, e.g. /config/www/sky")
        if not self.hass.config.is_allowed_path(folder):
            raise ServiceValidationError(
                f"Home Assistant may not read {folder}; use a folder below "
                "/config or add it to allowlist_external_dirs"
            )
        state = self._state
        state.folder = folder
        await _async_create_folder(self.hass, folder)
        stream_settings(self.coordinator)["picture_folder"] = folder
        self.coordinator.save_stream_custom()
        if state.source == SOURCE_FOLDER:
            await async_run_search(self.hass, state, state.query)
        else:
            state.notify()


async def _async_create_folder(hass: HomeAssistant, folder: str) -> None:
    """Create the picture folder if Home Assistant may write there."""
    if not hass.config.is_allowed_path(folder):
        return
    try:
        await hass.async_add_executor_job(ensure_folder, folder)
    except OSError as error:
        LOGGER.warning("Picture folder %s not created: %s", folder, error)


class PictureMatchesSensor(_LibraryEntity, SensorEntity):
    """How many pictures the search finds."""

    _key = "picture_matches"
    _attr_icon = "mdi:image-search-outline"
    _attr_native_unit_of_measurement = "pictures"

    _refreshing = False

    def _handle_coordinator_update(self) -> None:
        """With every poll: look for pictures copied into the folder."""
        super()._handle_coordinator_update()
        if not self._refreshing and self.hass is not None:
            self._refreshing = True
            self.hass.async_create_background_task(
                self._async_refresh(), "lametric picture folder"
            )

    async def _async_refresh(self) -> None:
        try:
            await async_refresh_folder(self.hass, self._state)
        finally:
            self._refreshing = False

    @property
    def native_value(self) -> int:
        """Matches."""
        return len(self._state.matches)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Search, pages, errors and the last import."""
        state = self._state
        chosen = state.chosen()
        return {
            "source": state.source,
            "size": state.size if state.source == SOURCE_DIVOOM else None,
            "search": state.query or None,
            "pages": state.pages(),
            "searching": state.searching,
            "chosen": chosen.label if chosen else None,
            "gif": chosen.source if chosen else None,
            "error": state.error,
            "last_saved": state.last_saved,
            "folder": state.folder,
            "file_types": ", ".join(PICTURE_SUFFIXES),
            "made_for_these_panels": [m.label for m in state.matches if m.fits],
            "how_to": "✓ = drawn for exactly this panel arrangement (sACN matrix "
            "size, content on the LEDs); listed first",
        }


STATUS_TEXT = {
    "en": {
        "searching": "Searching {source} …",
        "loading": "Loading previews {done} / {total}",
        "error": "Error: {error}",
        "ready": "Ready · {count} pictures",
        "empty": "No pictures",
    },
    "de": {
        "searching": "Suche in {source} …",
        "loading": "Lade Vorschaubilder {done} / {total}",
        "error": "Fehler: {error}",
        "ready": "Fertig · {count} Bilder",
        "empty": "Keine Bilder",
    },
}


class PictureStatusSensor(_LibraryEntity, SensorEntity):
    """What the library is doing: searching, loading previews (with
    progress), ready or an error."""

    _key = "picture_status"
    _attr_icon = "mdi:progress-download"

    @property
    def native_value(self) -> str:
        """The library's state, in Home Assistant's language."""
        texts = STATUS_TEXT.get(self.hass.config.language[:2], STATUS_TEXT["en"])
        state = self._state
        if state.searching:
            return texts["searching"].format(source=state.source)
        if state.loading_total:
            return texts["loading"].format(
                done=state.loading_done, total=state.loading_total
            )
        if state.error:
            return texts["error"].format(error=state.error)[:250]
        if not state.matches:
            return texts["empty"]
        return texts["ready"].format(count=len(state.matches))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Progress as numbers."""
        state = self._state
        total = state.loading_total
        return {
            "searching": state.searching,
            "previews_loaded": state.loading_done if total else None,
            "previews_total": total or None,
            "progress": round(100 * state.loading_done / total) if total else None,
        }


def picture_library_entities(
    hass: HomeAssistant, coordinator: Any, platform: str
) -> list[Any]:
    """The library's entities of one platform."""
    kinds: dict[str, list[type[_LibraryEntity]]] = {
        "select": [PictureSourceSelect, PictureSizeSelect, PictureChoiceSelect],
        "text": [PictureSearchText, PictureFolderText],
        "number": [PicturePageNumber],
        "image": [PictureResultsImage, PictureTemplateImage],
        "button": [PictureShowButton, PictureSaveButton],
        "sensor": [PictureMatchesSensor, PictureStatusSensor],
    }
    return [cls(hass, coordinator) for cls in kinds.get(platform, [])]
