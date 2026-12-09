"""Tests for the sACN (E1.31) output."""

from __future__ import annotations

import pytest
from PIL import Image, ImageDraw

from custom_components.lametric_local_extended.sacn import (
    UNIVERSE_SLOTS,
    data_packet,
    frame_universes,
    matrix_from_config,
    panel_labels,
    pattern_frame,
)
from custom_components.lametric_local_extended.sky_layout import Grid, Panel, Point


def _config(width: int = 110, height: int = 74, direction: str = "rows") -> dict:
    channels = width * height * 3
    groups = []
    while channels > 0:
        length = min(channels, 510)
        groups.append({"uni": len(groups) + 1, "address": 1, "len": length})
        channels -= length
    return {
        "enabled": True,
        "fixture_mode": "matrix",
        "matrix_mapping": {
            "display_mode": "triangulated",
            "matrix_size": {"width": width, "height": height},
            "data_direction": direction,
            "data_mapping": groups,
        },
    }


def test_matrix_of_the_skys_configuration() -> None:
    matrix = matrix_from_config(_config())
    assert (matrix.width, matrix.height) == (110, 74)
    assert matrix.triangle
    assert not matrix.columns_first
    assert matrix.universes == list(range(1, 49))  # 110 * 74 * 3 / 510 -> 48


@pytest.mark.parametrize(
    "config",
    [None, {"enabled": False}, {**_config(), "fixture_mode": "panel_color"}],
)
def test_matrix_needs_sacn_on_in_matrix_mode(config: dict | None) -> None:
    with pytest.raises(ValueError):
        matrix_from_config(config)


def test_frame_is_laid_out_on_the_universes() -> None:
    matrix = matrix_from_config(_config())
    rgb = bytearray(110 * 74 * 3)
    rgb[0:3] = b"\x01\x02\x03"  # first pixel
    rgb[170 * 3 : 170 * 3 + 3] = b"\x04\x05\x06"  # first pixel of universe 2
    universes = frame_universes(matrix, bytes(rgb))
    assert bytes(universes[1][:3]) == b"\x01\x02\x03"
    assert bytes(universes[2][:3]) == b"\x04\x05\x06"
    assert all(len(data) == UNIVERSE_SLOTS for data in universes.values())
    with pytest.raises(ValueError, match="110 x 74"):
        frame_universes(matrix, b"\x00" * 3)


def test_columns_first_order() -> None:
    matrix = matrix_from_config(_config(2, 2, "columns"))
    # row-major: A B / C D -> columns: A C B D
    rgb = bytes([1, 1, 1, 2, 2, 2, 3, 3, 3, 4, 4, 4])
    assert bytes(frame_universes(matrix, rgb)[1][:12]) == bytes(
        [1, 1, 1, 3, 3, 3, 2, 2, 2, 4, 4, 4]
    )


def test_data_packet_follows_e131() -> None:
    cid = bytes(range(16))
    packet = data_packet(cid, 7, 300, b"\xff\x00\x80")
    assert len(packet) == 638
    assert packet[0:2] == b"\x00\x10" and packet[4:16] == b"ASC-E1.17\x00\x00\x00"
    assert int.from_bytes(packet[16:18]) == 0x7000 | 622  # root PDU length
    assert packet[18:22] == b"\x00\x00\x00\x04"
    assert packet[22:38] == cid
    assert int.from_bytes(packet[38:40]) == 0x7000 | 600  # framing PDU length
    assert packet[40:44] == b"\x00\x00\x00\x02"
    assert packet[108] == 100  # priority
    assert packet[111] == 300 & 0xFF  # sequence
    assert packet[112] == 0  # options
    assert int.from_bytes(packet[113:115]) == 7  # universe
    assert int.from_bytes(packet[115:117]) == 0x7000 | 523  # DMP PDU length
    assert packet[117:119] == b"\x02\xa1"
    assert int.from_bytes(packet[123:125]) == 513  # property value count
    assert packet[125] == 0  # start code
    assert packet[126:129] == b"\xff\x00\x80"
    assert data_packet(cid, 7, 0, b"", terminated=True)[112] == 0x40


def test_panels_pattern_colours_every_panel() -> None:
    grid = Grid(
        20,
        10,
        (
            Panel("a", "t64", 0, (Point(0, 0), Point(10, 0), Point(0, 10))),
            Panel("b", "t64", 0, (Point(20, 0), Point(20, 10), Point(10, 10))),
        ),
    )
    labels = panel_labels(grid, 20, 10, (0, 0))
    frame = pattern_frame("panels", 20, 10, labels=labels)
    pixel = lambda x, y: frame[(y * 20 + x) * 3 : (y * 20 + x) * 3 + 3]  # noqa: E731
    assert pixel(1, 1) == bytes((255, 99, 71))
    assert pixel(18, 8) == bytes((255, 165, 0))
    assert pixel(10, 1) == bytes(3)  # between the panels
    assert pattern_frame("off", 2, 2) == bytes(12)
    assert pattern_frame("checker", 2, 1, size=1) == bytes((255,) * 3 + (0,) * 3)
    with pytest.raises(ValueError):
        pattern_frame("panels", 2, 2)


def test_sender_sends_keeps_alive_and_terminates(monkeypatch) -> None:
    """Frames go to the SKY by UDP, are repeated and end with terminated packets."""
    import asyncio

    from custom_components.lametric_local_extended import sacn

    sent: list[tuple[bytes, tuple[str, int]]] = []

    class FakeSocket:
        def __init__(self, *_args: object) -> None:
            self.closed = False

        def setblocking(self, _flag: bool) -> None:
            pass

        def sendto(self, data: bytes, address: tuple[str, int]) -> None:
            sent.append((data, address))

        def close(self) -> None:
            self.closed = True

    monkeypatch.setattr(sacn, "_udp_socket", FakeSocket)
    monkeypatch.setattr(sacn, "KEEPALIVE_SECONDS", 0.05)

    async def run() -> None:
        sender = sacn.SacnSender("192.168.0.50", "test")
        await sender.async_send({1: bytearray(b"\x01" * 512)})
        assert sender.active
        await asyncio.sleep(0.12)  # at least one resend
        await sender.async_stop()
        assert not sender.active

    asyncio.run(run())
    packets = [data for data, _ in sent]
    assert {address for _, address in sent} == {("192.168.0.50", 5568)}
    assert len(packets) >= 5  # first frame, resends, three terminated
    assert [p[111] for p in packets] == list(range(len(packets)))  # sequence
    assert all(p[126] == 1 for p in packets)
    assert [p[112] for p in packets[-3:]] == [0x40] * 3
    assert packets[0][112] == 0


def test_panel_labels_give_edge_pixels_to_the_panel_of_their_centre() -> None:
    # a square of four panels: left/right of x = 4 on top, a bar below y = 4
    grid = Grid(
        8,
        8,
        (
            Panel("a", "t64", 0, (Point(0, 0), Point(4, 0), Point(4, 4), Point(0, 4))),
            Panel("b", "t64", 0, (Point(4, 0), Point(8, 0), Point(8, 4), Point(4, 4))),
            Panel("c", "t64", 0, (Point(0, 4), Point(8, 4), Point(8, 8), Point(0, 8))),
        ),
    )
    labels = panel_labels(grid, 8, 8, (0, 0))
    assert [labels.getpixel((x, 1)) for x in range(8)] == [1] * 4 + [2] * 4
    assert [labels.getpixel((1, y)) for y in range(8)] == [1] * 4 + [3] * 4
    assert [labels.getpixel((6, y)) for y in range(8)] == [2] * 4 + [3] * 4


def test_centre_labels_keep_the_fill_on_diagonal_edges() -> None:
    from custom_components.lametric_local_extended.sacn import centre_labels

    # two triangles split by the diagonal x + y = 4: centres lie on it
    polygons = [
        [(0.0, 0.0), (4.0, 0.0), (0.0, 4.0)],
        [(4.0, 0.0), (4.0, 4.0), (0.0, 4.0)],
    ]
    fill = Image.new("L", (4, 4), 0)
    draw = ImageDraw.Draw(fill)
    for index, poly in enumerate(polygons):
        draw.polygon(poly, fill=index + 1)
    labels = centre_labels(fill, polygons)
    for x in range(4):
        assert labels.getpixel((x, 3 - x)) == fill.getpixel((x, 3 - x))
    assert labels.getpixel((0, 0)) == 1
    assert labels.getpixel((3, 3)) == 2


def test_renderer_plays_an_effect_on_the_sacn_matrix(monkeypatch) -> None:
    import asyncio
    from unittest.mock import MagicMock

    from custom_components.lametric_local_extended import sacn
    from custom_components.lametric_local_extended.sky_gradient import GradientEffect
    from custom_components.lametric_local_extended.sky_render import SkyRenderer

    sent: list[bytes] = []

    class FakeSocket:
        def __init__(self, *_args: object) -> None:
            self.closed = False

        def setblocking(self, _flag: bool) -> None:
            pass

        def sendto(self, data: bytes, _address: tuple[str, int]) -> None:
            sent.append(data)

        def connect(self, address: tuple[str, int]) -> None:
            assert address == ("192.168.0.50", 5568)

        def send(self, data: bytes) -> None:
            sent.append(data)

        def close(self) -> None:
            self.closed = True

    monkeypatch.setattr(sacn, "_udp_socket", FakeSocket)
    matrix = matrix_from_config(_config(20, 10))  # 600 channels: 2 universes

    async def run() -> None:
        hass = MagicMock()
        hass.loop = asyncio.get_running_loop()
        effect = GradientEffect(20, 10, {"colors": [(255, 0, 0), (0, 0, 255)]})
        output = sacn.SacnOutput("192.168.0.50", "test", matrix)
        renderer = SkyRenderer(hass, effect=effect, fps=20, output=output)
        await renderer.async_start()
        await asyncio.sleep(0.2)
        await renderer.async_stop()
        assert not renderer.running

    asyncio.run(run())
    assert len(sent) >= 2 * 3 + 6  # frames of 2 universes, then 3 x 2 ended
    assert {p[113] << 8 | p[114] for p in sent} == {1, 2}  # universes
    assert all(p[112] == 0x40 for p in sent[-6:])
    assert all(p[112] == 0 for p in sent[:-6])


def test_renderer_needs_a_session_without_output() -> None:
    from unittest.mock import MagicMock

    from custom_components.lametric_local_extended.sky_gradient import GradientEffect
    from custom_components.lametric_local_extended.sky_render import SkyRenderer

    effect = GradientEffect(4, 4, {"colors": [(0, 0, 0)] * 2})
    with pytest.raises(ValueError, match="Invalid stream session"):
        SkyRenderer(MagicMock(), effect=effect, fps=10)


def test_matrix_grid_moves_the_panels_by_the_area_offset() -> None:
    from custom_components.lametric_local_extended.sacn import matrix_grid

    panel = Panel("a", "t64", 0, (Point(10, 4), Point(26, 4), Point(10, 20)))
    grid = Grid(40, 30, (panel,))
    assert matrix_grid(grid, (0, 0)) is grid
    moved = matrix_grid(grid, (10, 4))
    assert moved.panels[0].vertexes == (Point(0, 0), Point(16, 0), Point(0, 16))
    assert (moved.width, moved.height) == (30, 26)


def test_panel_geometry_gives_vertical_edges_to_the_right_panel() -> None:
    from custom_components.lametric_local_extended.sky_pixels import PanelGeometry

    # two triangles side by side, meeting on the vertical edge x = 16
    left = Panel("l", "t64", 0, (Point(0, 0), Point(16, 0), Point(16, 16)))
    right = Panel("r", "t64", 0, (Point(16, 0), Point(32, 0), Point(16, 16)))
    grid = Grid(32, 16, (left, right))
    fixed = PanelGeometry(grid, 32, 16, seams_right=True)
    right_label = fixed.labels.getpixel((20, 2))
    left_label = fixed.labels.getpixel((12, 2))
    assert right_label != left_label
    assert {fixed.labels.getpixel((16, y)) for y in range(1, 14)} == {right_label}
    assert {fixed.labels.getpixel((15, y)) for y in range(1, 14)} == {left_label}


def test_gif_sprite_on_the_triangle_grid_uses_two_pixels_per_cell() -> None:
    from custom_components.lametric_local_extended.sky_gif import GifEffect

    # one square of two straight panels, legs of 16 units = 8 cells
    panels = (
        Panel("a", "t64", 0, (Point(0, 0), Point(16, 0), Point(0, 16))),
        Panel("b", "t64", 0, (Point(16, 0), Point(16, 16), Point(0, 16))),
    )
    effect = GifEffect(16, 16, {})
    effect.seams_right = True
    effect.grid = Grid(16, 16, panels)
    assert effect.cell == (2.0, 2.0)
    x, y, width, height = effect.sprite_box((8, 8))
    assert (width, height) == (16, 16)  # 8 x 8 cells fill the square
    assert (x, y) == (0, 0)


def test_panel_geometry_on_the_matrix_does_not_grow_past_the_panels() -> None:
    from custom_components.lametric_local_extended.sky_pixels import PanelGeometry

    panel = Panel("a", "t64", 0, (Point(0, 0), Point(16, 0), Point(0, 16)))
    grid = Grid(16, 16, (panel,))
    geometry = PanelGeometry(grid, 16, 16, seams_right=True)
    grown = PanelGeometry(grid, 16, 16)
    # past the diagonal x + y = 16
    assert geometry.labels.getpixel((9, 9)) == 0
    assert grown.labels.getpixel((9, 9)) == 1
    assert geometry.labels.getpixel((2, 2)) == 1


def test_gif_cuts_a_sprite_sheet_into_frames() -> None:
    import io

    from custom_components.lametric_local_extended.sky_gif import GifEffect

    # 3 x 2 cells of 8 x 8; the last cell is empty
    sheet = Image.new("RGBA", (24, 16))
    for index in range(5):
        x, y = index % 3 * 8, index // 3 * 8
        sheet.paste((index * 40, 0, 0, 255), (x, y, x + 8, y + 8))
    buffer = io.BytesIO()
    sheet.save(buffer, "PNG")
    effect = GifEffect(
        16,
        16,
        {
            "gif_image": buffer.getvalue(),
            "frame_width": 8,
            "frame_height": 8,
            "frame_seconds": 0.05,
        },
    )
    assert len(effect.frames) == 5
    assert all(image.size == (8, 8) for image, _ in effect.frames)
    assert [image.getpixel((0, 0))[0] for image, _ in effect.frames] == [
        0,
        40,
        80,
        120,
        160,
    ]
    assert {seconds for _, seconds in effect.frames} == {0.05}
    effect.update({"frame_width": None, "frame_height": None})
    assert len(effect.frames) == 1  # the whole picture again
    with pytest.raises(ValueError, match="exceed"):
        effect.update({"frame_width": 32, "frame_height": 8})


def test_resolve_keeps_an_address_and_looks_up_a_name(monkeypatch) -> None:
    import asyncio

    from custom_components.lametric_local_extended import sacn

    async def run() -> tuple[str, str]:
        loop = asyncio.get_running_loop()

        async def getaddrinfo(host, port, **_kwargs):
            assert (host, port) == ("sky.local", 5568)
            return [(2, 2, 17, "", ("192.168.0.77", port))]

        monkeypatch.setattr(loop, "getaddrinfo", getaddrinfo)
        return (
            await sacn.async_resolve("192.168.0.50"),
            await sacn.async_resolve("sky.local"),
        )

    assert asyncio.run(run()) == ("192.168.0.50", "192.168.0.77")


def test_pixel_cell_map_puts_each_matrix_pixel_on_its_pixel_grid_cell() -> None:
    from custom_components.lametric_local_extended.sky_layout import SkyLayout
    from custom_components.lametric_local_extended.sky_mask import pixel_cell_map

    # one panel: 4 units a leg on the pixel grid, 8 on the matrix
    pixel = Grid(4, 4, (Panel("a", "t64", 0, (Point(0, 0), Point(4, 0), Point(0, 4))),))
    matrix = Grid(
        8, 8, (Panel("a", "t64", 0, (Point(0, 0), Point(8, 0), Point(0, 8))),)
    )
    cells = pixel_cell_map(SkyLayout(pixel, matrix, None), matrix, 8, 8)
    assert cells[0] == 0  # matrix (0, 0) -> cell (0, 0)
    assert cells[3] == 1  # matrix (3, 0) -> cell (1, 0)
    assert cells[2 * 8 + 5] == 1 * 4 + 2  # matrix (5, 2) -> cell (2, 1)
    assert cells[7 * 8 + 7] == -1  # off the panel


def test_renderer_draws_the_clock_through_the_cell_map() -> None:
    from datetime import datetime
    from unittest.mock import MagicMock

    from custom_components.lametric_local_extended.sky_gradient import GradientEffect
    from custom_components.lametric_local_extended.sky_layout import (
        SkyLayout,
        clock_intensities,
    )
    from custom_components.lametric_local_extended.sky_render import SkyRenderer

    square = (Point(0, 0), Point(14, 0), Point(14, 10), Point(0, 10))
    pixel = Grid(14, 10, (Panel("a", "t64", 0, square),))
    layout = SkyLayout(pixel, pixel, None)
    cell_map = [y // 2 * 14 + x // 2 for y in range(20) for x in range(28)]
    renderer = SkyRenderer(
        MagicMock(),
        effect=GradientEffect(28, 20, {"colors": [(0, 0, 0)] * 2}),
        fps=10,
        output=MagicMock(),
        layout=layout,
        clock=True,
        clock_color=(255, 255, 255),
        clock_map=cell_map,
    )
    now = datetime(2026, 12, 9, 18, 47)
    frame = renderer._apply_clock(Image.new("RGB", (28, 20)), now)
    intensities, _ = clock_intensities(28, 20, layout, now)
    lit = {i for i, value in enumerate(intensities) if value}
    assert lit
    for y in range(20):
        for x in range(28):
            expected = (y // 2 * 14 + x // 2) in lit
            assert (frame.getpixel((x, y))[0] > 0) == expected


def test_gil_holding_send_delivers_datagrams() -> None:
    import socket

    from custom_components.lametric_local_extended import sacn

    send = sacn._gil_holding_send()
    if send is None:
        pytest.skip("no libc send here")
    left, right = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
    try:
        assert send(left.fileno(), b"abc") == 3
        assert right.recv(16) == b"abc"
    finally:
        left.close()
        right.close()
