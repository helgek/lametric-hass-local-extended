"""Load a picture for the SKY stream: a file, a URL or a LaMetric icon.

Sources (as given in the ``gif`` option):

- ``87`` - an icon of the LaMetric icon gallery (by its id)
- ``https://...`` - downloaded (at most MAX_BYTES)
- ``divoom:<FileId>`` - an artwork of the Divoom gallery (16x16 or 32x32);
  ``divoom:search:cat`` / ``divoom:category:nature`` pick one at random
- ``/local/sprites/heart.gif`` - a file in ``/config/www``
- ``sprites/heart.gif`` or ``/config/sprites/heart.gif`` - a file under the
  configuration folder (or another folder allowed in ``allowlist_external_dirs``)
"""

from __future__ import annotations

from pathlib import Path

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .divoom import SOURCE_PREFIX, divoom_gallery
from .icon_library import _read_all, icon_library, icon_library_allowed

MAX_BYTES = 4 * 1024 * 1024


def is_picture_file(source: str) -> bool:
    """Whether ``source`` names a file (no icon id, gallery picture or URL)."""
    return not (
        source.isdigit() or source.startswith((SOURCE_PREFIX, "http://", "https://"))
    )


async def async_load_picture(hass: HomeAssistant, source: str) -> bytes:
    """The bytes of the picture ``source`` names."""
    source = source.strip()
    if source.isdigit():
        return await _async_icon(hass, int(source))
    if source.startswith(SOURCE_PREFIX):
        return await divoom_gallery(hass).async_picture(source)
    if source.startswith(("http://", "https://")):
        return await _async_download(hass, source)
    return await hass.async_add_executor_job(_read_file, hass, source)


async def _async_icon(hass: HomeAssistant, icon_id: int) -> bytes:
    if not icon_library_allowed(hass):
        raise ServiceValidationError(
            "The LaMetric icon gallery is switched off; switch on 'Search the "
            "LaMetric icon gallery' under Configure of the integration"
        )
    library = icon_library(hass)
    await library.async_ensure_loaded()
    icon = library.get(icon_id) if library.ready else None
    if icon is None:
        raise ServiceValidationError(
            f"Icon {icon_id} is not in the icon library (switch on "
            "'Search the LaMetric icon gallery' under Configure)"
        )
    picture = await library.async_picture(icon)
    if picture is None:
        raise ServiceValidationError(f"Icon {icon_id} could not be loaded")
    return picture


async def _async_download(hass: HomeAssistant, url: str) -> bytes:
    session = async_get_clientsession(hass)
    try:
        async with session.get(
            url, timeout=aiohttp.ClientTimeout(total=30)
        ) as response:
            if response.status >= 400:
                raise ServiceValidationError(
                    f"The picture could not be downloaded ({response.status}): {url}"
                )
            data = await _read_all(response, MAX_BYTES)
    except (aiohttp.ClientError, TimeoutError) as error:
        raise ServiceValidationError(
            f"The picture could not be downloaded: {error}"
        ) from error
    if data is None:
        raise ServiceValidationError(f"The picture is larger than 4 MB: {url}")
    return data


def _read_file(hass: HomeAssistant, source: str) -> bytes:
    """Read a picture file (blocking; in the executor)."""
    if source.startswith("/local/"):
        path = Path(hass.config.path("www", source.removeprefix("/local/")))
    elif source.startswith("/"):
        path = Path(source)
    else:
        path = Path(hass.config.path(source))
    path = path.resolve()
    config = Path(hass.config.path()).resolve()
    if not (path.is_relative_to(config) or hass.config.is_allowed_path(str(path))):
        raise ServiceValidationError(
            f"{path} is outside the configuration folder (add its folder to "
            "allowlist_external_dirs)"
        )
    if not path.is_file():
        raise ServiceValidationError(f"No picture file at {path}")
    if path.stat().st_size > MAX_BYTES:
        raise ServiceValidationError(f"The picture is larger than 4 MB: {path}")
    return path.read_bytes()
