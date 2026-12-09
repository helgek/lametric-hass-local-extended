"""sACN (E1.31) output to a SKY in sACN matrix mode.

With sACN on and the mode "Matrix" the SKY shows a pixel matrix (e.g.
110 x 74 on the triangle grid: every LED cell its own pixels) fed by DMX
universes. The configuration (``matrix_mapping`` of ``/api/v1/dmx``) gives the
matrix size, the order of the pixels (rows or columns) and the pixel groups:
runs of RGB channels placed at an address of a universe.

This module builds the E1.31 data packets (ANSI E1.31-2018), lays a frame out
on the universes and sends it by UDP unicast to the SKY, resending the last
frame every second so the SKY does not drop the input.
"""

from __future__ import annotations

import asyncio
import contextlib
import ctypes
import socket
import struct
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from PIL import Image, ImageDraw

from .const import LOGGER
from .sky_layout import Grid, Point

SACN_PORT = 5568
UNIVERSE_SLOTS = 512
KEEPALIVE_SECONDS = 1.0  # E1.31 drops a source after 2.5 s without data
SOURCE_NAME = "Home Assistant LaMetric"
_ACN_ID = b"ASC-E1.17\x00\x00\x00"
_OPTION_TERMINATED = 0x40

TEST_PATTERNS = ("panels", "white", "checker", "gradient", "off")

PANEL_COLORS: tuple[tuple[int, int, int], ...] = (
    (255, 99, 71),
    (255, 165, 0),
    (255, 215, 0),
    (154, 205, 50),
    (60, 179, 113),
    (32, 178, 170),
    (70, 130, 180),
    (100, 149, 237),
    (138, 43, 226),
    (186, 85, 211),
    (255, 105, 180),
    (205, 92, 92),
    (244, 164, 96),
    (0, 206, 209),
    (147, 112, 219),
    (240, 128, 128),
)


@dataclass(frozen=True)
class PixelGroup:
    """A run of channels: ``length`` channels from ``address`` of ``universe``."""

    universe: int
    address: int
    length: int


@dataclass(frozen=True)
class SacnMatrix:
    """The SKY's sACN matrix as configured."""

    width: int
    height: int
    columns_first: bool  # pixel order: columns ("columns") instead of rows
    triangle: bool  # matrix on the triangle grid ("triangulated")
    groups: tuple[PixelGroup, ...]

    @property
    def universes(self) -> list[int]:
        """The universes used, in order."""
        return sorted({group.universe for group in self.groups})


def matrix_from_config(config: Mapping[str, Any] | None) -> SacnMatrix:
    """The matrix of a DMX configuration; ValueError unless on in matrix mode."""
    if not config or not config.get("enabled"):
        raise ValueError("sACN is off")
    if config.get("fixture_mode") != "matrix":
        raise ValueError("sACN is not in matrix mode")
    mapping = config.get("matrix_mapping") or {}
    size = mapping.get("matrix_size") or {}
    width, height = int(size.get("width") or 0), int(size.get("height") or 0)
    if width <= 0 or height <= 0:
        raise ValueError("The sACN matrix has no size")
    groups: list[PixelGroup] = []
    for raw in mapping.get("data_mapping") or []:
        universe = int(raw.get("uni") or 0)
        address = int(raw.get("address") or 0)
        length = int(raw.get("len") or 0)
        if (
            not 1 <= universe <= 63999
            or not 1 <= address <= UNIVERSE_SLOTS
            or length < 0
            or address - 1 + length > UNIVERSE_SLOTS
        ):
            raise ValueError("Invalid sACN pixel group")
        groups.append(PixelGroup(universe, address, length))
    if sum(group.length for group in groups) < width * height * 3:
        raise ValueError("The sACN pixel groups do not cover the matrix")
    return SacnMatrix(
        width,
        height,
        mapping.get("data_direction") == "columns",
        mapping.get("display_mode") == "triangulated",
        tuple(groups),
    )


def frame_universes(matrix: SacnMatrix, rgb: bytes) -> dict[int, bytearray]:
    """Lay a row-major RGB frame (width x height) out on the universes."""
    if len(rgb) != matrix.width * matrix.height * 3:
        raise ValueError(
            f"Frame must be {matrix.width} x {matrix.height} RGB pixels "
            f"({matrix.width * matrix.height * 3} bytes), got {len(rgb)}"
        )
    if matrix.columns_first:
        image = Image.frombytes("RGB", (matrix.width, matrix.height), rgb)
        stream = image.transpose(Image.Transpose.TRANSPOSE).tobytes()
    else:
        stream = rgb
    universes = {number: bytearray(UNIVERSE_SLOTS) for number in matrix.universes}
    offset = 0
    for group in matrix.groups:
        chunk = stream[offset : offset + group.length]
        start = group.address - 1
        universes[group.universe][start : start + len(chunk)] = chunk
        offset += group.length
        if offset >= len(stream):
            break
    return universes


def data_packet(
    cid: bytes,
    universe: int,
    sequence: int,
    data: bytes,
    *,
    priority: int = 100,
    terminated: bool = False,
    source: str = SOURCE_NAME,
) -> bytes:
    """One E1.31 data packet (start code 0, 512 slots)."""
    slots = bytes(data[:UNIVERSE_SLOTS]).ljust(UNIVERSE_SLOTS, b"\x00")
    dmp = (
        struct.pack(
            "!HBBHHHB",
            0x7000 | (10 + 1 + UNIVERSE_SLOTS),
            0x02,
            0xA1,
            0x0000,
            0x0001,
            1 + UNIVERSE_SLOTS,
            0x00,
        )
        + slots
    )
    name = source.encode()[:63].ljust(64, b"\x00")
    framing = (
        struct.pack("!HI", 0x7000 | (77 + len(dmp)), 0x00000002)
        + name
        + struct.pack(
            "!BHBBH",
            priority,
            0,
            sequence & 0xFF,
            _OPTION_TERMINATED if terminated else 0,
            universe,
        )
        + dmp
    )
    root = struct.pack("!HI", 0x7000 | (22 + len(framing)), 0x00000004) + cid + framing
    return struct.pack("!HH", 0x0010, 0x0000) + _ACN_ID + root


def panel_labels(
    grid: Grid, width: int, height: int, offset: tuple[int, int]
) -> Image.Image:
    """Panel number (1-based) of every matrix pixel, 0 between the panels."""
    labels = Image.new("L", (width, height), 0)
    draw = ImageDraw.Draw(labels)
    ox, oy = offset
    polygons = [
        [(float(point.x - ox), float(point.y - oy)) for point in panel.vertexes]
        for panel in grid.panels
    ]
    for index, poly in enumerate(polygons):
        draw.polygon(poly, fill=index + 1)
    return centre_labels(labels, polygons)


def centre_labels(
    labels: Image.Image, polygons: Sequence[Sequence[tuple[float, float]]]
) -> Image.Image:
    """Give every pixel to the panel its centre lies in.

    The polygon fill puts a pixel on a vertical or horizontal panel edge into
    whichever panel is drawn last, but the LED cells beside the edge sample
    it for their own panel (seen on the SKY as a zigzag along the edge). A
    pixel whose centre lies strictly inside one panel goes to it; a centre
    on an edge (diagonal edges) keeps the label of the fill, which shows
    clean diagonals on the SKY. ``labels`` numbers the polygons from 1.
    """
    width, height = labels.size
    data = bytearray(labels.tobytes())
    edges = []
    for poly in polygons:
        points = list(poly)
        area = sum(
            ax * by - bx * ay
            for (ax, ay), (bx, by) in zip(points, points[1:] + points[:1], strict=True)
        )
        sign = 1.0 if area >= 0 else -1.0
        edges.append(
            (
                min(x for x, _ in points),
                min(y for _, y in points),
                max(x for x, _ in points),
                max(y for _, y in points),
                [
                    (ax, ay, bx - ax, by - ay, sign)
                    for (ax, ay), (bx, by) in zip(
                        points, points[1:] + points[:1], strict=True
                    )
                ],
            )
        )
    for y in range(height):
        cy = y + 0.5
        for x in range(width):
            cx = x + 0.5
            inside = 0
            for index, (x0, y0, x1, y1, sides) in enumerate(edges):
                if not (x0 < cx < x1 and y0 < cy < y1):
                    continue
                if all(
                    sign * (dx * (cy - ay) - dy * (cx - ax)) > 1e-9
                    for ax, ay, dx, dy, sign in sides
                ):
                    if inside:
                        inside = -1  # overlapping panels: keep the fill
                        break
                    inside = index + 1
            if inside > 0:
                data[y * width + x] = inside
    return Image.frombytes("L", (width, height), bytes(data))


def pattern_frame(
    name: str,
    width: int,
    height: int,
    *,
    labels: Image.Image | None = None,
    size: int = 1,
    color: Sequence[int] = (255, 255, 255),
) -> bytes:
    """An RGB test frame for the matrix."""
    rgb = tuple(int(value) for value in color[:3])
    if name == "off":
        return bytes(width * height * 3)
    if name == "white":
        return bytes(rgb) * (width * height)
    if name == "checker":
        step = max(1, size)
        dark = bytes(3)
        return b"".join(
            bytes(rgb) if ((x // step) + (y // step)) % 2 == 0 else dark
            for y in range(height)
            for x in range(width)
        )
    if name == "gradient":
        return b"".join(
            bytes(
                (
                    255 * x // max(1, width - 1),
                    255 * y // max(1, height - 1),
                    255 - 255 * x // max(1, width - 1),
                )
            )
            for y in range(height)
            for x in range(width)
        )
    if name == "panels":
        if labels is None:
            raise ValueError("The panels pattern needs the layout")
        palette = [0, 0, 0]
        for index in range(255):
            palette.extend(PANEL_COLORS[index % len(PANEL_COLORS)])
        image = Image.frombytes("P", labels.size, labels.tobytes())
        image.putpalette(palette)
        return image.convert("RGB").tobytes()
    raise ValueError(f"Unknown test pattern: {name}")


async def async_resolve(host: str) -> str:
    """The IPv4 address of ``host``, looked up once.

    Sending to a host name makes every packet look it up again (48 packets
    a frame): resolved once, a frame goes out in well under a millisecond.
    """
    try:
        socket.inet_aton(host)
    except OSError:
        pass
    else:
        return host
    loop = asyncio.get_running_loop()
    infos = await loop.getaddrinfo(
        host, SACN_PORT, family=socket.AF_INET, type=socket.SOCK_DGRAM
    )
    return str(infos[0][4][0])


_MSG_DONTWAIT = 0x40


def _gil_holding_send() -> Callable[[int, bytes], int] | None:
    """libc ``send`` called without releasing Python's lock (GIL), or None.

    A frame is 48 packets. Python's own socket.send releases the GIL for
    every packet; while Home Assistant keeps the GIL busy, taking it back
    costs up to 5 ms each time - about 100 ms a frame, so only ~9 fps. Held
    through the call (ctypes.PyDLL), the 48 sends take well under 1 ms.
    """
    try:
        libc = ctypes.PyDLL(None)
        send = libc.send
        send.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_int]
        send.restype = ctypes.c_ssize_t
    except (OSError, AttributeError) as error:
        LOGGER.debug("libc send not available, sACN uses socket.send: %s", error)
        return None

    def call(fd: int, data: bytes) -> int:
        return int(send(fd, data, len(data), _MSG_DONTWAIT))

    return call


def _udp_socket() -> socket.socket:
    """A non-blocking UDP socket for sending."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setblocking(False)
    return sock


class SacnSender:
    """Sends frames to one SKY and keeps the last one alive."""

    def __init__(self, host: str, identifier: str) -> None:
        """Prepare a sender for the SKY at ``host``."""
        self.host = host
        self.cid = uuid.uuid5(uuid.NAMESPACE_URL, f"lametric-sacn:{identifier}").bytes
        self._sequence: dict[int, int] = {}
        self._socket: socket.socket | None = None
        self._last: dict[int, bytearray] | None = None
        self._keepalive: asyncio.Task[None] | None = None
        self._address: str | None = None

    @property
    def active(self) -> bool:
        """Whether a frame is being kept alive."""
        return self._keepalive is not None and not self._keepalive.done()

    def _send(
        self, universes: Mapping[int, bytes | bytearray], *, terminated: bool = False
    ) -> None:
        if self._socket is None:
            self._socket = _udp_socket()
        for universe, data in universes.items():
            sequence = (self._sequence.get(universe, -1) + 1) & 0xFF
            self._sequence[universe] = sequence
            packet = data_packet(
                self.cid, universe, sequence, bytes(data), terminated=terminated
            )
            try:
                self._socket.sendto(packet, (self._address or self.host, SACN_PORT))
            except OSError as error:
                LOGGER.debug("sACN packet to %s not sent: %s", self.host, error)

    async def async_send(self, universes: dict[int, bytearray]) -> None:
        """Send a frame now and keep resending it."""
        if self._address is None:
            self._address = await async_resolve(self.host)
        self._last = universes
        self._send(universes)
        if not self.active:
            self._keepalive = asyncio.get_running_loop().create_task(
                self._async_keepalive(), name="lametric_sacn_keepalive"
            )

    async def _async_keepalive(self) -> None:
        while self._last is not None:
            await asyncio.sleep(KEEPALIVE_SECONDS)
            if self._last is not None:
                self._send(self._last)

    async def async_stop(self) -> None:
        """Stop sending; tell the SKY the stream ends (three packets)."""
        last, self._last = self._last, None
        if self._keepalive is not None:
            self._keepalive.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._keepalive
            self._keepalive = None
        if last is not None:
            for _ in range(3):
                self._send(last, terminated=True)
        if self._socket is not None:
            self._socket.close()
            self._socket = None


class SacnOutput:
    """Frames of a renderer (sky_render.SkyRenderer) as sACN to one SKY.

    The renderer sends at its own rate (at least once a second), so no
    keepalive is needed. Closing tells the SKY the stream ends.
    """

    def __init__(self, host: str, identifier: str, matrix: SacnMatrix) -> None:
        """Prepare the output for ``matrix`` of the SKY at ``host``."""
        self.host = host
        self.matrix = matrix
        self.cid = uuid.uuid5(uuid.NAMESPACE_URL, f"lametric-sacn:{identifier}").bytes
        self._sequence = 0
        self._socket: socket.socket | None = None
        self._last: dict[int, bytearray] | None = None
        self._raw_send: Callable[[int, bytes], int] | None = None

    def open(self) -> None:
        """Create the socket, connected to the SKY (``host`` is an address)."""
        if self._socket is None:
            sock = _udp_socket()
            try:
                sock.connect((self.host, SACN_PORT))
            except OSError:
                sock.close()
                raise
            self._socket = sock
            if isinstance(sock, socket.socket):  # not a stand-in (tests)
                self._raw_send = _gil_holding_send()

    def _send(
        self, universes: Mapping[int, bytes | bytearray], terminated: bool
    ) -> None:
        sock = self._socket
        if sock is None:
            return
        self._sequence = (self._sequence + 1) & 0xFF
        packets = [
            data_packet(
                self.cid, universe, self._sequence, bytes(data), terminated=terminated
            )
            for universe, data in universes.items()
        ]
        if self._raw_send is not None:
            fd = sock.fileno()
            failed = sum(1 for packet in packets if self._raw_send(fd, packet) < 0)
            if failed:
                LOGGER.debug("%d sACN packets to %s not sent", failed, self.host)
            return
        for packet in packets:
            try:
                sock.send(packet)
            except OSError as error:
                LOGGER.debug("sACN packet to %s not sent: %s", self.host, error)

    def send(self, frame: bytes) -> None:
        """Send one frame (matrix width x height, row by row)."""
        universes = frame_universes(self.matrix, frame)
        self._last = universes
        self._send(universes, terminated=False)

    def close(self) -> None:
        """Send the end of the stream (three packets) and close the socket."""
        last, self._last = self._last, None
        if last is not None:
            for _ in range(3):
                self._send(last, terminated=True)
        if self._socket is not None:
            self._socket.close()
            self._socket = None


def matrix_grid(grid: Grid, offset: tuple[int, int]) -> Grid:
    """The panels of ``grid`` in matrix coordinates (moved by ``offset``)."""
    ox, oy = offset
    if not ox and not oy:
        return grid
    return Grid(
        grid.width - ox,
        grid.height - oy,
        tuple(
            replace(
                panel,
                vertexes=tuple(Point(p.x - ox, p.y - oy) for p in panel.vertexes),
            )
            for panel in grid.panels
        ),
    )
