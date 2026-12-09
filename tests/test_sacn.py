"""Tests for the sACN (E1.31) output."""

from __future__ import annotations

import pytest
from PIL import Image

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


def test_panel_labels_give_vertical_edge_column_to_right_panel() -> None:
    from custom_components.lametric_local_extended.sacn import fix_vertical_seams

    # two panels meeting on a vertical edge at x = 2, a diagonal edge below
    rows = [
        [1, 1, 2, 2],
        [1, 1, 2, 2],
        [1, 1, 2, 2],
        [1, 2, 2, 2],
    ]
    labels = Image.frombytes("L", (4, 4), bytes(v for row in rows for v in row))
    fixed = fix_vertical_seams(labels)
    assert [fixed.getpixel((1, y)) for y in range(4)] == [2, 2, 2, 2]
    assert [fixed.getpixel((0, y)) for y in range(4)] == [1, 1, 1, 1]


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
    plain = PanelGeometry(grid, 32, 16)
    fixed = PanelGeometry(grid, 32, 16, seams_right=True)
    column = [fixed.labels.getpixel((15, y)) for y in range(2, 14)]
    right_label = fixed.labels.getpixel((20, 2))
    assert set(column) == {right_label}
    assert [plain.labels.getpixel((15, y)) for y in range(2, 14)] != column
