"""Tests for the Divoom gallery: file formats, listings, picture sources."""

from __future__ import annotations

import asyncio
import io
import struct
from typing import Any
from unittest.mock import MagicMock

import lzallright
import pytest
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from homeassistant.exceptions import ServiceValidationError
from PIL import Image

from custom_components.lametric_local_extended import divoom
from custom_components.lametric_local_extended.sky_gif import decode_frames


def _aes(plain: bytes) -> bytes:
    plain += bytes(-len(plain) % 16)
    encryptor = Cipher(
        algorithms.AES(b"78hrey23y28ogs89"), modes.CBC(b"1234567890123456")
    ).encryptor()
    return encryptor.update(plain) + encryptor.finalize()


def _lzo(data: bytes) -> bytes:
    return bytes(lzallright.LZOCompressor().compress(data))


def _tile(color: tuple[int, int, int]) -> bytes:
    return bytes(color) * 256


def test_format_8_is_one_16x16_picture() -> None:
    frames = divoom.decode(bytes([8]) + _aes(_tile((10, 20, 30))))
    assert len(frames) == 1
    image, _ = frames[0]
    assert image.size == (16, 16)
    assert image.getpixel((5, 5)) == (10, 20, 30)


def test_format_9_is_a_16x16_animation_with_its_speed() -> None:
    body = _tile((255, 0, 0)) + _tile((0, 255, 0)) + _tile((0, 0, 255))
    raw = bytes([9, 3]) + struct.pack(">H", 120) + _aes(body)
    frames = divoom.decode(raw)
    assert [image.getpixel((0, 0)) for image, _ in frames] == [
        (255, 0, 0),
        (0, 255, 0),
        (0, 0, 255),
    ]
    assert {seconds for _, seconds in frames} == {0.12}


def test_format_17_is_a_32x32_still_of_four_tiles() -> None:
    tiles = b"".join(_tile((t * 60, 0, 0)) for t in range(4))
    packed = _lzo(tiles)
    raw = bytes([17]) + struct.pack(">BBI", 2, 2, len(packed)) + _aes(packed)
    ((image, _),) = divoom.decode(raw)
    assert image.size == (32, 32)
    # tiles row by row: top left, top right, bottom left, bottom right
    assert image.getpixel((0, 0)) == (0, 0, 0)
    assert image.getpixel((20, 0)) == (60, 0, 0)
    assert image.getpixel((0, 20)) == (120, 0, 0)
    assert image.getpixel((20, 20)) == (180, 0, 0)


def test_format_18_is_a_32x32_animation_of_lzo_frames() -> None:
    body = b""
    for frame in range(2):
        packed = _lzo(b"".join(_tile((0, frame * 100 + t, 0)) for t in range(4)))
        body += struct.pack(">I", len(packed)) + packed
    raw = bytes([18]) + struct.pack(">BHBB", 2, 80, 2, 2) + _aes(body)
    frames = divoom.decode(raw)
    assert len(frames) == 2
    assert frames[1][0].getpixel((31, 31)) == (0, 103, 0)
    assert frames[0][1] == 0.08


def test_larger_formats_are_refused() -> None:
    with pytest.raises(ValueError, match="format 31"):
        divoom.decode(bytes([31, 0, 0, 0]))
    # format 26 at 128x128 (8 x 8 tiles)
    with pytest.raises(ValueError, match="128x128"):
        divoom.decode(bytes([26]) + struct.pack(">BHBB", 1, 100, 8, 8))


def _palette_frame(palette: list[tuple[int, int, int]], indices: list[int]) -> bytes:
    """A format 26 frame: header, palette, indices packed from the lowest bit."""
    bits = (len(palette) - 1).bit_length()
    value = 0
    for pixel, index in enumerate(indices):
        value |= index << (pixel * bits)
    packed = value.to_bytes((len(indices) * bits + 7) // 8, "little")
    count = len(palette) % 256
    head = bytes([0xAA, 0, 0, 0, 0, 0x0C, count, 0])
    return head + b"".join(bytes(c) for c in palette) + packed


def test_format_26_is_a_64x64_animation_of_palette_frames() -> None:
    palette = [(255, 0, 0), (0, 255, 0), (0, 0, 255)]  # 3 colours: 2 bits
    # pixels in tile order: tile 0 (top left) red, tile 1 green, the rest blue
    indices = [0] * 256 + [1] * 256 + [2] * (4096 - 512)
    frame = _palette_frame(palette, indices)
    solid = bytes([0xAA, 0x0B, 0x00, 0xF4, 0x01, 0x0C, 0x01, 0x00, 9, 8, 7])
    data = (
        bytes([26])
        + struct.pack(">BHBB", 2, 200, 4, 4)
        + struct.pack(">I", len(frame))
        + frame
        + struct.pack(">I", len(solid))
        + solid
    )
    frames = divoom.decode(data)
    assert len(frames) == 2
    first, seconds = frames[0]
    assert first.size == (64, 64) and seconds == 0.2
    assert first.getpixel((0, 0)) == (255, 0, 0)
    assert first.getpixel((16, 0)) == (0, 255, 0)  # tile 1 is right of tile 0
    assert first.getpixel((0, 16)) == (0, 0, 255)
    assert frames[1][0].getpixel((63, 63)) == (9, 8, 7)


def test_format_26_with_256_colours() -> None:
    palette = [(i, 255 - i, i // 2) for i in range(256)]
    indices = [i % 256 for i in range(4096)]
    data = divoom._palette_frame(_palette_frame(palette, indices), 4096)
    assert data[:3] == bytes(palette[0]) and data[3 * 255 : 3 * 256] == bytes(
        palette[255]
    )


def test_animated_png_plays_in_the_gif_effect() -> None:
    frames = [
        (Image.new("RGB", (16, 16), (255, 0, 0)), 0.1),
        (Image.new("RGB", (16, 16), (0, 0, 255)), 0.2),
    ]
    decoded = decode_frames(divoom.animated_png(frames))
    assert len(decoded) == 2
    assert decoded[1][0].convert("RGB").getpixel((3, 3)) == (0, 0, 255)


class _Response:
    def __init__(self, status: int, payload: Any = None, body: bytes = b"") -> None:
        self.status = status
        self._payload = payload
        self.content = MagicMock()

        async def read(_limit: int) -> bytes:
            return body

        self.content.read = read

    async def __aenter__(self) -> _Response:
        return self

    async def __aexit__(self, *_args: object) -> None:
        return None

    async def json(self, content_type: Any = None) -> Any:
        return self._payload


def _hass(tmp_path) -> MagicMock:
    hass = MagicMock()
    hass.data = {}
    hass.config.path = lambda *parts: str(tmp_path.joinpath(*parts))

    async def executor(function, *args):
        return function(*args)

    hass.async_add_executor_job = executor
    # switched on under Configure
    entry = MagicMock()
    entry.options = {"divoom_gallery": True}
    hass.config_entries.async_entries = lambda _domain: [entry]
    return hass


async def test_switched_off_gallery_is_refused(tmp_path) -> None:
    hass = _hass(tmp_path)
    hass.config_entries.async_entries = lambda _domain: []
    gallery = divoom.DivoomGallery(hass)
    with pytest.raises(ServiceValidationError, match="switched off"):
        await gallery.async_find(query="cat")
    with pytest.raises(ServiceValidationError, match="switched off"):
        await gallery.async_picture("divoom:abc")


def test_search_keeps_small_artworks_and_caches(monkeypatch, tmp_path) -> None:
    calls: list[tuple[str, dict[str, Any]]] = []
    listing = {
        "ReturnCode": 0,
        "FileList": [
            {
                "GalleryId": 1,
                "FileId": "group1/a",
                "FileName": "Cat",
                "FileSize": 1,
                "FileType": 1,
                "LikeCnt": 9,
            },
            {
                "GalleryId": 2,
                "FileId": "group1/b",
                "FileName": "Big",
                "FileSize": 16,
                "FileType": 3,
            },
            {
                "GalleryId": 3,
                "FileId": "group1/c",
                "FileName": "Hidden",
                "FileSize": 2,
                "HideFlag": 1,
            },
            {
                "GalleryId": 4,
                "FileId": "group1/d",
                "FileName": "Cat 32",
                "FileSize": 2,
                "FileType": 2,
            },
        ],
    }
    session = MagicMock()

    def post(url: str, json: dict[str, Any], **_kwargs: Any) -> _Response:
        calls.append((url, json))
        return _Response(200, listing)

    session.post = post
    monkeypatch.setattr(divoom, "async_get_clientsession", lambda _hass: session)
    gallery = divoom.DivoomGallery(_hass(tmp_path))

    async def run() -> tuple[list[divoom.DivoomArt], list[divoom.DivoomArt]]:
        first = await gallery.async_find(query="cat")
        again = await gallery.async_find(query="cat", animated=True)
        return first, again

    first, again = asyncio.run(run())
    assert [art.file_id for art in first] == ["group1/a", "group1/d"]
    assert [art.file_id for art in again] == ["group1/a"]
    assert first[0].source == "divoom:group1/a"
    assert len(calls) == 1  # cached
    url, body = calls[0]
    assert url.endswith("/SearchGalleryV3")
    assert body["Keywords"] == "cat" and body["FileSize"] == 7 and body["Version"] == 19


def test_rate_limit_answer_is_explained(monkeypatch, tmp_path) -> None:
    session = MagicMock()
    session.post = lambda *_a, **_k: _Response(200, {"ReturnCode": 12})
    monkeypatch.setattr(divoom, "async_get_clientsession", lambda _hass: session)
    gallery = divoom.DivoomGallery(_hass(tmp_path))
    with pytest.raises(ServiceValidationError, match="30 requests"):
        asyncio.run(gallery.async_find(category="nature"))


def test_picture_is_downloaded_once_and_cached(monkeypatch, tmp_path) -> None:
    gets: list[str] = []
    file = bytes([8]) + _aes(_tile((1, 2, 3)))
    session = MagicMock()

    def get(url: str, **_kwargs: Any) -> _Response:
        gets.append(url)
        return _Response(200, body=file)

    session.get = get
    monkeypatch.setattr(divoom, "async_get_clientsession", lambda _hass: session)
    gallery = divoom.DivoomGallery(_hass(tmp_path))

    async def run() -> bytes:
        await gallery.async_picture("divoom:group1/M00/ab.dat")
        return await gallery.async_picture("divoom:group1/M00/ab.dat")

    png = asyncio.run(run())
    assert gets == ["https://f.divoom-gz.com/group1/M00/ab.dat"]
    assert Image.open(io.BytesIO(png)).convert("RGB").getpixel((0, 0)) == (1, 2, 3)


def test_picture_refuses_odd_file_ids(tmp_path) -> None:
    gallery = divoom.DivoomGallery(_hass(tmp_path))
    with pytest.raises(ServiceValidationError, match="Not a Divoom file id"):
        asyncio.run(gallery.async_picture("divoom:../../secrets.yaml"))


def test_random_pick_skips_artworks_in_other_formats(monkeypatch, tmp_path) -> None:
    listing = {
        "ReturnCode": 0,
        "FileList": [
            {"GalleryId": 1, "FileId": "group1/old", "FileSize": 1, "FileType": 0},
            {"GalleryId": 2, "FileId": "group1/new", "FileSize": 1, "FileType": 0},
        ],
    }
    files = {
        "https://f.divoom-gz.com/group1/old": bytes([13, 0, 0, 0]),
        "https://f.divoom-gz.com/group1/new": bytes([8]) + _aes(_tile((9, 8, 7))),
    }
    session = MagicMock()
    session.post = lambda *_a, **_k: _Response(200, listing)
    session.get = lambda url, **_k: _Response(200, body=files[url])
    monkeypatch.setattr(divoom, "async_get_clientsession", lambda _hass: session)
    monkeypatch.setattr(divoom.random, "shuffle", lambda _items: None)
    gallery = divoom.DivoomGallery(_hass(tmp_path))

    async def run() -> bytes:
        return await gallery.async_picture("divoom:search:cat")

    png = asyncio.run(run())
    assert Image.open(io.BytesIO(png)).convert("RGB").getpixel((0, 0)) == (9, 8, 7)
    assert gallery._bad == {"group1/old"}


def test_broken_lzo_data_is_a_value_error() -> None:
    raw = b"\x00" * 32
    with pytest.raises(ValueError, match="LZO"):
        divoom._lzo(raw, 16 * 16 * 3 * 16)
