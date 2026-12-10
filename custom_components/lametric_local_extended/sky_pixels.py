"""Pixel effects of the SKY stream renderer, beyond gradients.

- ``zones``: every panel in its own colour (panels counted left to right)
- ``text``: scrolling text, optionally with an icon of the icon library
- ``level``: equalizer bars following a level (e.g. the volume) and a beat
- ``fireworks``, ``rain``, ``matrix``, ``shooting_stars``: small animations

All draw complete RGB frames for the stream canvas like the gradient effect,
so masks, waves, fading pixels and the clock combine with them.
"""

from __future__ import annotations

import io
import math
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from time import monotonic
from typing import Any

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from .sacn import centre_labels
from .sky_layout import Grid
from .sky_render import SkyEffect

Color = tuple[int, int, int]
BLACK: Color = (0, 0, 0)

# Canvas pixels added around every panel. Each LED cell of a panel shows the
# canvas pixel under its own centre; at tips and corners that pixel often lies
# just outside the drawn panel triangle and stayed dark. Checked on a SKY: with
# 2 pixels every cell lights in its panel's colour.
PANEL_MARGIN = 2


def _colors(value: Any, name: str = "colors") -> list[Color]:
    if not isinstance(value, Sequence) or isinstance(value, str) or not value:
        raise ValueError(f"{name} must be a list of RGB colours")
    out: list[Color] = []
    for item in value:
        if not isinstance(item, Sequence) or len(item) != 3:
            raise ValueError(f"{name} must be a list of RGB colours")
        r, g, b = (max(0, min(255, int(c))) for c in item)
        out.append((r, g, b))
    return out


def _color(value: Any, name: str) -> Color:
    return _colors([value], name)[0]


def _positive(value: Any, name: str) -> float:
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise ValueError(f"{name} must be a positive number")
    return number


def _mix(a: Color, b: Color, share: float) -> Color:
    return (
        round(a[0] + (b[0] - a[0]) * share),
        round(a[1] + (b[1] - a[1]) * share),
        round(a[2] + (b[2] - a[2]) * share),
    )


def _scaled(color: Color, factor: float) -> Color:
    return (
        round(color[0] * factor),
        round(color[1] * factor),
        round(color[2] * factor),
    )


# ---------------------------------------------------------------------------
# zones


def panel_order(grid: Grid) -> list[int]:
    """Panels by position: left to right, top to bottom (by their centre)."""

    def centre(index: int) -> tuple[float, float]:
        points = grid.panels[index].vertexes
        return (
            sum(p.x for p in points) / len(points),
            sum(p.y for p in points) / len(points),
        )

    return sorted(range(len(grid.panels)), key=lambda i: (centre(i)[0], centre(i)[1]))


def _cell_centres(
    poly: Sequence[tuple[float, float]], cells: int
) -> list[tuple[float, float]]:
    """Centres of a panel's LED cells (``cells`` per leg) on the canvas.

    A panel is a right triangle of ``cells`` x ``cells`` square cells cut in
    half along the long side: the full squares and the half squares on the
    long side each show one canvas pixel. Works on a stretched canvas too
    (the triangle is mapped affinely from its right angle).
    """
    corner = next(
        (
            index
            for index in range(3)
            if abs(
                (poly[(index + 1) % 3][0] - poly[index][0])
                * (poly[(index + 2) % 3][0] - poly[index][0])
                + (poly[(index + 1) % 3][1] - poly[index][1])
                * (poly[(index + 2) % 3][1] - poly[index][1])
            )
            < 1e-6 * max(1.0, abs(poly[0][0]) + abs(poly[0][1]))
        ),
        None,
    )
    if corner is None:  # stretched unevenly: the longest side is the long one
        sides = [
            math.dist(poly[(index + 1) % 3], poly[(index + 2) % 3])
            for index in range(3)
        ]
        corner = sides.index(max(sides))
    ax, ay = poly[corner]
    bx, by = poly[(corner + 1) % 3]
    cx, cy = poly[(corner + 2) % 3]
    centres: list[tuple[float, float]] = []
    for i in range(cells):
        for j in range(cells - i):
            u, v = (i + 0.5, j + 0.5) if i + j < cells - 1 else (i + 1 / 3, j + 1 / 3)
            centres.append(
                (
                    ax + (bx - ax) * u / cells + (cx - ax) * v / cells,
                    ay + (by - ay) * u / cells + (cy - ay) * v / cells,
                )
            )
    return centres


def _panel_labels(
    polygons: Sequence[Sequence[tuple[float, float]]],
    width: int,
    height: int,
    cells: Sequence[int] | None = None,
    *,
    seams_right: bool = False,
) -> Image.Image:
    """Panel number (1-based) of every canvas pixel, 0 where no panel lies.

    Every LED cell of a panel shows the canvas pixel under its centre: a pixel
    belongs to the panel with the most cells on it. Pixels only covered by a
    drawn panel follow, then each panel grows by ``PANEL_MARGIN`` pixels into
    pixels no panel has. Where two panels share a pixel along a diagonal, one
    of them shows the other's colour there - the canvas is coarser than the
    cells (checked on a SKY).

    ``seams_right`` (sACN matrix, finer than the cells): the drawn panels
    only, a pixel on a vertical or horizontal panel edge going to the panel
    its centre lies in (checked on a SKY).
    """
    labels = Image.new("L", (width, height), 0)
    draw = ImageDraw.Draw(labels)
    for index, poly in enumerate(polygons):
        draw.polygon(poly, fill=index + 1)
    if seams_right:
        # every matrix pixel has its own LEDs: no votes, and no growing into
        # pixels where no panel lies (they have no LEDs)
        return centre_labels(labels, polygons)
    votes: dict[tuple[int, int], dict[int, int]] = {}
    for index, poly in enumerate(polygons):
        if cells is None or len(poly) != 3:
            continue  # no layout: the whole canvas is one area
        for x, y in _cell_centres(poly, cells[index]):
            pixel = (min(width - 1, max(0, int(x))), min(height - 1, max(0, int(y))))
            tally = votes.setdefault(pixel, {})
            tally[index + 1] = tally.get(index + 1, 0) + 1
    for pixel, tally in votes.items():
        labels.putpixel(pixel, max(tally, key=lambda key: (tally[key], -key)))
    for _ in range(PANEL_MARGIN):
        grown = labels.filter(ImageFilter.MaxFilter(3))
        labels = Image.composite(
            labels, grown, labels.point(lambda value: 255 if value else 0)
        )
    return labels


def _cells_per_side(panel_type: str) -> int:
    """LED cells along a leg of a panel ("t64": 64 half cells -> 8)."""
    digits = "".join(c for c in panel_type if c.isdigit())
    if digits:
        side = math.isqrt(int(digits))
        if side > 0 and side * side == int(digits):
            return side
    return 8


class PanelGeometry:
    """Where the panels lie on the stream canvas (as the SKY stretches it).

    Without a layout the whole canvas counts as one panel. Gives the panels
    left to right, columns of panels, the area they cover, and for every
    canvas column the lowest and highest covered pixel - so effects can
    grow from the bottom of the panels instead of the canvas, and put
    particles only where light is.
    """

    def __init__(
        self,
        grid: Grid | None,
        width: int,
        height: int,
        *,
        seams_right: bool = False,
    ) -> None:
        """Project the panels onto the canvas.

        ``seams_right``: a pixel column on a vertical panel edge belongs to the
        right panel (sACN matrix: there the LED cells sample it).
        """
        self.width, self.height = width, height
        if grid is None or not grid.panels:
            polygons = [[(0.0, 0.0), (width, 0.0), (width, height), (0.0, height)]]
        else:
            points = [p for panel in grid.panels for p in panel.vertexes]
            sx = width / max(1, max(p.x for p in points))
            sy = height / max(1, max(p.y for p in points))
            polygons = [
                [(p.x * sx, p.y * sy) for p in grid.panels[i].vertexes]
                for i in panel_order(grid)
            ]
        self.polygons = polygons
        self.boxes = [
            (
                min(x for x, _ in poly),
                min(y for _, y in poly),
                max(x for x, _ in poly),
                max(y for _, y in poly),
            )
            for poly in polygons
        ]
        # every canvas pixel belongs to at most one panel (1-based, 0 = none);
        # the panels grow by PANEL_MARGIN into the pixels next to them
        if seams_right and grid is not None and grid.panels:
            # drawn in the layout's order (as checked on a SKY), then numbered
            # left to right like the polygons
            order = panel_order(grid)
            drawn = _panel_labels(
                [polygons[order.index(i)] for i in range(len(order))],
                width,
                height,
                seams_right=True,
            )
            table = [0] * 256
            for position, index in enumerate(order):
                table[index + 1] = position + 1
            self.labels = drawn.point(table)
        else:
            self.labels = _panel_labels(
                polygons,
                width,
                height,
                None
                if grid is None or not grid.panels
                else [_cells_per_side(grid.panels[i].type) for i in panel_order(grid)],
            )
        self.coverage = self.labels.point(lambda value: 255 if value else 0)
        self.panel_masks: list[Image.Image] = [
            self.labels.point(lambda value, n=index + 1: 255 if value == n else 0)
            for index in range(len(polygons))
        ]
        cover = list(self.coverage.getdata())
        self.row_widths = [
            sum(1 for x in range(width) if cover[y * width + x]) for y in range(height)
        ]
        self.bottom: list[int | None] = []
        self.top: list[int | None] = []
        for x in range(width):
            ys = [y for y in range(height) if cover[y * width + x]]
            self.bottom.append(max(ys) if ys else None)
            self.top.append(min(ys) if ys else None)
        self.covered_x = [x for x in range(width) if self.bottom[x] is not None]
        # per canvas column: the stretches of light (top, bottom), each panel
        # stack its own - flames rise from the bottom of every stretch
        self.runs: list[list[tuple[int, int]]] = []
        for x in range(width):
            runs: list[tuple[int, int]] = []
            start = None
            for y in range(height + 1):
                lit = y < height and cover[y * width + x]
                if lit and start is None:
                    start = y
                elif not lit and start is not None:
                    runs.append((start, y - 1))
                    start = None
            self.runs.append(runs)
        self.points = [
            (x, y) for x in range(width) for y in range(height) if cover[y * width + x]
        ] or [(width // 2, height // 2)]
        self.columns = self._columns()

    def _columns(self) -> list[tuple[float, float, float, float]]:
        """Panels sharing a vertical band, as boxes (x0, top, x1, bottom)."""
        widths = sorted(box[2] - box[0] for box in self.boxes)
        tolerance = max(1.0, widths[len(widths) // 2] / 2)
        groups: list[list[int]] = []
        for index in sorted(range(len(self.boxes)), key=self._centre_x):
            if (
                groups
                and abs(self._centre_x(index) - self._centre_x(groups[-1][0]))
                <= tolerance
            ):
                groups[-1].append(index)
            else:
                groups.append([index])
        return [
            (
                min(self.boxes[i][0] for i in group),
                min(self.boxes[i][1] for i in group),
                max(self.boxes[i][2] for i in group),
                max(self.boxes[i][3] for i in group),
            )
            for group in groups
        ]

    def _centre_x(self, index: int) -> float:
        box = self.boxes[index]
        return (box[0] + box[2]) / 2

    def clip(self, frame: Image.Image, background: Color) -> Image.Image:
        """Only the panel area of a frame; the rest in the background colour."""
        return Image.composite(
            frame, Image.new("RGB", frame.size, background), self.coverage
        )


class _LayoutEffect(SkyEffect):
    """An effect that follows the panels (the light sets ``grid``)."""

    NEEDS_LAYOUT = True
    # set by the light for an sACN matrix (see PanelGeometry)
    seams_right = False

    @property
    def grid(self) -> Grid | None:
        """The panels of the stream's render mode."""
        return getattr(self, "_grid", None)

    @grid.setter
    def grid(self, value: Grid | None) -> None:
        self._grid = value
        self._geometry: PanelGeometry | None = None

    @property
    def geometry(self) -> PanelGeometry:
        """The panels on this canvas (whole canvas without a layout)."""
        if getattr(self, "_geometry", None) is None:
            self._geometry = PanelGeometry(
                self.grid, self.width, self.height, seams_right=self.seams_right
            )
        assert self._geometry is not None
        return self._geometry


class ZonesEffect(_LayoutEffect):
    """Every panel in its own colour; ``colors`` are used left to right.

    With fewer colours than panels they repeat. New colours fade in over
    ``transition`` seconds. Needs the layout (``grid``), set by the light
    before the first frame.
    """

    OPTIONS = frozenset({"colors", "transition", "cycle", "speed"})
    NEEDS_LAYOUT = True

    def configure(self, options: Mapping[str, Any], *, initial: bool) -> None:
        """Store the colours (faded in) and the transition."""
        if initial:
            if "colors" not in options:
                raise ValueError("The zones effect requires colors")
            self.grid = None
            self._map: Image.Image | None = None
            self._order: list[int] = []
            self.transition = 1.0
            self._from: list[Color] = []
            self._to: list[Color] = []
            self._began = monotonic()
            self.cycle = False  # the colours move on from panel to panel
            self.speed = 1.0  # steps per 2 s while cycling
            self._cycle_began = self._began
        if "cycle" in options:
            self.cycle = bool(options["cycle"])
            self._cycle_began = monotonic()
        if "speed" in options:
            self.speed = _positive(options["speed"], "speed")
        if "transition" in options:
            value = float(options["transition"])
            if not math.isfinite(value) or value < 0:
                raise ValueError("Transition must be a non-negative number")
            self.transition = value
        if "colors" in options:
            colors = _colors(options["colors"])
            now = monotonic()
            self._from = self._current(now) if not initial else colors
            self._to = colors
            self._began = now

    def _current(self, now: float) -> list[Color]:
        if not self._to:
            return []
        share = (
            1.0
            if self.transition <= 0
            else min(1.0, (now - self._began) / self.transition)
        )
        count = max(len(self._from), len(self._to))
        return [
            _mix(self._from[i % len(self._from)], self._to[i % len(self._to)], share)
            for i in range(count)
        ]

    def _panel_map(self) -> Image.Image:
        if self._map is None:
            if self.grid is None:
                raise ValueError("The zones effect requires the SKY layout")
            self._order = panel_order(self.grid)
            # the geometry's panels are already left to right (zone order)
            labels = self.geometry.labels
            self._map = Image.frombytes("P", labels.size, labels.tobytes())
        return self._map

    def render(self, now: float) -> Image.Image:
        """Each panel area in its zone's colour."""
        image = self._panel_map().copy()
        colors = self._current(now)
        palette = [0, 0, 0]
        count = len(colors)
        step, share = 0, 0.0
        if self.cycle and count > 1:
            phase = (now - self._cycle_began) * self.speed / 2
            step, share = int(phase), phase % 1
        for zone in range(len(self._order)):
            here = colors[(zone + step) % count]
            if share:
                here = _mix(here, colors[(zone + step + 1) % count], share)
            palette.extend(here)
        image.putpalette(palette + [0, 0, 0] * (256 - len(palette) // 3))
        return image.convert("RGB")


# ---------------------------------------------------------------------------
# text


TEXT_DIRECTIONS = (
    "left",
    "right",
    "up",
    "down",
    "diagonal_up",
    "diagonal_down",
    "bounce",
)


TEXT_COLOR_MODES = ("letters", "gradient", "cycle")


class TextEffect(_LayoutEffect):
    """Scrolling text with an optional icon in front.

    ``text_direction``: ``left`` (default, right to left), ``right``,
    ``up``, ``down`` (centred, through the canvas from bottom / top),
    ``diagonal_up`` / ``diagonal_down`` (right to left while rising from
    the bottom / sinking from the top) or ``bounce`` (back and forth; a
    text that fits rests in the middle).

    By default it runs through the widest row of panels (where most light
    is in one line); ``text_position`` (0 = top, 1 = bottom) and
    ``text_size`` (share of the canvas height) move and size it.
    """

    OPTIONS = frozenset(
        {
            "text",
            "colors",
            "background",
            "speed",
            "icon_image",
            "text_position",
            "text_size",
            "text_direction",
            "text_color_mode",
        }
    )

    def configure(self, options: Mapping[str, Any], *, initial: bool) -> None:
        """Store text, colours and speed (canvas widths per second)."""
        if initial:
            self.text = ""
            self.color: Color = (255, 255, 255)
            self.colors: list[Color] = [self.color]
            self.background: Color = BLACK
            self.speed = 0.25
            self.icon: Image.Image | None = None
            self.started = monotonic()
            self.text_position: float | None = None  # None: widest row
            self.text_size = 0.5
            self.text_direction = "left"
            # several colours: the letters in turn, a gradient over the text
            # or the whole text changing colour
            self.text_color_mode = "letters"
        if "text_color_mode" in options:
            if options["text_color_mode"] not in TEXT_COLOR_MODES:
                raise ValueError(
                    f"text_color_mode must be one of {', '.join(TEXT_COLOR_MODES)}"
                )
            self.text_color_mode = options["text_color_mode"]
        if "text_direction" in options:
            if options["text_direction"] not in TEXT_DIRECTIONS:
                raise ValueError(
                    f"text_direction must be one of {', '.join(TEXT_DIRECTIONS)}"
                )
            self.text_direction = options["text_direction"]
        for key in ("text_position", "text_size"):
            if key in options:
                value = options[key]
                if value is not None:
                    value = float(value)
                    if not math.isfinite(value) or not 0 <= value <= 1:
                        raise ValueError(f"{key} must be between 0 and 1")
                setattr(self, key, value)
        if not 0.05 <= self.text_size:
            self.text_size = 0.05
        if "text" in options:
            self.text = str(options["text"])[:200]
        if "colors" in options:
            self.colors = _colors(options["colors"])
            self.color = self.colors[0]
        if "background" in options:
            self.background = _color(options["background"], "background")
        if "speed" in options:
            self.speed = _positive(options["speed"], "speed")
        if "icon_image" in options:
            data = options["icon_image"]
            if data is None:
                self.icon = None
            else:
                try:
                    with Image.open(io.BytesIO(data)) as picture:
                        picture.seek(0)
                        self.icon = picture.convert("RGBA")
                except (OSError, ValueError) as error:
                    raise ValueError(f"Icon cannot be read: {error}") from error
        self._strip = self._build_strip()

    def _build_strip(self) -> Image.Image:
        """The text (and icon) as one picture of the canvas height."""
        font = ImageFont.load_default()
        box = [int(v) for v in font.getbbox(self.text or " ")]
        text_w, text_h = max(1, box[2] - box[0]), max(1, box[3] - box[1])
        gap = 2
        icon_w = 8 if self.icon is not None else 0
        height = int(max(text_h, 8))
        strip = Image.new("RGB", (icon_w + gap + text_w, height), self.background)
        if self.icon is not None:
            icon = self.icon.resize((8, 8), Image.Resampling.NEAREST)
            strip.paste(icon, (0, (height - 8) // 2), icon)
        draw = ImageDraw.Draw(strip)
        x0, y0 = icon_w + gap - box[0], (height - text_h) // 2 - box[1]
        if len(self.colors) < 2 or self.text_color_mode == "cycle":
            draw.text((x0, y0), self.text, fill=self.color, font=font)
        else:
            letters = sum(1 for char in self.text if not char.isspace())
            letter = 0
            for index, char in enumerate(self.text):
                if char.isspace():
                    continue
                x = x0 + font.getlength(self.text[:index])
                if self.text_color_mode == "gradient":
                    share = letter / max(1, letters - 1)
                    color = _along(self.colors, share)
                else:  # the letters take the colours in turn
                    color = self.colors[letter % len(self.colors)]
                draw.text((x, y0), char, fill=color, font=font)
                letter += 1
        scale = max(1, round(self.height * self.text_size / height))
        return strip.resize(
            (strip.width * scale, strip.height * scale), Image.Resampling.NEAREST
        )

    def render(self, now: float) -> Image.Image:
        """The strip at its current scroll position."""
        if self.text_color_mode == "cycle" and len(self.colors) > 1:
            # the whole text through the colours (one every 2 s), redrawn
            # only when the shown colour changes
            phase = ((now - self.started) / 2) % len(self.colors)
            index = int(phase)
            share = round((phase - index) * 16) / 16
            color = _mix(
                self.colors[index], self.colors[(index + 1) % len(self.colors)], share
            )
            if color != self.color:
                self.color = color
                self._strip = self._build_strip()
        frame = Image.new("RGB", (self.width, self.height), self.background)
        strip = self._strip
        moved = (now - self.started) * self.speed * self.width
        direction = self.text_direction
        if direction in ("up", "down"):
            travel = strip.height + self.height
            offset = moved % travel
            y = self.height - offset if direction == "up" else offset - strip.height
            frame.paste(strip, ((self.width - strip.width) // 2, round(y)))
            return frame
        if direction == "bounce":
            span = self.width - strip.width  # < 0: wider than the canvas
            x: float
            if span >= 0:
                x = span / 2
            else:
                phase = (moved % (-2 * span)) / -span  # 0..2
                x = span * (phase if phase <= 1 else 2 - phase)
            frame.paste(strip, (round(x), self._row_top()))
            return frame
        travel = strip.width + self.width
        offset = moved % travel
        x = self.width - offset if direction != "right" else offset - strip.width
        if direction in ("diagonal_up", "diagonal_down"):
            share = offset / travel  # 0 entering right .. 1 gone left
            low, high = self.height, -strip.height
            if direction == "diagonal_down":
                low, high = high, low
            y = low + (high - low) * share
            frame.paste(strip, (round(x), round(y)))
            return frame
        frame.paste(strip, (round(x), self._row_top()))
        return frame

    def _row_top(self) -> int:
        """Top of the text: given, or centred on the widest row of panels."""
        free = max(0, self.height - self._strip.height)
        if self.text_position is not None:
            return round(free * self.text_position)
        widths = self.geometry.row_widths
        best_y = max(range(self.height), key=lambda y: widths[y])
        return max(0, min(free, best_y - self._strip.height // 2))


# ---------------------------------------------------------------------------
# level


LEVEL_MODES = ("columns", "panels", "canvas")


class LevelEffect(_LayoutEffect):
    """Equalizer bars around ``level`` (0..1), pulsing with ``bpm``.

    ``level_mode``: ``panels`` (default) - every panel fills from its own
    bottom; ``columns`` - one bar per column of panels, from the bottom of
    its lowest panel to the top of its highest; ``canvas`` - ``bars``
    even bars over the canvas. Home Assistant knows the volume, not the
    sound, so the bars follow the level and a beat rather than the music.
    """

    OPTIONS = frozenset({"colors", "background", "level", "bpm", "bars", "level_mode"})

    def configure(self, options: Mapping[str, Any], *, initial: bool) -> None:
        """Store colours (bottom to top), level, beat and bar count."""
        if initial:
            self.colors: list[Color] = [(0, 220, 80), (255, 200, 0), (255, 20, 0)]
            self.background: Color = BLACK
            self.level = 0.5
            self.bpm = 110.0
            self.bars = 9
            self._heights: list[float] = []
            self._last = monotonic()
            self._rng = random.Random()
            self.level_mode = "panels"
        if "level_mode" in options:
            if options["level_mode"] not in LEVEL_MODES:
                raise ValueError(f"level_mode must be one of {', '.join(LEVEL_MODES)}")
            self.level_mode = options["level_mode"]
        if "colors" in options:
            self.colors = _colors(options["colors"])
        if "background" in options:
            self.background = _color(options["background"], "background")
        if "level" in options:
            value = float(options["level"])
            if not math.isfinite(value) or not 0 <= value <= 1:
                raise ValueError("level must be between 0 and 1")
            self.level = value
        if "bpm" in options:
            self.bpm = _positive(options["bpm"], "bpm")
        if "bars" in options:
            bars = int(options["bars"])
            if not 1 <= bars <= 32:
                raise ValueError("bars must be between 1 and 32")
            self.bars = bars

    def _boxes(self) -> list[tuple[float, float, float, float]]:
        """The bars as boxes (x0, top, x1, bottom)."""
        if self.level_mode == "canvas":
            width = self.width / self.bars
            return [
                (i * width + 1, 0, (i + 1) * width - 2, self.height - 1)
                for i in range(self.bars)
            ]
        if self.level_mode == "panels":
            return list(self.geometry.boxes)
        return list(self.geometry.columns)

    def _color_at(self, share: float) -> Color:
        if len(self.colors) == 1:
            return self.colors[0]
        position = share * (len(self.colors) - 1)
        index = min(int(position), len(self.colors) - 2)
        return _mix(self.colors[index], self.colors[index + 1], position - index)

    def render(self, now: float) -> Image.Image:
        """Bars rising to the beat and falling back softly."""
        dt = max(0.0, min(0.5, now - self._last))
        self._last = now
        beat = (now * self.bpm / 60) % 1
        pulse = math.exp(-5 * beat)
        boxes = self._boxes()
        if len(self._heights) != len(boxes):
            self._heights = [0.0] * len(boxes)
        for i in range(len(boxes)):
            target = (
                self.level * (0.55 + 0.45 * pulse) * (0.6 + 0.4 * self._rng.random())
            )
            current = self._heights[i]
            self._heights[i] = (
                max(target, current - dt * 1.5) if target < current else target
            )
        frame = Image.new("RGB", (self.width, self.height), self.background)
        draw = ImageDraw.Draw(frame)
        for (x0, top, x1, bottom), height in zip(boxes, self._heights, strict=True):
            span = max(1.0, bottom - top)
            steps = round(span * min(1.0, height))
            for step in range(steps + 1):
                y = bottom - step
                draw.line(
                    [(x0, y), (x1, y)], fill=self._color_at(min(1.0, step / span))
                )
        if self.level_mode == "canvas":
            return frame
        return self.geometry.clip(frame, self.background)


# ---------------------------------------------------------------------------
# animations


def _along(colors: list[Color], share: float) -> Color:
    """The colour at ``share`` (0..1) of a gradient through ``colors``."""
    if len(colors) == 1:
        return colors[0]
    place = max(0.0, min(1.0, share)) * (len(colors) - 1)
    index = min(int(place), len(colors) - 2)
    return _mix(colors[index], colors[index + 1], place - index)


@dataclass
class _Particle:
    x: float
    y: float
    vx: float
    vy: float
    life: float
    color: Color
    kind: str = "spark"


class _AnimationEffect(_LayoutEffect):
    """Particles over a background, with fading trails, inside the panels.

    ``density`` (0..1, how many), ``size`` (0..1) and ``wind`` (-1 left ..
    1 right) for the effects that list them in OPTIONS.
    """

    OPTIONS = frozenset({"colors", "background", "speed"})
    TRAIL = 0.80  # brightness kept per 1/30 s

    def configure(self, options: Mapping[str, Any], *, initial: bool) -> None:
        """Store colours, background and speed (1 = normal)."""
        if initial:
            self.colors: list[Color] = [(255, 255, 255)]
            self.background: Color = BLACK
            self.speed = 1.0
            self.density = 0.5
            self.size = 0.5
            self.wind = 0.0
            self._particles: list[_Particle] = []
            self._trail = Image.new("RGB", (self.width, self.height))
            self._last = monotonic()
            self._rng = random.Random()
            self.setup()
        if "colors" in options:
            self.colors = _colors(options["colors"])
        if "background" in options:
            self.background = _color(options["background"], "background")
        if "speed" in options:
            self.speed = _positive(options["speed"], "speed")
        for key in ("density", "size"):
            if key in options:
                value = float(options[key])
                if not math.isfinite(value) or not 0 <= value <= 1:
                    raise ValueError(f"{key} must be between 0 and 1")
                setattr(self, key, value)
        if "wind" in options:
            value = float(options["wind"])
            if not math.isfinite(value) or not -1 <= value <= 1:
                raise ValueError("wind must be between -1 and 1")
            self.wind = value

    @property
    def _sparse(self) -> float:
        """Waiting times by the density (1 at 0.5, 0.1 dense, 1.9 sparse)."""
        return 0.1 + 1.8 * (1 - self.density)

    def _count(self, expected: float) -> int:
        """A whole number around ``expected`` (the rest by chance)."""
        whole = int(expected)
        return whole + (1 if self._rng.random() < expected - whole else 0)

    def setup(self) -> None:
        """Prepare effect-specific state."""

    def step(self, dt: float, now: float) -> None:
        """Move, add and remove particles."""
        raise NotImplementedError

    def draw(self, draw: ImageDraw.ImageDraw, now: float) -> None:
        """Draw the particles onto the trail layer."""
        for p in self._particles:
            draw.point((p.x, p.y), fill=p.color)

    def render(self, now: float) -> Image.Image:
        """Fade the trails, move the particles, put them over the background."""
        dt = max(0.0, min(0.2, now - self._last)) * self.speed
        self._last = now
        keep = round(255 * self.TRAIL ** (dt * 30))
        self._trail = ImageChops.multiply(
            self._trail, Image.new("RGB", self._trail.size, (keep,) * 3)
        )
        self.step(dt, now)
        self.draw(ImageDraw.Draw(self._trail), now)
        background = Image.new("RGB", self._trail.size, self.background)
        return self.geometry.clip(
            ImageChops.lighter(background, self._trail), self.background
        )

    def _random_x(self) -> float:
        """A canvas column with panels."""
        covered = self.geometry.covered_x
        return float(self._rng.choice(covered)) if covered else 0.0


class FireworksEffect(_AnimationEffect):
    """Rockets rise and burst into sparks of the given colours."""

    OPTIONS = frozenset({"colors", "background", "speed", "density", "size"})
    TRAIL = 0.86

    def setup(self) -> None:
        """Nothing in the sky yet."""
        self._next = 0.0

    def step(self, dt: float, now: float) -> None:
        """Launch, fly, burst, fall."""
        self._next -= dt
        if self._next <= 0:
            self._next = self._rng.uniform(0.4, 1.4) * self._sparse
            x = self._random_x()
            bottom = self.geometry.bottom[int(x)] or self.height
            top = self.geometry.top[int(x)] or 0
            rise = max(4.0, (bottom - top) * self._rng.uniform(0.5, 0.9))
            life = self._rng.uniform(0.45, 0.75)
            self._particles.append(
                _Particle(
                    x=x,
                    y=float(bottom),
                    vx=self._rng.uniform(-2, 2),
                    vy=-rise / life,
                    life=life,
                    color=(255, 230, 180),
                    kind="rocket",
                )
            )
        alive: list[_Particle] = []
        gravity = self.height * 0.9
        for p in self._particles:
            p.life -= dt
            p.x += p.vx * dt
            p.y += p.vy * dt
            p.vy += gravity * dt * (0.0 if p.kind == "rocket" else 1.0)
            if p.kind == "rocket" and p.life <= 0:
                color = self._rng.choice(self.colors)
                for _ in range(round(14 + 24 * self.size)):
                    angle = self._rng.uniform(0, 2 * math.pi)
                    power = (
                        self._rng.uniform(0.2, 0.55) * self.height * (0.5 + self.size)
                    )
                    alive.append(
                        _Particle(
                            p.x,
                            p.y,
                            math.cos(angle) * power,
                            math.sin(angle) * power,
                            self._rng.uniform(0.6, 1.2),
                            color,
                        )
                    )
            elif p.life > 0 and -5 < p.x < self.width + 5 and p.y < self.height + 5:
                alive.append(p)
        self._particles = alive

    def draw(self, draw: ImageDraw.ImageDraw, now: float) -> None:
        """Sparks dim as they burn out."""
        for p in self._particles:
            factor = 1.0 if p.kind == "rocket" else max(0.0, min(1.0, p.life))
            draw.point((p.x, p.y), fill=_scaled(p.color, factor))


class RainEffect(_AnimationEffect):
    """Drops falling with short trails (slanting in the wind)."""

    OPTIONS = frozenset({"colors", "background", "speed", "density", "wind"})
    TRAIL = 0.70

    def step(self, dt: float, now: float) -> None:
        """New drops at the top, falling at different speeds."""
        for _ in range(self._count(self.density * 2) if dt else 0):
            self._particles.append(
                _Particle(
                    x=(x := self._random_x()),
                    y=float((self.geometry.top[int(x)] or 0) - 1),
                    vx=self.wind * self.height * 0.8,
                    vy=self._rng.uniform(0.8, 1.6) * self.height,
                    life=10,
                    color=self._rng.choice(self.colors),
                )
            )
        for p in self._particles:
            p.x += p.vx * dt
            p.y += p.vy * dt
        self._particles = [p for p in self._particles if p.y < self.height + 1]


class MatrixEffect(_AnimationEffect):
    """Falling columns of light with a bright head (as in the film)."""

    OPTIONS = frozenset({"colors", "background", "speed", "density", "wind"})
    TRAIL = 0.88

    def setup(self) -> None:
        """One possible stream per column."""
        self._columns: dict[int, _Particle] = {}

    def step(self, dt: float, now: float) -> None:
        """Start streams in free columns; move them down."""
        for x in self.geometry.covered_x[::2]:
            chance = dt * 1.2 * self.density
            if x not in self._columns and self._rng.random() < chance:
                self._columns[x] = _Particle(
                    x,
                    float((self.geometry.top[x] or 0) - 1),
                    self.wind * self.height * 0.5,
                    self._rng.uniform(0.5, 1.1) * self.height,
                    10,
                    self._rng.choice(self.colors),
                )
        for x, p in list(self._columns.items()):
            p.x += p.vx * dt
            p.y += p.vy * dt
            if p.y > self.height + 2:
                del self._columns[x]

    def draw(self, draw: ImageDraw.ImageDraw, now: float) -> None:
        """Bright head, coloured trail."""
        for p in self._columns.values():
            draw.point((p.x, p.y), fill=_mix(p.color, (255, 255, 255), 0.6))
            draw.point((p.x, p.y - 1), fill=p.color)


class ShootingStarsEffect(_AnimationEffect):
    """Twinkling stars with now and then a shooting star."""

    OPTIONS = frozenset({"colors", "background", "speed", "density"})
    TRAIL = 0.82

    def setup(self) -> None:
        """A fixed field of stars."""
        self._stars: list[tuple[float, float, float]] | None = None
        self._next = 1.0

    def configure(self, options: Mapping[str, Any], *, initial: bool) -> None:
        """A new density: a new field of stars."""
        super().configure(options, initial=initial)
        if "density" in options and not initial:
            self._stars = None

    def step(self, dt: float, now: float) -> None:
        """Every few seconds a shooting star."""
        self._next -= dt
        if self._next <= 0:
            self._next = self._rng.uniform(2.0, 6.0) * self._sparse
            self._particles.append(
                _Particle(
                    x=self._rng.uniform(0, self.width * 0.6),
                    y=self._rng.uniform(0, self.height * 0.3),
                    vx=self.width * self._rng.uniform(0.9, 1.4),
                    vy=self.height * self._rng.uniform(0.3, 0.6),
                    life=1.2,
                    color=self._rng.choice(self.colors),
                )
            )
        for p in self._particles:
            p.life -= dt
            p.x += p.vx * dt
            p.y += p.vy * dt
        self._particles = [
            p for p in self._particles if p.life > 0 and p.x < self.width + 2
        ]

    def draw(self, draw: ImageDraw.ImageDraw, now: float) -> None:
        """Twinkle the stars, draw the shooting stars."""
        base = self.colors[0]
        if self._stars is None:
            points = self.geometry.points
            self._stars = [
                (*self._rng.choice(points), self._rng.uniform(0, 2 * math.pi))
                for _ in range(
                    max(4, round(len(points) / 90 * (0.3 + 1.4 * self.density)))
                )
            ]
        for x, y, phase in self._stars:
            twinkle = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(now * 1.7 + phase))
            draw.point((x, y), fill=_scaled(base, twinkle * 0.6))
        super().draw(draw, now)


# ---------------------------------------------------------------------------
# fire


FIRE_PALETTES: dict[str, list[Color]] = {
    "orange": [(90, 0, 0), (220, 30, 0), (255, 120, 0), (255, 220, 120)],
    "red": [(70, 0, 0), (180, 0, 0), (255, 40, 0), (255, 150, 60)],
    # hottest (the base) last: orange tips, blue base like the fireplace
    "blue/orange": [(80, 15, 0), (255, 110, 0), (0, 80, 230), (150, 200, 255)],
    "blue": [(0, 0, 70), (0, 40, 200), (40, 150, 255), (200, 240, 255)],
    "purple": [(40, 0, 70), (130, 0, 200), (230, 60, 255), (255, 200, 255)],
    "green": [(0, 50, 0), (0, 160, 20), (120, 255, 40), (230, 255, 180)],
}


class FireEffect(_LayoutEffect):
    """Flames rising from the bottom of the panels (like a fireplace).

    ``colors``: the flame from its base to its tip (``flame_color`` picks a
    ready palette as the fireplace has them: orange, red, blue/orange, blue,
    purple, green); ``flame_height`` and ``intensity`` 0..1; ``speed``
    (1 = normal); ``background``: the glow behind the flames; ``sparks``
    0..1: embers flying up.
    """

    OPTIONS = frozenset(
        {
            "colors",
            "flame_color",
            "flame_height",
            "intensity",
            "speed",
            "background",
            "sparks",
        }
    )
    CELL = 2  # canvas pixels per heat cell

    def configure(self, options: Mapping[str, Any], *, initial: bool) -> None:
        """Store palette, height, intensity, speed, glow and sparks."""
        if initial:
            self.colors: list[Color] = list(FIRE_PALETTES["orange"])
            self.flame_height = 0.6
            self.intensity = 0.65
            self.speed = 1.0
            self.background: Color = (25, 3, 0)
            self.sparks = 0.3
            self._rng = random.Random()
            self._heat: list[list[float]] | None = None
            self._embers: list[_Particle] = []
            self._last = monotonic()
            self._carry = 0.0
        if "flame_color" in options and options["flame_color"] is not None:
            name = str(options["flame_color"]).lower()
            if name not in FIRE_PALETTES:
                raise ValueError(
                    f"flame_color must be one of {', '.join(FIRE_PALETTES)}"
                )
            self.colors = list(FIRE_PALETTES[name])
        if "colors" in options:
            self.colors = _colors(options["colors"])
        for key in ("flame_height", "intensity", "sparks"):
            if key in options:
                value = float(options[key])
                if not math.isfinite(value) or not 0 <= value <= 1:
                    raise ValueError(f"{key} must be between 0 and 1")
                setattr(self, key, value)
        if "speed" in options:
            self.speed = _positive(options["speed"], "speed")
        if "background" in options:
            self.background = _color(options["background"], "background")

    def _color(self, heat: float) -> Color:
        """Heat 0..1 to a colour: dark, then the palette base to tip."""
        if heat <= 0.02:
            return BLACK
        stops = [BLACK, *self.colors]
        position = min(1.0, heat) * (len(stops) - 1)
        index = min(int(position), len(stops) - 2)
        return _mix(stops[index], stops[index + 1], position - index)

    def _step(self) -> None:
        """One step of the flames (cool, rise, ignite) per heat column."""
        assert self._heat is not None
        for column in self._heat:
            rows = len(column)
            # flame_height: the share of its stretch a flame reaches
            cooling = (0.9 + (1 - self.flame_height) * 2.6) / rows
            for y in range(rows):
                column[y] = max(0.0, column[y] - self._rng.random() * cooling)
            for y in range(rows - 1, 1, -1):
                column[y] = (column[y - 1] + 2 * column[y - 2]) / 3
            if self._rng.random() < self.intensity:
                y = self._rng.randint(0, min(1, rows - 1))
                column[y] = min(1.0, column[y] + self._rng.uniform(0.6, 1.0))

    def render(self, now: float) -> Image.Image:
        """Advance the flames and draw them from each column's panel bottom."""
        geometry = self.geometry
        cell = self.CELL
        if self._heat is None:
            # one heat column per stretch of light, as tall as the stretch
            self._sources = [
                (x, top, bottom)
                for x in range(0, self.width, cell)
                for top, bottom in geometry.runs[x]
                if bottom - top >= 1
            ]
            self._heat = [
                [0.0] * max(2, math.ceil((bottom - top + 1) / cell))
                for _x, top, bottom in self._sources
            ]
        dt = max(0.0, min(0.2, now - self._last))
        self._last = now
        self._carry += dt * 30 * self.speed
        steps = int(self._carry)
        self._carry -= steps
        for _ in range(min(steps, 6)):
            self._step()
        frame = Image.new("RGB", (self.width, self.height), self.background)
        draw = ImageDraw.Draw(frame)
        for (x, top, bottom), column in zip(self._sources, self._heat, strict=True):
            for cy, heat in enumerate(column):
                if heat <= 0.02:
                    continue
                y = bottom - cy * cell
                if y < top:
                    break
                draw.rectangle(
                    [x, max(top, y - cell + 1), x + cell - 1, y],
                    fill=self._color(heat),
                )
        self._move_embers(dt, draw)
        return geometry.clip(frame, self.background)

    def _move_embers(self, dt: float, draw: ImageDraw.ImageDraw) -> None:
        """Embers flying up from the flames, glowing out."""
        if self._rng.random() < self.sparks * dt * 8 and self.geometry.covered_x:
            x = float(self._rng.choice(self.geometry.covered_x))
            bottom = self.geometry.bottom[int(x)] or self.height
            self._embers.append(
                _Particle(
                    x,
                    bottom - self.height * self.flame_height * 0.5,
                    self._rng.uniform(-3, 3),
                    -self._rng.uniform(0.3, 0.7) * self.height,
                    self._rng.uniform(0.6, 1.4),
                    self.colors[-1],
                )
            )
        alive = []
        for p in self._embers:
            p.life -= dt * self.speed
            p.x += p.vx * dt * self.speed
            p.y += p.vy * dt * self.speed
            if p.life > 0 and p.y > 0:
                draw.point((p.x, p.y), fill=_scaled(p.color, min(1.0, p.life)))
                alive.append(p)
        self._embers = alive


PIXEL_EFFECTS: dict[str, type[SkyEffect]] = {
    "zones": ZonesEffect,
    "text": TextEffect,
    "level": LevelEffect,
    "fireworks": FireworksEffect,
    "rain": RainEffect,
    "matrix": MatrixEffect,
    "shooting_stars": ShootingStarsEffect,
    "fire": FireEffect,
}
