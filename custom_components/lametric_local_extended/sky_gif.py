"""Animated pictures (GIF, PNG, WebP) on the SKY's panels.

The ``gif`` effect plays a picture's frames with their own timing:

- ``fit`` ``sprite`` (default): pixel art 1:1 on the LED cells, in the
  largest well-covered block of panels (the picture is made smaller until
  most of it lands on panels); with ``size`` below 1 it gets smaller still
- ``fill``: stretched over all panels
- ``tile``: repeated over all panels at its own size
- ``panels``: a copy in every panel

``background``: colour behind transparent parts; ``speed``: playback speed.
Without a picture a beating pixel heart plays. The light loads the picture
(file, URL or LaMetric icon id given as ``gif``) and hands it over as
``gif_image`` (bytes), so the effect itself never waits for a file.
"""

from __future__ import annotations

import io
import math
import statistics
from collections.abc import Mapping
from time import monotonic
from typing import Any

from PIL import Image, ImageSequence

from .sky_pixels import (
    BLACK,
    Color,
    _cells_per_side,
    _color,
    _LayoutEffect,
    _positive,
)

GIF_FITS = ("sprite", "fill", "tile", "panels", "crop")
MAX_FRAMES = 200
MAX_SIDE = 128  # larger pictures are scaled down first
MIN_COVERAGE = 0.8  # share of a sprite that must land on panels

_HEART = (
    "..XX.XX..",
    ".XXXXXXX.",
    "XXXXXXXXX",
    "XXXXXXXXX",
    ".XXXXXXX.",
    "..XXXXX..",
    "...XXX...",
    "....X....",
)


def builtin_heart() -> list[tuple[Image.Image, float]]:
    """A beating heart in two sizes (frames with their seconds)."""
    big = Image.new("RGBA", (9, 8))
    for y, row in enumerate(_HEART):
        for x, cell in enumerate(row):
            if cell == "X":
                big.putpixel((x, y), (235, 20, 60, 255))
    big.putpixel((2, 1), (255, 160, 180, 255))
    small = Image.new("RGBA", (9, 8))
    small.paste(big.resize((7, 6), Image.Resampling.NEAREST), (1, 1))
    return [(big, 0.15), (small, 0.15), (big, 0.15), (small, 0.6)]


def decode_frames(data: bytes) -> list[tuple[Image.Image, float]]:
    """Frames of a picture as RGBA with their duration in seconds."""
    try:
        picture = Image.open(io.BytesIO(data))
        frames: list[tuple[Image.Image, float]] = []
        for frame in ImageSequence.Iterator(picture):
            duration = frame.info.get("duration", picture.info.get("duration", 100))
            image = frame.convert("RGBA")
            if max(image.size) > MAX_SIDE:
                image.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
            frames.append((image, max(0.02, float(duration or 100) / 1000)))
            if len(frames) >= MAX_FRAMES:
                break
    except (OSError, ValueError, Image.DecompressionBombError) as error:
        raise ValueError(f"The picture cannot be read: {error}") from error
    if not frames:
        raise ValueError("The picture has no frames")
    return frames


MAX_SHEET_SIDE = 4096  # sprite sheets larger than this are refused


def sheet_frames(
    data: bytes, width: int, height: int, seconds: float
) -> list[tuple[Image.Image, float]]:
    """Frames cut from a sprite sheet, row by row, ``seconds`` each.

    Game art often comes as one picture with all frames side by side (e.g.
    on OpenGameArt). Cells that are fully transparent are left out.
    """
    try:
        picture = Image.open(io.BytesIO(data))
        if max(picture.size) > MAX_SHEET_SIDE:
            raise ValueError(f"The sprite sheet is larger than {MAX_SHEET_SIDE} px")
        sheet = picture.convert("RGBA")
    except (OSError, Image.DecompressionBombError) as error:
        raise ValueError(f"The picture cannot be read: {error}") from error
    if width > sheet.width or height > sheet.height:
        raise ValueError("frame_width / frame_height exceed the picture")
    frames: list[tuple[Image.Image, float]] = []
    for top in range(0, sheet.height - height + 1, height):
        for left in range(0, sheet.width - width + 1, width):
            cell = sheet.crop((left, top, left + width, top + height))
            alpha = cell.getchannel("A").getextrema()
            if alpha[1] == 0:
                continue  # empty cell
            if max(cell.size) > MAX_SIDE:
                cell.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.NEAREST)
            frames.append((cell, seconds))
            if len(frames) >= MAX_FRAMES:
                return frames
    if not frames:
        raise ValueError("The sprite sheet has no frames")
    return frames


class GifEffect(_LayoutEffect):
    """Play an animated picture on the panels.

    With ``frame_width`` and ``frame_height`` the picture is a sprite sheet:
    its frames are cut out row by row and shown ``frame_seconds`` each.
    """

    OPTIONS = frozenset(
        {
            "gif",
            "gif_image",
            "fit",
            "background",
            "speed",
            "size",
            "frame_width",
            "frame_height",
            "frame_seconds",
            "crop_x",
            "crop_y",
        }
    )

    def configure(self, options: Mapping[str, Any], *, initial: bool) -> None:
        """Check the options; a new picture or fit is laid out again."""
        if initial:
            self.frames = builtin_heart()
            self.source: str | None = None
            self.fit = "sprite"
            self.background: Color = BLACK
            self.speed = 1.0
            self.size = 1.0
            self._started = monotonic()
            self._placed: dict[int, Image.Image] = {}
            self._data: bytes | None = None
            self.sheet: tuple[int, int] | None = None
            self.frame_seconds = 0.1
            self.crop = [0.5, 0.5]
        for index, key in enumerate(("crop_x", "crop_y")):
            if key in options:
                value = float(options[key])
                if not 0 <= value <= 1:
                    raise ValueError(f"{key} must be between 0 and 1")
                self.crop[index] = value
        sheet_changed = False
        for key in ("frame_width", "frame_height"):
            if key in options and options[key] is not None:
                value = int(options[key])
                if not 1 <= value <= MAX_SHEET_SIDE:
                    raise ValueError(f"{key} must be between 1 and {MAX_SHEET_SIDE}")
        if "frame_width" in options or "frame_height" in options:
            width = options.get("frame_width", self.sheet[0] if self.sheet else None)
            height = options.get("frame_height", self.sheet[1] if self.sheet else None)
            if width is None and height is None:
                self.sheet = None
            else:
                self.sheet = (int(width or height), int(height or width))
            sheet_changed = True
        if "frame_seconds" in options:
            self.frame_seconds = _positive(options["frame_seconds"], "frame_seconds")
            sheet_changed = True
        if "gif_image" in options:
            self._data = options["gif_image"] or None
            sheet_changed = True
        if sheet_changed:
            if self._data is None:
                self.frames = builtin_heart()
            elif self.sheet is not None:
                self.frames = sheet_frames(self._data, *self.sheet, self.frame_seconds)
            else:
                self.frames = decode_frames(self._data)
            self._started = monotonic()
        if "gif" in options:  # the source as given (the light loads it)
            self.source = None if options["gif"] is None else str(options["gif"])
        if "fit" in options:
            if options["fit"] not in GIF_FITS:
                raise ValueError(f"fit must be one of {', '.join(GIF_FITS)}")
            self.fit = options["fit"]
        if "background" in options:
            self.background = _color(options["background"], "background")
        if "speed" in options:
            self.speed = _positive(options["speed"], "speed")
        if "size" in options:
            size = float(options["size"])
            if not 0.05 <= size <= 1:
                raise ValueError("size must be between 0.05 and 1")
            self.size = size
        self._placed = {}

    @_LayoutEffect.grid.setter  # type: ignore[attr-defined, untyped-decorator]
    def grid(self, value: Any) -> None:
        """New panels: lay the frames out again."""
        _LayoutEffect.grid.fset(self, value)  # type: ignore[attr-defined]
        self._placed = {}
        self.__dict__.pop("_boxes", None)

    @property
    def cell(self) -> tuple[float, float]:
        """Canvas pixels per LED cell (x, y) as the SKY stretches the canvas.

        A grid unit is a cell on the pixel grid (8 per panel leg); the
        triangle grid of an sACN matrix has more units per leg.
        """
        grid = self.grid
        if grid is None or not grid.panels:
            return 1.0, 1.0
        points = [p for panel in grid.panels for p in panel.vertexes]
        # most panels lie straight; turned ones may be drawn smaller
        units = max(
            1.0,
            statistics.median(
                _leg(panel) / _cells_per_side(panel.type) for panel in grid.panels
            ),
        )
        return (
            self.width / max(1, max(p.x for p in points)) * units,
            self.height / max(1, max(p.y for p in points)) * units,
        )

    def sprite_box(self, picture_size: tuple[int, int]) -> tuple[int, int, int, int]:
        """Where a sprite goes: (x, y, width, height) on the canvas.

        Starting at its own size in LED cells (never larger than the panels'
        extent), the sprite shrinks until at least MIN_COVERAGE of it lands
        on panels at the best position.
        """
        cx, cy = self.cell
        coverage = self.geometry.coverage
        cover = list(coverage.getdata())
        w, h = self.width, self.height
        # summed-area table of the covered pixels
        table = [[0] * (w + 1) for _ in range(h + 1)]
        for y in range(h):
            run = 0
            for x in range(w):
                run += 1 if cover[y * w + x] else 0
                table[y + 1][x + 1] = table[y][x + 1] + run

        def covered(x: int, y: int, bw: int, bh: int) -> int:
            return (
                table[y + bh][x + bw]
                - table[y][x + bw]
                - table[y + bh][x]
                + table[y][x]
            )

        pw, ph = picture_size
        scale = min(1.0, w / (pw * cx), h / (ph * cy)) * self.size
        best: tuple[int, int, int, int] | None = None
        while scale > 0.05:
            bw = max(1, min(w, round(pw * cx * scale)))
            bh = max(1, min(h, round(ph * cy * scale)))
            area = bw * bh
            top = (-1.0, 0, 0)
            for y in range(h - bh + 1):
                for x in range(w - bw + 1):
                    share = covered(x, y, bw, bh) / area
                    if share > top[0]:
                        top = (share, x, y)
            if best is None:
                best = (top[1], top[2], bw, bh)
            if top[0] >= MIN_COVERAGE:
                return top[1], top[2], bw, bh
            scale *= 0.85
        assert best is not None
        return best

    def _place(self, index: int) -> Image.Image:
        """Frame ``index`` laid out on the canvas (cached)."""
        if index in self._placed:
            return self._placed[index]
        picture = self.frames[index][0]
        canvas = Image.new("RGBA", (self.width, self.height), (*self.background, 255))
        geometry = self.geometry
        if picture.size == (self.width, self.height) and self.fit != "panels":
            # made for exactly this canvas (e.g. the sACN matrix): 1:1
            canvas.alpha_composite(picture)
        elif self.fit == "fill":
            x0, y0, x1, y1 = _bounds(geometry.boxes, self.width, self.height)
            canvas.alpha_composite(
                picture.resize((x1 - x0, y1 - y0), Image.Resampling.NEAREST), (x0, y0)
            )
        elif self.fit == "tile":
            cx, cy = self.cell
            size = (
                max(1, round(picture.width * cx * self.size)),
                max(1, round(picture.height * cy * self.size)),
            )
            tile = picture.resize(size, Image.Resampling.NEAREST)
            for y in range(0, self.height, size[1]):
                for x in range(0, self.width, size[0]):
                    canvas.alpha_composite(tile, (x, y))
        elif self.fit == "crop":
            # at its own size (1 picture pixel = 1 LED cell, times size); the
            # part at crop_x / crop_y (0 = left / top, 0.5 = middle) over the
            # panels
            cx, cy = self.cell
            size = (
                max(1, round(picture.width * cx * self.size)),
                max(1, round(picture.height * cy * self.size)),
            )
            x0, y0, x1, y1 = _bounds(geometry.boxes, self.width, self.height)
            _composite(
                canvas,
                picture.resize(size, Image.Resampling.NEAREST),
                round(x0 + (x1 - x0 - size[0]) * self.crop[0]),
                round(y0 + (y1 - y0 - size[1]) * self.crop[1]),
            )
        elif self.fit == "panels":
            for poly, (left, top, right, bottom) in zip(
                geometry.polygons, geometry.boxes, strict=True
            ):
                # triangles: a smaller copy around the centre of gravity
                share = 0.75 if len(poly) > 3 else 0.5
                side = max(
                    1, round(min(right - left, bottom - top) * share * self.size)
                )
                mx = sum(x for x, _ in poly) / len(poly)
                my = sum(y for _, y in poly) / len(poly)
                small = picture.resize((side, side), Image.Resampling.NEAREST)
                canvas.alpha_composite(
                    small, (round(mx - side / 2), round(my - side / 2))
                )
        else:
            x, y, bw, bh = self._sprite_box_cached(picture.size)
            canvas.alpha_composite(
                picture.resize((bw, bh), Image.Resampling.NEAREST), (x, y)
            )
        frame = geometry.clip(canvas.convert("RGB"), self.background)
        self._placed[index] = frame
        return frame

    def _sprite_box_cached(self, size: tuple[int, int]) -> tuple[int, int, int, int]:
        key = ("box", size, self.size)
        cache: dict[Any, tuple[int, int, int, int]] = self.__dict__.setdefault(
            "_boxes", {}
        )
        if key not in cache:
            cache[key] = self.sprite_box(size)
        return cache[key]

    def render(self, now: float) -> Image.Image:
        """The frame for this moment, by the picture's own timing."""
        total = sum(duration for _, duration in self.frames)
        position = ((now - self._started) * self.speed) % total
        for index, (_, duration) in enumerate(self.frames):
            if position < duration:
                return self._place(index)
            position -= duration
        return self._place(len(self.frames) - 1)


def _leg(panel: Any) -> float:
    """Length of a panel's shortest side (a leg of a triangle)."""
    points = [(p.x, p.y) for p in panel.vertexes]
    return min(
        math.dist(a, b) for a, b in zip(points, points[1:] + points[:1], strict=True)
    )


def _composite(canvas: Image.Image, picture: Image.Image, x: int, y: int) -> None:
    """Lay ``picture`` on ``canvas`` at (x, y); parts outside are cut off."""
    left, top = max(0, -x), max(0, -y)
    right = min(picture.width, canvas.width - x)
    bottom = min(picture.height, canvas.height - y)
    if right > left and bottom > top:
        canvas.alpha_composite(
            picture.crop((left, top, right, bottom)), (x + left, y + top)
        )


def _bounds(
    boxes: list[tuple[float, float, float, float]], width: int, height: int
) -> tuple[int, int, int, int]:
    """The canvas rectangle around all panels."""
    return (
        max(0, int(min(b[0] for b in boxes))),
        max(0, int(min(b[1] for b in boxes))),
        min(width, round(max(b[2] for b in boxes))),
        min(height, round(max(b[3] for b in boxes))),
    )
