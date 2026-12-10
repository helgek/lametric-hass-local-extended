"""Icon library entities of the Clock and GIFs apps / effects.

Search the LaMetric icon gallery, see the matches in a grid, pick one and
use it for the clock face or add it to the GIFs:

Named "Clock face icon library: …" / "GIFs icon library: …":

- **search** (text): words of the title, or "#87" for an id; empty shows
  the recently used icons, then the most popular ones.
- **page** / **icons per page** (numbers): 24 matches per page at first.
- **results** (picture): the page's icons, labelled "#87 Smile".
- **choice** (dropdown): the page's icons by the same labels.
- **use** / **add** (button): use for the clock face / add to the GIFs.
- **icons** / **matches** (sensors): how many icons the gallery has and the
  search finds; pages, loading and recently used icons in the details.

They start disabled; enabling the search enables the others with it.
effect_entities imports this module only when building entities, so it can
use effect_entities' base class.
"""

from __future__ import annotations

import base64
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from homeassistant.components.button import ButtonEntity
from homeassistant.components.image import ImageEntity
from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.components.select import SelectEntity
from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.components.text import TextEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util import dt as dt_util

from .const import CONF_ICON_LIBRARY_APPS, DOMAIN
from .effect_entities import LaMetricEffectEntity, pixel_art_svg
from .effect_metadata import KIND_CLOCK_ICON, MAX_GIFS, EffectField
from .gifs import InvalidGifError, image_data_uri
from .icon_library import (
    MAX_PAGE_SIZE,
    MIN_PAGE_SIZE,
    PAGE_SIZE,
    REFRESH_SECONDS,
    SEARCH_SUFFIX,
    GalleryIcon,
    IconLibrary,
    icon_library,
)

if TYPE_CHECKING:
    from .app_settings import SkyAppSettingsCoordinator
    from .coordinator import LaMetricCoordinator
    from .effect_entities import EffectPlace


@dataclass
class IconSearchState:
    """What one app's / effect's icon search shows."""

    query: str = ""
    page: int = 1
    per_page: int = PAGE_SIZE
    choice: int | None = None  # gallery id
    listeners: list[Callable[[], None]] = field(default_factory=list)

    @callback
    def notify(self) -> None:
        """Tell the search's entities."""
        for update in list(self.listeners):
            update()


def search_state(coordinator: SkyAppSettingsCoordinator, ref: str) -> IconSearchState:
    """The icon search of one app / effect (kept across reloads)."""
    state: IconSearchState = coordinator.icon_searches.setdefault(
        ref, IconSearchState()
    )
    return state


def icon_library_name(field_: EffectField) -> str:
    """ "Clock face icon library", "GIFs icon library"."""
    if field_.label.endswith(" icon"):
        return f"{field_.label} library"
    return f"{field_.label} icon library"


def build_icon_library_entities(
    hass: HomeAssistant,
    coordinator: SkyAppSettingsCoordinator,
    parent: LaMetricCoordinator,
    ref: str,
    name: str,
    field_: EffectField,
    area: EffectPlace,
    platform: str,
) -> list[Entity]:
    """The icon search entity of one platform for a Clock or GIFs field.

    All start disabled; the followers start like the search (enabling the
    search later enables them with it, see effect_entities).
    """
    base = icon_library_name(field_)
    use_label = "use" if field_.kind == KIND_CLOCK_ICON else "add"
    kinds: dict[str, list[tuple[type[_IconEntity], str, str]]] = {
        "text": [(EffectIconSearch, SEARCH_SUFFIX, f"{base}: search")],
        "number": [
            (EffectIconPage, "-icon_page", f"{base}: page"),
            (EffectIconPerPage, "-icon_per_page", f"{base}: icons per page"),
        ],
        "image": [(EffectIconResults, "-icon_results", f"{base}: results")],
        "select": [(EffectIconChoice, "-icon_choice", f"{base}: choice")],
        "button": [(EffectIconUse, "-icon_use", f"{base}: {use_label}")],
        "sensor": [
            (
                EffectIconStats,
                "-icon_stats",
                f"{base}: statistics",
            ),
            (EffectIconMatches, "-icon_matches", f"{base}: matches"),
        ],
    }
    registry = er.async_get(hass)
    entities: list[Entity] = []
    for cls, suffix, label in kinds.get(platform, []):
        args = (coordinator, parent, ref, name, field_)
        kwargs: dict[str, Any] = {"area": area, "suffix": suffix, "name": label}
        entity: _IconEntity = (
            EffectIconResults(hass, *args, **kwargs)
            if cls is EffectIconResults
            else cls(*args, **kwargs)
        )
        search_uid = str(entity.unique_id).removesuffix(suffix) + SEARCH_SUFFIX
        entity_id = registry.async_get_entity_id("text", DOMAIN, search_uid)
        stored = registry.async_get(entity_id) if entity_id else None
        # switched on with the app's Show icon library switch: all enabled
        wanted = ref in (
            coordinator.config_entry.options.get(CONF_ICON_LIBRARY_APPS) or []
            if coordinator.config_entry is not None
            else []
        )
        entity.enable_by_default(
            wanted
            if stored is None
            else platform != "text" and stored.disabled_by is None
        )
        entities.append(entity)
    return entities


class _IconEntity(LaMetricEffectEntity):
    """Base: the search state of this app / effect and the library."""

    _attr_entity_category = None

    @property
    def _search(self) -> IconSearchState:
        return search_state(self.coordinator, self._ref)

    @property
    def _library(self) -> IconLibrary:
        return icon_library(self.hass)

    async def async_added_to_hass(self) -> None:
        """Follow the search and the library."""
        await super().async_added_to_hass()
        update = self._icon_update
        listeners = self._search.listeners
        listeners.append(update)
        self.async_on_remove(lambda: listeners.remove(update))
        self.async_on_remove(self._library.async_add_listener(update))

    @callback
    def _icon_update(self) -> None:
        self.async_write_ha_state()

    @property
    def available(self) -> bool:
        """While the app / effect exists and its icon setting applies (e.g.
        the Clock's face icon only with a face that shows an icon)."""
        settings = self._settings
        return (
            self._device_online
            and settings is not None
            and self._field.available_in(settings)
        )

    def _matches(self) -> list[GalleryIcon]:
        return self._library.search(self._search.query)

    def _pages(self) -> int:
        return max(1, -(-len(self._matches()) // self._search.per_page))

    def _page(self) -> list[GalleryIcon]:
        page = min(self._search.page, self._pages())
        size = self._search.per_page
        return self._matches()[(page - 1) * size : page * size]

    def _numbered(self, icon: GalleryIcon) -> str:
        """The icon's label with its number in the matches ("12. #87 Smile")."""
        page = self._page()
        offset = (min(self._search.page, self._pages()) - 1) * self._search.per_page
        for index, shown in enumerate(page):
            if shown.id == icon.id:
                return f"{offset + index + 1}. {icon.label}"
        for index, match in enumerate(self._matches()):
            if match.id == icon.id:
                return f"{index + 1}. {icon.label}"
        return icon.label

    def _chosen(self) -> GalleryIcon | None:
        choice = self._search.choice
        return self._library.get(choice) if choice is not None else None


class EffectIconSearch(_IconEntity, TextEntity, RestoreEntity):
    """Words of the icon's title, or "#87"; empty: recently used."""

    _attr_icon = "mdi:magnify"
    _attr_native_max = 100

    async def async_added_to_hass(self) -> None:
        """Restore the search and load the gallery list."""
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if (
            last is not None
            and last.state not in ("unknown", "unavailable")
            and not self._search.query
        ):
            self._search.query = last.state
        self.hass.async_create_background_task(
            self._library.async_ensure_loaded(), "lametric icon gallery"
        )

    @property
    def native_value(self) -> str:
        """The search."""
        return self._search.query

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """How many icons match, and the gallery's state."""
        library = self._library
        return {
            "matches": len(self._matches()) if library.ready else None,
            "gallery_icons": len(library.icons) if library.ready else None,
            "gallery_loaded": dt_util.utc_from_timestamp(library.loaded_at)
            if library.loaded_at
            else None,
            "gallery_error": library.error,
            "how_to": 'Words of the title, "#87" for an id; empty shows the icons '
            "used last, then the most popular",
        }

    async def async_set_value(self, value: str) -> None:
        """Search (from the first page, its first icon chosen)."""
        await self._library.async_ensure_loaded()
        await self._library.async_search(value)  # searched outside the loop
        state = self._search
        state.query = value.strip()
        state.page = 1
        page = self._page()
        state.choice = page[0].id if page else None
        state.notify()


class EffectIconPage(_IconEntity, NumberEntity):
    """Page of the matches (24 icons each)."""

    _attr_icon = "mdi:book-open-page-variant"
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 1
    _attr_native_step = 1

    @property
    def native_max_value(self) -> float:
        """As many pages as the matches need."""
        return float(self._pages())

    @property
    def native_value(self) -> float:
        """Page shown."""
        return float(min(self._search.page, self._pages()))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Pages and matches."""
        return {"pages": self._pages(), "matches": len(self._matches())}

    async def async_set_native_value(self, value: float) -> None:
        """Show another page (its first icon chosen)."""
        state = self._search
        state.page = max(1, min(int(value), self._pages()))
        page = self._page()
        state.choice = page[0].id if page else None
        state.notify()


class EffectIconPerPage(_IconEntity, NumberEntity, RestoreEntity):
    """How many icons a result page shows (6 to 96)."""

    _attr_icon = "mdi:view-grid-plus"
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = MIN_PAGE_SIZE
    _attr_native_max_value = MAX_PAGE_SIZE
    _attr_native_step = MIN_PAGE_SIZE

    async def async_added_to_hass(self) -> None:
        """Restore the size chosen before the restart."""
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        try:
            restored = int(float(last.state)) if last is not None else None
        except ValueError:
            restored = None
        if restored and MIN_PAGE_SIZE <= restored <= MAX_PAGE_SIZE:
            self._search.per_page = restored
            self._search.notify()

    @property
    def native_value(self) -> float:
        """Icons per page."""
        return float(self._search.per_page)

    async def async_set_native_value(self, value: float) -> None:
        """Show more or fewer icons per page (keeps the chosen icon in view)."""
        state = self._search
        size = max(MIN_PAGE_SIZE, min(int(value), MAX_PAGE_SIZE))
        state.per_page = size
        matches = self._matches()
        chosen = next((n for n, i in enumerate(matches) if i.id == state.choice), None)
        state.page = 1 if chosen is None else chosen // size + 1
        state.notify()


class EffectIconResults(_IconEntity, ImageEntity):
    """The page's icons in a grid, labelled "#87 Smile"; the chosen framed."""

    _attr_icon = "mdi:image-search"
    _attr_content_type = "image/svg+xml"
    _shown: Any = None

    def __init__(self, hass: HomeAssistant, *args: Any, **kwargs: Any) -> None:
        """Bind to the search."""
        LaMetricEffectEntity.__init__(self, *args, **kwargs)
        ImageEntity.__init__(self, hass)

    @callback
    def _icon_update(self) -> None:
        shown = (
            tuple(i.id for i in self._page()),
            self._search.choice,
            self._library.ready,
        )
        if shown != self._shown:
            self._shown = shown
            self._attr_image_last_updated = dt_util.utcnow()
        self.async_write_ha_state()

    async def async_added_to_hass(self) -> None:
        """Draw the first page."""
        await super().async_added_to_hass()
        self._icon_update()

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """The icons shown."""
        return {"icons": [self._numbered(i) for i in self._page()]}

    async def async_image(self) -> bytes | None:
        """The page's icons (animated ones move), as an SVG grid."""
        page = self._page()
        pictures = await self._library.async_pictures(page)
        images = []
        for icon in page:
            data = pictures.get(icon.id)
            if not data:
                continue
            kind = "gif" if data[:3] == b"GIF" else "png"
            encoded = base64.b64encode(data).decode()
            images.append((self._numbered(icon), f"data:image/{kind};base64,{encoded}"))
        chosen = self._chosen()
        svg = pixel_art_svg(
            images,
            labels=True,
            selected=self._numbered(chosen) if chosen else None,
            per_row=6 if len(images) <= 36 else 8,
            label_max=20,
        )
        return None if svg is None else svg.encode()


class EffectIconChoice(_IconEntity, SelectEntity):
    """The page's icons by their labels ("#87 Smile")."""

    _attr_icon = "mdi:image-check"

    @property
    def options(self) -> list[str]:
        """The icons of the page shown (and the chosen one)."""
        labels = [self._numbered(i) for i in self._page()]
        chosen = self._chosen()
        if chosen is not None and self._numbered(chosen) not in labels:
            labels.insert(0, self._numbered(chosen))
        return labels or [NO_ICONS]

    @property
    def current_option(self) -> str | None:
        """The chosen icon."""
        chosen = self._chosen()
        return self._numbered(chosen) if chosen else None

    async def async_select_option(self, option: str) -> None:
        """Choose an icon of the page."""
        chosen = self._chosen()
        if chosen is not None and self._numbered(chosen) == option:
            return
        icon = next((i for i in self._page() if self._numbered(i) == option), None)
        if icon is None:
            raise ServiceValidationError(f"{option} is not on this page")
        self._search.choice = icon.id
        self._search.notify()


class EffectIconUse(_IconEntity, ButtonEntity):
    """Use the chosen icon for the clock face, or add it to the GIFs."""

    _attr_icon = "mdi:image-plus"

    @property
    def available(self) -> bool:
        """Once an icon is chosen."""
        return super().available and self._chosen() is not None

    async def async_press(self) -> None:
        """Write the chosen icon as the LaMetric app does (with its id)."""
        icon = self._chosen()
        if icon is None:
            raise ServiceValidationError("Choose an icon first")
        await async_use_gallery_icon(self, icon)


class EffectIconStats(_IconEntity, SensorEntity):
    """How many icons the gallery has; the search's figures as details."""

    _attr_icon = "mdi:counter"
    _attr_native_unit_of_measurement = "icons"
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> int | None:
        """Icons in the gallery (once its list is loaded)."""
        library = self._library
        return len(library.icons) if library.ready else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Search, matches, pages, loading and recently used icons."""
        library = self._library
        state = self._search
        loaded = library.loaded_at
        return {
            "search": state.query or None,
            "matches": len(self._matches()) if library.ready else None,
            "pages": self._pages() if library.ready else None,
            "page": min(state.page, self._pages()) if library.ready else None,
            "icons_per_page": state.per_page,
            "list_loaded": dt_util.utc_from_timestamp(loaded) if loaded else None,
            "next_refresh": dt_util.utc_from_timestamp(loaded + REFRESH_SECONDS)
            if loaded
            else None,
            "download_error": library.error,
            "recently_used": [
                icon.label for r in library.recent if (icon := library.get(r))
            ],
        }


class EffectIconMatches(_IconEntity, SensorEntity):
    """How many icons the current search finds."""

    _attr_icon = "mdi:image-search-outline"
    _attr_native_unit_of_measurement = "icons"

    @property
    def native_value(self) -> int | None:
        """Matches of the search (once the gallery's list is loaded)."""
        return len(self._matches()) if self._library.ready else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """The search and its pages."""
        state = self._search
        return {
            "search": state.query or None,
            "pages": self._pages(),
            "icons_per_page": state.per_page,
        }


NO_ICONS = "No icons"


async def async_gallery_picture(library: IconLibrary, icon: GalleryIcon) -> str:
    """The icon's picture as the data URI the SKY stores."""
    data = await library.async_picture(icon)
    if data is None:
        raise HomeAssistantError(f"Could not download icon #{icon.id}")
    try:
        return image_data_uri(data)
    except InvalidGifError as error:
        raise HomeAssistantError(f"Icon #{icon.id}: {error}") from error


async def async_use_gallery_icon(
    entity: Any, icon: GalleryIcon, name: str | None = None
) -> None:
    """Clock face icon: use it; GIFs: add it. Written with the gallery id,
    as the LaMetric app does, so the SKY shows it at once."""
    library = icon_library(entity.hass)
    uri = await async_gallery_picture(library, icon)
    entry = {"name": name or icon.title or f"#{icon.id}", "icon": uri, "id": icon.id}
    if entity._field.kind == KIND_CLOCK_ICON:
        await entity._async_set({entity._field.key: entry})
    else:
        await entity.coordinator.async_request_refresh()
        value = entity._value()
        gifs = (
            [g for g in value if isinstance(g, dict)] if isinstance(value, list) else []
        )
        if len(gifs) >= MAX_GIFS:
            raise ServiceValidationError(f"The SKY holds at most {MAX_GIFS} GIFs")
        await entity._async_set({entity._field.key: [*gifs, entry]})
    await library.async_mark_used(icon.id)


async def async_gallery_icon(hass: HomeAssistant, icon_id: int) -> GalleryIcon:
    """A gallery icon by id (loads the list when needed)."""
    library = icon_library(hass)
    await library.async_ensure_loaded()
    icon = library.get(icon_id)
    if icon is None:
        if not library.ready:
            raise HomeAssistantError(
                f"The icon gallery is not available: {library.error or 'not loaded'}"
            )
        raise ServiceValidationError(f"The gallery has no icon #{icon_id}")
    return icon
