"""Pixel art from the Divoom online gallery, without a Divoom account.

The gallery of the Divoom app (Pixoo and other displays) is open for reading:
listings and searches answer without a token, and every artwork file can be
downloaded by its ``FileId``. Endpoints, filters and file formats follow the
documentation of servoom (https://github.com/fabkury/servoom, Apache 2.0),
whose decoders build on apixoo (https://github.com/redphx/apixoo, MIT).

Decoded sizes: 16x16 and 32x32 (formats 8, 9, 17, 18) and 64x64 (format
26: a palette per frame, its pixels bit-packed) - one artwork pixel is one
LED cell of the SKY. Larger artworks are left out of the searches.

The service allows about 30 requests a minute; searches are cached for a
while and downloaded artworks are kept on disk.
"""

from __future__ import annotations

import asyncio
import io
import random
import re
import time
from dataclasses import dataclass
from pathlib import Path
from struct import unpack
from typing import Any

import aiohttp
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from PIL import Image

from .const import CONF_DIVOOM_GALLERY, DOMAIN, LOGGER

API_URL = "https://appin.divoom-gz.com"
FILE_URL = "https://f.divoom-gz.com"
USER_AGENT = "Aurabox/3.1.10 (iPad; iOS 14.8; Scale/2.00)"
SOURCE_PREFIX = "divoom:"

# FileSize bits of the gallery filter
SIZES = {16: 1, 32: 2, 64: 4}
ALL_SIZES = tuple(SIZES)
# Classify ids of the gallery tabs (servoom CLOUD_API.md)
CATEGORIES = {
    "new": 0,
    "default": 1,
    "character": 3,
    "emoji": 4,
    "daily": 5,
    "nature": 6,
    "icon": 7,
    "pattern": 8,
    "season": 17,
    "recommend": 18,
}

SEARCH_CACHE_SECONDS = 15 * 60
MIN_REQUEST_INTERVAL = 2.1  # the service answers 30 requests a minute
MAX_FILE_BYTES = 1024 * 1024
MAX_TRIES = 5  # random pick: artworks tried before giving up
CACHE_FOLDER = ".storage/lametric_local_extended_divoom"

_AES_KEY = b"78hrey23y28ogs89"
_AES_IV = b"1234567890123456"
_TILE = 16


@dataclass(frozen=True)
class DivoomArt:
    """One artwork of the gallery."""

    gallery_id: int
    file_id: str
    name: str
    size: int
    animated: bool
    likes: int

    @property
    def source(self) -> str:
        """The value for the ``gif`` option."""
        return f"{SOURCE_PREFIX}{self.file_id}"

    def as_dict(self) -> dict[str, Any]:
        """For service responses."""
        return {
            "gallery_id": self.gallery_id,
            "file_id": self.file_id,
            "name": self.name,
            "size": self.size,
            "animated": self.animated,
            "likes": self.likes,
            "gif": self.source,
        }


def _art(item: dict[str, Any]) -> DivoomArt | None:
    """An artwork record of a listing, if it is one we can show."""
    file_id = item.get("FileId")
    size_bits = item.get("FileSize")
    if not isinstance(file_id, str) or not file_id or item.get("HideFlag"):
        return None
    size = next((s for s, bit in SIZES.items() if size_bits == bit), None)
    if size is None:
        return None
    return DivoomArt(
        gallery_id=int(item.get("GalleryId") or 0),
        file_id=file_id,
        name=str(item.get("FileName") or "").strip(),
        size=size,
        animated=item.get("FileType") in (1, 3),
        likes=int(item.get("LikeCnt") or 0),
    )


class DivoomGallery:
    """Searches and downloads, shared by all entries (rate limit, caches)."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Prepare the gallery client."""
        self.hass = hass
        self._lock = asyncio.Lock()
        self._last_request = 0.0
        self._searches: dict[tuple[Any, ...], tuple[float, list[DivoomArt]]] = {}
        self._bad: set[str] = set()  # artworks in a format not decoded here

    async def _async_post(self, command: str, body: dict[str, Any]) -> dict[str, Any]:
        session = async_get_clientsession(self.hass)
        async with self._lock:
            wait = self._last_request + MIN_REQUEST_INTERVAL - time.monotonic()
            if wait > 0:
                await asyncio.sleep(wait)
            self._last_request = time.monotonic()
            try:
                async with session.post(
                    f"{API_URL}/{command}",
                    json=body,
                    headers={"User-Agent": USER_AGENT},
                    timeout=aiohttp.ClientTimeout(total=20),
                ) as response:
                    if response.status == 429:
                        raise ServiceValidationError(
                            "The Divoom gallery allows about 30 requests a minute; "
                            "try again in a minute"
                        )
                    if response.status >= 400:
                        raise ServiceValidationError(
                            f"The Divoom gallery answered {response.status}"
                        )
                    data = await response.json(content_type=None)
            except (aiohttp.ClientError, TimeoutError, ValueError) as error:
                raise ServiceValidationError(
                    f"The Divoom gallery cannot be reached: {error}"
                ) from error
        if not isinstance(data, dict):
            raise ServiceValidationError("The Divoom gallery sent no listing")
        if data.get("ReturnCode") == 12:
            raise ServiceValidationError(
                "The Divoom gallery allows about 30 requests a minute; "
                "try again in a minute"
            )
        return data

    async def async_find(
        self,
        *,
        query: str | None = None,
        category: str | None = None,
        sizes: tuple[int, ...] = ALL_SIZES,
        animated: bool | None = None,
        popular: bool = True,
        limit: int = 30,
    ) -> list[DivoomArt]:
        """Artworks for a search word or a gallery category."""
        _check_allowed(self.hass)
        if bool(query) == bool(category):
            raise ServiceValidationError("Give either query or category")
        size_mask = sum(SIZES[size] for size in sizes)
        key = (query, category, size_mask, popular)
        cached = self._searches.get(key)
        if cached is not None and time.monotonic() - cached[0] < SEARCH_CACHE_SECONDS:
            arts = cached[1]
        else:
            body: dict[str, Any] = {
                "Classify": 0,
                "FileSize": size_mask,
                "FileType": 5,
                "FileSort": 1 if popular else 0,
                "Version": 19,
                "RefreshIndex": 0,
                "StartNum": 1,
            }
            if query:
                body |= {"Keywords": query, "KeywordsEn": query, "EndNum": 100}
                data = await self._async_post("SearchGalleryV3", body)
            else:
                classify = _category_id(str(category))
                body |= {"Classify": classify, "EndNum": 30}
                data = await self._async_post("GetCategoryFileListV2", body)
            items = data.get("FileList") or []
            arts = [art for item in items if (art := _art(item)) is not None]
            self._searches[key] = (time.monotonic(), arts)
        if animated is not None:
            arts = [art for art in arts if art.animated == animated]
        return arts[:limit]

    async def async_picture(self, source: str) -> bytes:
        """The picture for ``divoom:<FileId>`` or ``divoom:search/category``.

        ``divoom:search:cat`` and ``divoom:category:nature`` pick one artwork
        at random; the picture is returned as an animated PNG.
        """
        _check_allowed(self.hass)
        spec = source.removeprefix(SOURCE_PREFIX).strip()
        kind, _, value = spec.partition(":")
        if kind in ("search", "category") and value:
            arts = await self.async_find(
                query=value if kind == "search" else None,
                category=value if kind == "category" else None,
            )
            candidates = [art.file_id for art in arts if art.file_id not in self._bad]
            random.shuffle(candidates)
            if not candidates:
                raise ServiceValidationError(f"No Divoom artwork found for {value}")
            # some artworks use formats not decoded here: try a few others
            last: ServiceValidationError | None = None
            for file_id in candidates[:MAX_TRIES]:
                try:
                    return await self._async_png(file_id)
                except ServiceValidationError as error:
                    last = error
            assert last is not None
            raise last
        return await self._async_png(spec)

    async def _async_png(self, file_id: str) -> bytes:
        if not re.fullmatch(r"[A-Za-z0-9/_.\-]+", file_id) or ".." in file_id:
            raise ServiceValidationError(f"Not a Divoom file id: {file_id}")
        data = await self._async_file(file_id)
        try:
            # decoding (64x64: pure Python) stays off the event loop
            return await self.hass.async_add_executor_job(_png_of, data)
        except ValueError as error:
            self._bad.add(file_id)
            raise ServiceValidationError(
                f"Divoom artwork {file_id}: {error}"
            ) from error

    async def _async_file(self, file_id: str) -> bytes:
        path = Path(self.hass.config.path(CACHE_FOLDER, file_id.replace("/", "_")))
        cached = await self.hass.async_add_executor_job(_read, path)
        if cached is not None:
            return cached
        session = async_get_clientsession(self.hass)
        try:
            async with session.get(
                f"{FILE_URL}/{file_id}",
                headers={"User-Agent": USER_AGENT},
                timeout=aiohttp.ClientTimeout(total=30),
            ) as response:
                if response.status >= 400:
                    raise ServiceValidationError(
                        f"Divoom artwork {file_id} not found ({response.status})"
                    )
                data = await response.content.read(MAX_FILE_BYTES + 1)
        except (aiohttp.ClientError, TimeoutError) as error:
            raise ServiceValidationError(
                f"Divoom artwork {file_id} could not be downloaded: {error}"
            ) from error
        if len(data) > MAX_FILE_BYTES:
            raise ServiceValidationError(f"Divoom artwork {file_id} is too large")
        await self.hass.async_add_executor_job(_write, path, data)
        return data


def divoom_allowed(hass: HomeAssistant) -> bool:
    """Whether a LaMetric entry has the Divoom gallery switched on."""
    return any(
        entry.options.get(CONF_DIVOOM_GALLERY)
        for entry in hass.config_entries.async_entries(DOMAIN)
    )


def _check_allowed(hass: HomeAssistant) -> None:
    if not divoom_allowed(hass):
        raise ServiceValidationError(
            "The Divoom gallery is switched off; switch on 'Search the Divoom "
            "gallery' under Configure of the integration"
        )


def divoom_gallery(hass: HomeAssistant) -> DivoomGallery:
    """The shared gallery client."""
    key = "lametric_local_extended_divoom"
    gallery = hass.data.get(key)
    if gallery is None:
        gallery = hass.data[key] = DivoomGallery(hass)
    return gallery


def _category_id(category: str) -> int:
    name = category.strip().lower()
    if name.isdigit():
        return int(name)
    if name not in CATEGORIES:
        raise ServiceValidationError(
            f"Unknown Divoom category {category}; known: {', '.join(CATEGORIES)}"
        )
    return CATEGORIES[name]


def _read(path: Path) -> bytes | None:
    try:
        return path.read_bytes()
    except OSError:
        return None


def _write(path: Path, data: bytes) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    except OSError as error:
        LOGGER.debug("Divoom artwork not cached at %s: %s", path, error)


# --- file formats ------------------------------------------------------------


def _decrypt(data: bytes) -> bytes:
    usable = len(data) - len(data) % 16
    decryptor = Cipher(algorithms.AES(_AES_KEY), modes.CBC(_AES_IV)).decryptor()
    return decryptor.update(data[:usable]) + decryptor.finalize()


def _lzo(data: bytes, size: int) -> bytes:
    import lzallright  # noqa: PLC0415 - only for 32x32 artworks

    try:
        return bytes(lzallright.LZOCompressor().decompress(data, size))
    except Exception as error:  # LZOError is no ValueError
        raise ValueError(f"LZO data cannot be unpacked ({error})") from error


def _png_of(data: bytes) -> bytes:
    """An artwork file as animated PNG (blocking)."""
    return animated_png(decode(data))


def _tiles(raw: bytes, rows: int, columns: int) -> Image.Image:
    """A frame stored as 16x16 tiles (row by row) as one picture."""
    width, height = columns * _TILE, rows * _TILE
    tile_bytes = _TILE * _TILE * 3
    if len(raw) < rows * columns * tile_bytes:
        raise ValueError("frame data too short")
    image = Image.new("RGB", (width, height))
    for index in range(rows * columns):
        tile = Image.frombytes(
            "RGB", (_TILE, _TILE), raw[index * tile_bytes : (index + 1) * tile_bytes]
        )
        image.paste(tile, (index % columns * _TILE, index // columns * _TILE))
    return image


def decode(data: bytes) -> list[tuple[Image.Image, float]]:
    """Frames (picture, seconds) of a Divoom artwork file."""
    if not data:
        raise ValueError("empty file")
    kind, body = data[0], data[1:]
    if kind == 8:  # 16x16 still
        return [(_tiles(_decrypt(body), 1, 1), 1.0)]
    if kind == 9:  # 16x16 animation: [?][speed BE16] + AES(frames)
        if len(body) < 3:
            raise ValueError("header too short")
        speed = unpack(">H", body[1:3])[0]
        raw = _decrypt(body[3:])
        count = len(raw) // (_TILE * _TILE * 3)
        if not count:
            raise ValueError("no frames")
        frame = _TILE * _TILE * 3
        return [
            (_tiles(raw[i * frame : (i + 1) * frame], 1, 1), _seconds(speed))
            for i in range(count)
        ]
    if kind == 17:  # 32x32 still: [rows][columns][length BE32] + AES(LZO)
        if len(body) < 6:
            raise ValueError("header too short")
        rows, columns, length = unpack(">BBI", body[:6])
        raw = _decrypt(body[6:])
        size = rows * columns * _TILE * _TILE * 3
        return [(_tiles(_lzo(raw[:length], size), rows, columns), 1.0)]
    if kind == 18:  # animation: [frames][speed BE16][rows][columns] + AES(...)
        if len(body) < 5:
            raise ValueError("header too short")
        count, speed, rows, columns = unpack(">BHBB", body[:5])
        raw = _decrypt(body[5:])
        size = rows * columns * _TILE * _TILE * 3
        frames: list[tuple[Image.Image, float]] = []
        position = 0
        for _ in range(count):
            (length,) = unpack(">I", raw[position : position + 4])
            position += 4
            frames.append(
                (
                    _tiles(
                        _lzo(raw[position : position + length], size), rows, columns
                    ),
                    _seconds(speed),
                )
            )
            position += length
        if not frames:
            raise ValueError("no frames")
        return frames
    if kind == 26:  # 64x64: [frames][speed BE16][rows][columns], per frame
        # [length BE32] + a palette frame (not encrypted)
        if len(body) < 5:
            raise ValueError("header too short")
        count, speed, rows, columns = unpack(">BHBB", body[:5])
        if (rows, columns) != (4, 4):
            raise ValueError(
                f"format 26 at {columns * 16}x{rows * 16} is not supported"
            )
        frames = []
        position = 5
        for _ in range(count):
            if position + 4 > len(body):
                break
            (length,) = unpack(">I", body[position : position + 4])
            position += 4
            chunk = body[position : position + length]
            if len(chunk) < length:
                break
            position += length
            frames.append(
                (_tiles(_palette_frame(chunk, 64 * 64), 4, 4), _seconds(speed))
            )
        if not frames:
            raise ValueError("no frames")
        return frames
    raise ValueError(f"format {kind} is not supported (16x16 to 64x64 only)")


def _palette_frame(data: bytes, pixels: int) -> bytes:
    """One frame of format 26 (encoding 0x0C) as RGB, in 16x16 tiles.

    ``[AA][len 2][?][?][0C][colours][?]`` + palette (RGB, ``colours`` entries,
    0 = 256) + the pixels' palette indices, bit-packed from the lowest bit,
    with as many bits as the palette needs. After servoom's decoder.
    """
    if len(data) == 11 and data[:8] == bytes(
        [0xAA, 0x0B, 0x00, 0xF4, 0x01, 0x0C, 0x01, 0x00]
    ):  # one colour
        return bytes(data[8:11]) * pixels
    if len(data) < 8 or data[5] != 0x0C:
        raise ValueError("unknown frame encoding")
    colours = data[6] or 256
    bits = (colours - 1).bit_length()  # 1 colour: 0 bits
    start = 8 + colours * 3
    palette = data[8:start]
    out = bytearray(pixels * 3)
    if bits == 0:
        return bytes(palette[:3]) * pixels if len(palette) >= 3 else bytes(out)
    value = int.from_bytes(data[start:], "little")
    mask = (1 << bits) - 1
    for pixel in range(pixels):
        index = (value >> (pixel * bits)) & mask
        colour = palette[index * 3 : index * 3 + 3]
        if len(colour) == 3:
            out[pixel * 3 : pixel * 3 + 3] = colour
    return bytes(out)


def _seconds(speed: int) -> float:
    return max(0.02, speed / 1000) if speed else 0.1


def animated_png(frames: list[tuple[Image.Image, float]]) -> bytes:
    """Frames as an (animated) PNG, lossless."""
    buffer = io.BytesIO()
    first, *rest = [image for image, _ in frames]
    first.save(
        buffer,
        "PNG",
        save_all=bool(rest),
        append_images=rest,
        duration=[round(seconds * 1000) for _, seconds in frames],
        loop=0,
    )
    return buffer.getvalue()
