"""Tests for SKY mask geometry and SVG safety."""

import io

import pytest
from PIL import Image

from custom_components.lametric_local_extended.sky_layout import (
    Grid,
    Panel,
    Point,
    SkyLayout,
)
from custom_components.lametric_local_extended.sky_mask import (
    _cell,
    _mask_areas,
    _transform,
    _triangle_centers,
    rasterize_mask,
    render_preview,
)

SVG = b"""<svg xmlns="http://www.w3.org/2000/svg" width="91" height="46"
 viewBox="0 0 91 46"><rect width="91" height="46" fill="#bfbfbf"/>
 <rect x="45.5" width="45.5" height="46" fill="white"/></svg>"""


def _pixel(image: Image.Image, position: tuple[int, int]) -> tuple[int, ...]:
    pixel = image.getpixel(position)
    assert isinstance(pixel, tuple)
    return pixel


def test_boundary_centers_belong_to_left_or_upper_cell() -> None:
    assert _cell(2, 4) == 1
    assert _cell(2 + 0.0000005, 4) == 1
    assert _cell(2 + 0.00001, 4) == 2
    assert _cell(0, 4) == 0
    assert _cell(4, 4) == 3


@pytest.mark.parametrize(
    "points",
    [
        (Point(0, 0), Point(24, 0), Point(0, 24)),
        (Point(24, 0), Point(24, 24), Point(0, 0)),
        (Point(24, 24), Point(0, 24), Point(24, 0)),
        (Point(0, 24), Point(0, 0), Point(24, 24)),
    ],
)
def test_panel_geometry_has_64_centers_and_no_mirroring(
    points: tuple[Point, ...],
) -> None:
    assert len(list(_triangle_centers(points))) == 64
    panel = Panel("a", "t64", 0, points)
    a, b, c, d, e, f = _transform(panel, 1, 1, 256, 129)
    assert a * e - b * d > 0
    apex = points[0]
    assert a * apex.x + b * apex.y + c == pytest.approx(128)
    assert d * apex.x + e * apex.y + f == pytest.approx(129 / 46)


def test_mask_preserves_outside_and_distinguishes_facets() -> None:
    panel = Panel("a", "t64", 0, (Point(0, 0), Point(24, 0), Point(0, 24)))
    output = rasterize_mask(SVG, Grid(24, 24, (panel,)), 24, 24)
    assert len(output) == 576
    assert output.count(0) > 0
    assert output[-1] == 255


def test_double_triangle_resolution_separates_facets_in_one_canvas_cell() -> None:
    panel = Panel("a", "t64", 0, (Point(0, 0), Point(24, 0), Point(0, 24)))
    output = rasterize_mask(SVG, Grid(24, 24, (panel,)), 16, 16)
    assert output[6 * 16 + 7] == 255
    assert output[7 * 16 + 6] == 0


def test_preview_shows_layout_and_projected_mask() -> None:
    panel = Panel("a", "t64", 0, (Point(0, 0), Point(24, 0), Point(0, 24)))
    grid = Grid(24, 24, (panel,))
    layout = SkyLayout(grid, grid, None)
    plain = Image.open(io.BytesIO(render_preview(layout, None))).convert("RGBA")
    masked = Image.open(io.BytesIO(render_preview(layout, SVG))).convert("RGBA")
    assert plain.size == (640, 640)
    assert _pixel(plain, (0, 0))[3] == 0
    # The source mask's gray half switches off the lower-left half of this panel.
    assert _pixel(masked, (117, 421))[:3] == (77, 79, 83)
    assert _pixel(masked, (421, 117))[:3] != (77, 79, 83)
    assert _pixel(plain, (117, 421))[:3] != (77, 79, 83)


def test_preview_rotates_mask_with_panel() -> None:
    panel = Panel("a", "t64", 90, (Point(24, 0), Point(24, 24), Point(0, 0)))
    grid = Grid(24, 24, (panel,))
    preview = Image.open(io.BytesIO(render_preview(SkyLayout(grid, grid, None), SVG)))
    assert _pixel(preview, (219, 117))[:3] == (77, 79, 83)
    assert _pixel(preview, (523, 421))[:3] != (77, 79, 83)


@pytest.mark.parametrize(
    "svg",
    [
        b'<!DOCTYPE svg [<!ENTITY x "x">]><svg width="91" height="46"/>',
        b'<svg width="91" height="46"><image href="http://example.test/a"/></svg>',
        b'<svg width="91" height="46"><rect fill="url(http://example.test/a)"/></svg>',
        b'<svg width="91" height="46"><rect style="fill:url(file:///etc/passwd)"/></svg>',
    ],
)
def test_external_svg_resources_are_rejected(svg: bytes) -> None:
    with pytest.raises(ValueError):
        _mask_areas(svg)


def test_uneven_canvas_with_panels_turned_by_45_degrees() -> None:
    """A SKY whose layout is stretched unevenly onto the canvas still masks.

    Layout of a real SKY (triangle grid 110 x 74, canvas 45 x 22): panels
    turned by 45 degrees lost their right angle after scaling and the stream
    start failed with "Panel is not a right-angled triangle".
    """
    panels = (
        Panel("a", "t64", 180, (Point(68, 36), Point(56, 48), Point(56, 24))),
        Panel("b", "t64", 135, (Point(94, 42), Point(78, 42), Point(94, 26))),
        Panel("c", "t64", 45, (Point(94, 74), Point(94, 58), Point(110, 74))),
    )
    output = rasterize_mask(SVG, Grid(110, 74, panels), 45, 22)
    assert len(output) == 45 * 22
    assert output.count(0) > 0


def test_stream_preview_draws_the_frame_on_the_panels() -> None:
    from custom_components.lametric_local_extended.sky_mask import (
        render_stream_preview,
    )

    panel = Panel("a", "t64", 0, (Point(0, 0), Point(24, 0), Point(0, 24)))
    layout = SkyLayout(Grid(24, 24, (panel,)), Grid(24, 24, (panel,)), None)
    red = bytes([255, 0, 0]) * (8 * 8)
    image = Image.open(io.BytesIO(render_stream_preview(layout, red, 8, 8)))
    assert _pixel(image, (16 + 40, 16 + 40))[:3] == (255, 0, 0)  # on the panel
    assert _pixel(image, (16 + 600, 16 + 600))[3] == 0  # outside: transparent
    dark = Image.open(io.BytesIO(render_stream_preview(layout, None, 0, 0)))
    assert _pixel(dark, (16 + 40, 16 + 40))[:3] == (24, 24, 24)


def test_stream_preview_takes_each_panel_from_the_pixel_grid() -> None:
    """A panel drawn in its true shape shows its part of the pixel grid."""
    from custom_components.lametric_local_extended.sky_mask import (
        draw_stream_preview,
    )

    true_shape = Panel("a", "t64", 0, (Point(0, 0), Point(24, 0), Point(0, 24)))
    on_pixels = Panel("a", "t64", 0, (Point(12, 0), Point(24, 0), Point(12, 12)))
    filler = Panel("z", "t64", 0, (Point(24, 24), Point(23, 24), Point(24, 23)))
    layout = SkyLayout(
        Grid(24, 24, (on_pixels, filler)), Grid(24, 24, (true_shape, filler)), None
    )
    # left half red, right half blue: the panel lies on the right on the pixel grid
    row = bytes([255, 0, 0]) * 4 + bytes([0, 0, 255]) * 4
    image = draw_stream_preview(layout, row * 8, 8, 8, True, 240)
    padding = max(4, 240 // 38)
    assert _pixel(image, (padding + 20, padding + 20))[:3] == (0, 0, 255)


def test_mask_follows_the_panel_on_the_pixel_grid() -> None:
    """Masks are rasterized where the SKY puts the panel: on the pixel grid."""
    # on the pixel grid the panel sits in the right half of a 24 x 24 layout
    panel = Panel("a", "t64", 0, (Point(12, 0), Point(24, 0), Point(12, 12)))
    filler = Panel("z", "t64", 0, (Point(0, 24), Point(1, 24), Point(0, 23)))
    output = rasterize_mask(SVG, Grid(24, 24, (panel, filler)), 24, 24)
    masked = [i for i, value in enumerate(output) if value == 0]
    assert masked  # the grey half of the mask darkens cells
    on_panel = [i for i in masked if i % 24 >= 12 and i // 24 < 12]
    on_filler = [i for i in masked if i % 24 < 2 and i // 24 >= 22]
    assert on_panel
    assert len(on_panel) + len(on_filler) == len(masked)  # nothing elsewhere
