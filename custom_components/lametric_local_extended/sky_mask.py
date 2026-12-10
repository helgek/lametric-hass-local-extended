"""Rasterize SKY panel masks into triangle-mode canvas cells."""

from __future__ import annotations

import io
import math
import re
from collections.abc import Iterator
from xml.etree import ElementTree

import resvg_py
from PIL import Image, ImageChops, ImageDraw

from .sky_layout import Grid, Panel, Point, SkyLayout

_SVG_TAGS = {"svg", "g", "mask", "rect", "path"}
_SVG_ATTRIBUTES = {
    "width",
    "height",
    "x",
    "y",
    "viewBox",
    "fill",
    "fill-rule",
    "clip-rule",
    "d",
    "style",
    "id",
    "mask",
    "maskUnits",
}
_LOCAL_URL = re.compile(r"url\(#[A-Za-z0-9_-]+\)")


def _mask_areas(svg: bytes) -> tuple[Image.Image, Image.Image]:
    """Render the local SVG into lit and all-facet opacity images."""
    try:
        text = svg.decode("utf-8")
        if "<!doctype" in text.lower() or "<!entity" in text.lower():
            raise ValueError("SVG document declarations are not supported")
        root = ElementTree.fromstring(text)
    except (UnicodeDecodeError, ElementTree.ParseError) as error:
        raise ValueError("Invalid SVG mask") from error
    for element in root.iter():
        if element.tag.rsplit("}", 1)[-1] not in _SVG_TAGS:
            raise ValueError("Unsupported SVG mask element")
        for name, attribute in element.attrib.items():
            if name not in _SVG_ATTRIBUTES:
                raise ValueError("Unsupported SVG mask attribute")
            if "url(" in attribute.lower() and not _LOCAL_URL.fullmatch(attribute):
                raise ValueError("SVG mask contains an external reference")
            if name == "style" and attribute.strip() != "mix-blend-mode:multiply":
                raise ValueError("Unsupported SVG mask style")

    try:
        width = float(root.attrib["width"])
        height = float(root.attrib["height"])
    except (KeyError, ValueError) as error:
        raise ValueError("SVG mask has invalid dimensions") from error
    if (
        not math.isfinite(width)
        or not math.isfinite(height)
        or width <= 0
        or height <= 0
    ):
        raise ValueError("SVG mask has invalid dimensions")
    ratio = width / height
    if not math.isfinite(ratio) or ratio <= 0:
        raise ValueError("SVG mask has invalid dimensions")
    image_width = 256 if ratio >= 1 else max(1, round(256 * ratio))
    image_height = max(1, round(256 / ratio)) if ratio >= 1 else 256
    png = resvg_py.svg_to_bytes(
        svg_string=text,
        width=image_width,
        height=image_height,
        background="#000000",
        skip_system_fonts=True,
    )
    with Image.open(io.BytesIO(png)) as image:
        rgb = image.convert("RGB")
        image_width, image_height = rgb.size
        pixels = rgb.tobytes()
        brightness = [
            (0.299 * r + 0.587 * g + 0.114 * b) / 255
            for r, g, b in zip(pixels[::3], pixels[1::3], pixels[2::3], strict=True)
        ]

    highest: float | None = None
    for y in range(1, image_height - 1):
        for x in range(1, image_width - 1):
            i = y * image_width + x
            value = brightness[i]
            if value < 0.05 or any(
                abs(value - brightness[j]) > 0.02
                for j in (i - 1, i + 1, i - image_width, i + image_width)
            ):
                continue
            highest = max(highest or 0, value)
    threshold = highest - 0.125 if highest is not None else 0.875

    def area(limit: float) -> Image.Image:
        opacity = bytes(
            round(max(0.0, min(1.0, (v - (limit - 0.03)) / 0.06)) * 255)
            for v in brightness
        )
        return Image.frombytes("L", (image_width, image_height), opacity)

    return area(threshold), area(threshold - 0.25)


def _right_angle(
    vertices: tuple[Point, ...], sx: float = 1, sy: float = 1
) -> tuple[Point, Point, Point]:
    """Find the right-angle corner while preserving the original winding."""

    def cosine(index: int) -> float:
        a = vertices[index]
        b = vertices[(index + 1) % 3]
        c = vertices[(index + 2) % 3]
        bx, by = (b.x - a.x) * sx, (b.y - a.y) * sy
        cx, cy = (c.x - a.x) * sx, (c.y - a.y) * sy
        lengths = math.hypot(bx, by) * math.hypot(cx, cy)
        if not lengths:
            raise ValueError("Panel geometry is degenerate")
        return abs(bx * cx + by * cy) / lengths

    i = min(range(3), key=cosine)
    apex, first, second = vertices[i], vertices[(i + 1) % 3], vertices[(i + 2) % 3]
    if cosine(i) > 0.2:
        raise ValueError("Panel is not a right-angled triangle")
    return apex, first, second


def _triangle_centers(vertices: tuple[Point, ...]) -> Iterator[tuple[float, float]]:
    """Yield the 64 measured facet centers of a panel."""
    apex, first, second = _right_angle(vertices)
    length = math.hypot(second.x - first.x, second.y - first.y)
    mid_x, mid_y = (first.x + second.x) / 2, (first.y + second.y) / 2
    along_x, along_y = (second.x - first.x) / length, (second.y - first.y) / length
    across_x, across_y = (
        (apex.x - mid_x) / (length / 2),
        (apex.y - mid_y) / (length / 2),
    )
    side, third = length / 8, length / 24
    for row in range(4):
        across = (row + 0.5) * side
        for column in range(-(4 - row), 4 - row):
            along = (column + 0.5) * side
            offsets = [(along, across - third)]
            if column not in (-(4 - row), 3 - row):
                offsets.append((along, across + third))
            if column != -(4 - row):
                offsets.append((along - third, across))
            if column != 3 - row:
                offsets.append((along + third, across))
            for x, y in offsets:
                yield (
                    mid_x + along_x * x + across_x * y,
                    mid_y + along_y * x + across_y * y,
                )


def _transform(
    panel: Panel, sx: float, sy: float, image_width: int, image_height: int
) -> tuple[float, ...]:
    """Map canvas raster positions back into the upright mask image.

    The right angle is found on the panel as built; the canvas may stretch
    the layout unevenly (e.g. 110 x 74 onto 45 x 22), where a panel turned by
    45 degrees no longer has a right angle, but still maps affinely.
    """
    apex, first, second = _right_angle(panel.vertexes)
    ax, ay = apex.x * sx, apex.y * sy
    fx, fy = (first.x - apex.x) * sx, (first.y - apex.y) * sy
    gx, gy = (second.x - apex.x) * sx, (second.y - apex.y) * sy
    # The source apex/left/right triangle has negative winding.
    if fx * gy - fy * gx > 0:
        fx, fy, gx, gy = gx, gy, fx, fy
    det = fx * gy - fy * gx
    if abs(det) < 1e-9:
        raise ValueError("Panel geometry is degenerate")
    source_apex = (0.5 * image_width, image_height / 46)
    source_left = (image_width / 91, image_height * 45 / 46)
    source_right = (image_width * 90 / 91, image_height * 45 / 46)
    lx, ly = source_left[0] - source_apex[0], source_left[1] - source_apex[1]
    rx, ry = source_right[0] - source_apex[0], source_right[1] - source_apex[1]
    a = (lx * gy - rx * fy) / det
    b = (rx * fx - lx * gx) / det
    d = (ly * gy - ry * fy) / det
    e = (ry * fx - ly * gx) / det
    return (
        a,
        b,
        source_apex[0] - a * ax - b * ay,
        d,
        e,
        source_apex[1] - d * ax - e * ay,
    )


def _cell(value: float, size: int) -> int:
    """Assign border centers to the cell on the left or above."""
    return max(0, min(size - 1, math.ceil(value - 1e-6) - 1))


def rasterize_mask(svg: bytes, grid: Grid, width: int, height: int) -> bytes:
    """Return one byte per canvas cell: zero for masked facets, 255 otherwise."""
    if width <= 0 or height <= 0 or width * height * 3 > 65535:
        raise ValueError("Invalid stream canvas dimensions")
    lit, facets = _mask_areas(svg)
    max_x = max(point.x for panel in grid.panels for point in panel.vertexes)
    max_y = max(point.y for panel in grid.panels for point in panel.vertexes)
    if max_x <= 0 or max_y <= 0:
        raise ValueError("Invalid panel geometry")
    sampling = max(1, min(8, 1024 // max(width, height)))
    size = (width * sampling, height * sampling)
    sx, sy = size[0] / max_x, size[1] / max_y
    lit_canvas = Image.new("L", size)
    facet_canvas = Image.new("L", size)
    coverage = Image.new("L", size)
    for panel in grid.panels:
        affine = _transform(panel, sx, sy, lit.width, lit.height)
        polygon = Image.new("L", size)
        ImageDraw.Draw(polygon).polygon(
            [(point.x * sx, point.y * sy) for point in panel.vertexes], fill=255
        )
        lit_canvas.paste(
            lit.transform(
                size, Image.Transform.AFFINE, affine, Image.Resampling.BILINEAR
            ),
            (0, 0),
            polygon,
        )
        facet_canvas.paste(
            facets.transform(
                size, Image.Transform.AFFINE, affine, Image.Resampling.BILINEAR
            ),
            (0, 0),
            polygon,
        )
        coverage.paste(255, (0, 0), polygon)

    sums = [[0, 0, 0] for _ in range(width * height)]
    lit_values = lit_canvas.tobytes()
    facet_values = facet_canvas.tobytes()
    covered_values = coverage.tobytes()
    for panel in grid.panels:
        for x, y in _triangle_centers(panel.vertexes):
            x, y = x * width / max_x, y * height / max_y
            column = _cell(x, width)
            row = _cell(y, height)
            center_x, center_y = round(x * sampling), round(y * sampling)
            half = max(1, sampling // 8)
            for yy in range(max(0, center_y - half), min(size[1], center_y + half)):
                for xx in range(max(0, center_x - half), min(size[0], center_x + half)):
                    sample = sums[row * width + column]
                    offset = yy * size[0] + xx
                    sample[0] += covered_values[offset]
                    sample[1] += lit_values[offset]
                    sample[2] += facet_values[offset]
    return bytes(
        255
        if covered == 0 or facets_sum < covered * 0.1 or lit_sum / facets_sum >= 0.5
        else 0
        for covered, lit_sum, facets_sum in sums
    )


def render_preview(layout: SkyLayout, svg: bytes | None) -> bytes:
    """Render a schematic layout with the chosen mask, as a PNG."""
    panels = layout.triangle.panels
    points = [point for panel in panels for point in panel.vertexes]
    left, top = min(p.x for p in points), min(p.y for p in points)
    span_x = max(p.x for p in points) - left
    span_y = max(p.y for p in points) - top
    if span_x <= 0 or span_y <= 0:
        raise ValueError("Layout has no drawable area")
    padding = 16
    scale = 608 / max(span_x, span_y)
    size = (
        max(1, math.ceil(span_x * scale)) + 2 * padding,
        max(1, math.ceil(span_y * scale)) + 2 * padding,
    )
    image = Image.new("RGBA", size)
    lit = _mask_areas(svg)[0] if svg is not None else None
    for panel in panels:
        relative = Panel(
            panel.uuid,
            panel.type,
            panel.angle,
            tuple(Point(p.x - left, p.y - top) for p in panel.vertexes),
        )
        vertices = [
            (p.x * scale + padding, p.y * scale + padding) for p in relative.vertexes
        ]
        polygon = Image.new("L", size)
        ImageDraw.Draw(polygon).polygon(vertices, fill=255)
        ImageDraw.Draw(image).polygon(vertices, fill=(77, 79, 83, 255))
        fill = Image.new("RGB", size, (115, 221, 208))
        drawing = ImageDraw.Draw(fill)
        if panel.type.lower() == "t64":
            x0, y0 = vertices[0]
            hx, hy = (vertices[1][0] - x0) / 8, (vertices[1][1] - y0) / 8
            vx, vy = (vertices[2][0] - x0) / 8, (vertices[2][1] - y0) / 8
            for row in range(8):
                for column in range(8 - row):
                    x, y = x0 + hx * column + vx * row, y0 + hy * column + vy * row
                    p = (x, y)
                    h, v = (x + hx, y + hy), (x + vx, y + vy)
                    drawing.line([p, h, v, p], fill=(59, 115, 112), width=1)
                    if column + row < 7:
                        diagonal = (x + hx + vx, y + hy + vy)
                        drawing.line([h, diagonal, v], fill=(59, 115, 112), width=1)
        if lit is None:
            alpha = polygon
        else:
            a, b, c, d, e, f = _transform(relative, scale, scale, lit.width, lit.height)
            affine = (
                a,
                b,
                c - a * padding - b * padding,
                d,
                e,
                f - d * padding - e * padding,
            )
            projected = lit.transform(
                size, Image.Transform.AFFINE, affine, Image.Resampling.BILINEAR
            )
            alpha = ImageChops.multiply(polygon, projected)
        image.paste(fill, (0, 0), alpha)
        ImageDraw.Draw(image).line(
            vertices + [vertices[0]], fill=(32, 36, 44, 255), width=2
        )
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def render_stream_preview(
    layout: SkyLayout,
    rgb: bytes | None,
    width: int,
    height: int,
    triangle: bool = True,
    source: Grid | None = None,
) -> bytes:
    """Draw a streamed frame on the SKY's panels, as a PNG.

    ``source``: the panels in frame coordinates (an sACN matrix); without
    it the frame lies over the pixel grid as a stream does.
    """
    image = draw_stream_preview(layout, rgb, width, height, triangle, source=source)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _frame_on_panels(
    layout: SkyLayout,
    frame: Image.Image,
    grid: Grid,
    polygons: list[list[tuple[float, float]]],
    inner: tuple[int, int],
    source_grid: Grid | None = None,
) -> Image.Image:
    """Every drawn panel showing the part of the frame the SKY gives it.

    The frame lies over the pixel grid; a panel drawn on ``grid`` is mapped
    affinely onto the same panel there (vertices in the same order, as the
    SKY reports them in both grids).
    """
    source = layout.pixel if source_grid is None else source_grid
    if source_grid is None:
        max_x = max(point.x for panel in source.panels for point in panel.vertexes)
        max_y = max(point.y for panel in source.panels for point in panel.vertexes)
        sx, sy = frame.width / max_x, frame.height / max_y
    else:  # already in frame coordinates
        sx = sy = 1.0
    by_uuid = {panel.uuid: panel for panel in source.panels}
    result = Image.new("RGB", inner)
    for panel, polygon in zip(grid.panels, polygons, strict=True):
        target = by_uuid.get(panel.uuid)
        if target is None:
            continue
        coefficients = _affine(
            polygon, [(point.x * sx, point.y * sy) for point in target.vertexes]
        )
        if coefficients is None:
            continue
        part = frame.transform(
            inner, Image.Transform.AFFINE, coefficients, Image.Resampling.NEAREST
        )
        mask = Image.new("L", inner)
        ImageDraw.Draw(mask).polygon(polygon, fill=255)
        result.paste(part, (0, 0), mask)
    return result


def _affine(
    drawn: list[tuple[float, float]], source: list[tuple[float, float]]
) -> tuple[float, ...] | None:
    """Coefficients mapping drawn positions to source positions (PIL order)."""
    (x0, y0), (x1, y1), (x2, y2) = drawn
    det = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
    if abs(det) < 1e-9:
        return None
    result: list[float] = []
    for k in (0, 1):
        u0, u1, u2 = (point[k] for point in source)
        a = ((u1 - u0) * (y2 - y0) - (u2 - u0) * (y1 - y0)) / det
        b = ((u2 - u0) * (x1 - x0) - (u1 - u0) * (x2 - x0)) / det
        result.extend((a, b, u0 - a * x0 - b * y0))
    return tuple(result)


def draw_stream_preview(
    layout: SkyLayout,
    rgb: bytes | None,
    width: int,
    height: int,
    triangle: bool = True,
    extent: int = 608,
    *,
    source: Grid | None = None,
) -> Image.Image:
    """Draw a streamed frame on the SKY's panels, as a PNG.

    The panels are drawn in the shape of ``triangle`` (true shapes) or the
    pixel grid. What each panel shows is taken as the SKY does with "scale":
    the frame lies over the pixel grid (from its origin to its largest
    coordinates), in both render modes, and every panel shows its part of
    it; without a frame the panels are drawn dark.
    """
    grid = layout.triangle if triangle else layout.pixel
    max_x = max(point.x for panel in grid.panels for point in panel.vertexes)
    max_y = max(point.y for panel in grid.panels for point in panel.vertexes)
    if max_x <= 0 or max_y <= 0:
        raise ValueError("Layout has no drawable area")
    padding = max(4, extent // 38)
    scale = extent / max(max_x, max_y)
    inner = (max(1, math.ceil(max_x * scale)), max(1, math.ceil(max_y * scale)))
    size = (inner[0] + 2 * padding, inner[1] + 2 * padding)
    image = Image.new("RGBA", size)
    shapes = Image.new("L", inner)
    draw = ImageDraw.Draw(shapes)
    polygons = [
        [(point.x * scale, point.y * scale) for point in panel.vertexes]
        for panel in grid.panels
    ]
    for polygon in polygons:
        draw.polygon(polygon, fill=255)
    if rgb is not None and len(rgb) == width * height * 3:
        frame = _frame_on_panels(
            layout,
            Image.frombytes("RGB", (width, height), rgb),
            grid,
            polygons,
            inner,
            source,
        )
    else:
        frame = Image.new("RGB", inner, (24, 24, 24))
    image.paste(frame, (padding, padding), shapes)
    outline = ImageDraw.Draw(image)
    for polygon in polygons:
        outline.polygon(
            [(x + padding, y + padding) for x, y in polygon],
            outline=(70, 70, 70, 255),
            width=2 if extent >= 300 else 1,
        )
    return image


def pixel_cell_map(layout: SkyLayout, grid: Grid, width: int, height: int) -> list[int]:
    """For every pixel of a matrix drawn on ``grid``: its pixel-grid cell.

    The index (``y * width + x`` on ``layout.pixel``) of the cell of the
    pixel grid that shows at the same spot of the same panel, -1 off the
    panels. Lets overlays made on the pixel grid (the clock) appear on an
    sACN matrix where the stream would show them.
    """
    from .sacn import panel_labels  # noqa: PLC0415

    source = layout.pixel
    by_uuid = {panel.uuid: panel for panel in source.panels}
    labels = panel_labels(grid, width, height, (0, 0)).tobytes()
    transforms: list[tuple[float, ...] | None] = []
    for panel in grid.panels:
        target = by_uuid.get(panel.uuid)
        transforms.append(
            None
            if target is None
            else _affine(
                [(float(p.x), float(p.y)) for p in panel.vertexes],
                [(float(p.x), float(p.y)) for p in target.vertexes],
            )
        )
    result = [-1] * (width * height)
    for y in range(height):
        for x in range(width):
            label = labels[y * width + x]
            if not label or (affine := transforms[label - 1]) is None:
                continue
            a, b, c, d, e, f = affine
            cx, cy = x + 0.5, y + 0.5
            px = int(a * cx + b * cy + c)
            py = int(d * cx + e * cy + f)
            if 0 <= px < source.width and 0 <= py < source.height:
                result[y * width + x] = py * source.width + px
    return result
