"""8x8 pixel flags for the Clock face icon and the GIFs of the SKY.

Drawn from simple shapes (stripes, crosses, triangles, discs) in the colours
of the country and pride presets, so at 8x8 they look like the flag; small
emblems become a dot or are left out. Stored on the SKY as PNG images.
"""

from __future__ import annotations

import base64
import math
import struct
import zlib
from collections.abc import Callable
from functools import cache

from .color_presets import COUNTRY_PRESETS, PRIDE_PRESETS, plain_name

SIZE = 8
Color = int | str  # index into the preset's colours, or "#rrggbb"


class Flag:
    """An 8x8 canvas in a preset's colours."""

    def __init__(self, colors: tuple[str, ...]) -> None:
        self.colors = colors
        self.px = [[colors[0]] * SIZE for _ in range(SIZE)]

    def col(self, color: Color) -> str:
        return self.colors[color] if isinstance(color, int) else color

    def set(self, x: int, y: int, color: Color) -> None:
        if 0 <= x < SIZE and 0 <= y < SIZE:
            self.px[y][x] = self.col(color)

    def rect(self, color: Color, x0: int, y0: int, x1: int, y1: int) -> Flag:
        """Fill x0..x1-1, y0..y1-1."""
        for y in range(y0, y1):
            for x in range(x0, x1):
                self.set(x, y, color)
        return self

    @staticmethod
    def _sizes(weights: list[float]) -> list[int]:
        total = sum(weights)
        exact = [SIZE * w / total for w in weights]
        sizes = [max(1, int(e)) for e in exact]
        while sum(sizes) < SIZE:  # largest remainders first
            i = max(range(len(sizes)), key=lambda k: exact[k] - sizes[k])
            sizes[i] += 1
        while sum(sizes) > SIZE:
            i = max(range(len(sizes)), key=lambda k: sizes[k] - exact[k])
            sizes[i] -= 1
        return sizes

    def h(self, *colors: Color, w: tuple[float, ...] | None = None) -> Flag:
        """Horizontal stripes, top to bottom."""
        y = 0
        for color, size in zip(
            colors, self._sizes(list(w or [1] * len(colors))), strict=True
        ):
            self.rect(color, 0, y, SIZE, y + size)
            y += size
        return self

    def v(self, *colors: Color, w: tuple[float, ...] | None = None) -> Flag:
        """Vertical stripes, left to right."""
        x = 0
        for color, size in zip(
            colors, self._sizes(list(w or [1] * len(colors))), strict=True
        ):
            self.rect(color, x, 0, x + size, SIZE)
            x += size
        return self

    def disc(self, color: Color, cx: float, cy: float, r: float) -> Flag:
        """Filled circle (centre in pixel coordinates, 4/4 = middle)."""
        for y in range(SIZE):
            for x in range(SIZE):
                if (x + 0.5 - cx) ** 2 + (y + 0.5 - cy) ** 2 <= r * r:
                    self.set(x, y, color)
        return self

    def tri(self, color: Color, depth: float, top: int = 0, bottom: int = SIZE) -> Flag:
        """Triangle from the hoist (left edge) pointing right."""
        half = (bottom - top) / 2
        mid = top + half
        for y in range(top, bottom):
            width = depth * (1 - abs(y + 0.5 - mid) / half)
            for x in range(round(width)):
                self.set(x, y, color)
        return self

    def nordic(self, color: Color, inner: Color | None = None) -> Flag:
        """Scandinavian cross, shifted to the hoist."""
        if inner is None:
            return self.rect(color, 2, 0, 4, SIZE).rect(color, 0, 3, SIZE, 5)
        self.rect(color, 1, 0, 4, SIZE).rect(color, 0, 2, SIZE, 5)
        return self.rect(inner, 2, 0, 3, SIZE).rect(inner, 0, 3, SIZE, 4)

    def plus(self, color: Color, inset: int = 1) -> Flag:
        """Centred cross (Switzerland, Georgia)."""
        self.rect(color, 3, inset, 5, SIZE - inset)
        return self.rect(color, inset, 3, SIZE - inset, 5)

    def diag(self, color: Color, half: float = 1.0, rising: bool = True) -> Flag:
        """Band along a diagonal (rising: bottom left to top right)."""
        for y in range(SIZE):
            for x in range(SIZE):
                d = (x + y - (SIZE - 1)) if rising else (x - y)
                if abs(d) <= half:
                    self.set(x, y, color)
        return self

    def below(self, color: Color, rising: bool = True) -> Flag:
        """Fill the triangle below the diagonal."""
        for y in range(SIZE):
            for x in range(SIZE):
                d = (x + y - (SIZE - 1)) if rising else (y - x)
                if d > 0:
                    self.set(x, y, color)
        return self

    def dots(self, color: Color, *points: tuple[int, int]) -> Flag:
        for x, y in points:
            self.set(x, y, color)
        return self

    def star(self, color: Color, x: int = 3, y: int = 3) -> Flag:
        """A small star (2x2 with points) around x..x+1, y..y+1."""
        self.rect(color, x, y, x + 2, y + 2)
        return self.dots(color, (x, y - 1), (x + 1, y + 2), (x - 1, y + 1), (x + 2, y))

    def border(self, color: Color) -> Flag:
        self.rect(color, 0, 0, SIZE, 1).rect(color, 0, SIZE - 1, SIZE, SIZE)
        return self.rect(color, 0, 0, 1, SIZE).rect(color, SIZE - 1, 0, SIZE, SIZE)

    def art(self, *rows: str) -> Flag:
        """Pixels from 8 rows: digits = preset colours, w/k = white/black,
        "." = keep."""
        for y, row in enumerate(rows):
            for x, char in enumerate(row):
                if char.isdigit():
                    self.set(x, y, int(char))
                elif char in "wk":
                    self.set(x, y, WHITE if char == "w" else BLACK)
        return self

    def union(self, x1: int = SIZE, y1: int = SIZE) -> Flag:
        """Union flag in the area 0..x1, 0..y1 (blue, white, red)."""
        blue, white, red = "#012169", "#ffffff", "#c8102e"
        self.rect(blue, 0, 0, x1, y1)
        for i in range(min(x1, y1)):
            self.set(i, i, white)
            self.set(x1 - 1 - i, i, white)
        cx, cy = x1 // 2, y1 // 2
        self.rect(white, cx - 1, 0, cx + 1, y1).rect(white, 0, cy - 1, x1, cy + 1)
        if x1 >= 6:
            return self.rect(red, cx - 1, 0, cx + 1, y1).rect(
                red, 0, cy - 1, x1, cy + 1
            )
        return self.rect(red, cx - 1, 0, cx, y1).rect(red, 0, cy - 1, x1, cy)

    def stripes(self, a: Color, b: Color, rows: int = SIZE) -> Flag:
        """Alternating one-pixel stripes from the top."""
        for y in range(rows):
            self.rect(a if y % 2 == 0 else b, 0, y, SIZE, y + 1)
        return self


WHITE, BLACK, YELLOW, RED = "#ffffff", "#000000", "#fcd116", "#ce1126"

# Country (as in the preset name) -> drawing; colours are the preset's
DRAW: dict[str, Callable[[Flag], object]] = {
    "Afghanistan": lambda f: f.v(0, 1, 2),
    "Albania": lambda f: f.h(0).rect(1, 2, 2, 6, 6).dots(0, (2, 2), (5, 2)),
    "Algeria": lambda f: f.v(0, 1).disc(2, 4, 4, 2.2).disc(1, 4.6, 4, 1.6),
    "Andorra": lambda f: f.v(0, 1, 2, w=(1, 1.1, 1)),
    "Angola": lambda f: f.h(0, 1).disc(2, 4, 4, 1.4),
    "Antigua and Barbuda": lambda f: f.art(
        "01111110",
        "01144110",
        "00144100",
        "00122100",
        "00122100",
        "00033000",
        "00033000",
        "00000000",
    ),
    "Argentina": lambda f: f.h(0, 1, 2).disc("#f6b40e", 4, 4, 1.2),
    "Armenia": lambda f: f.h(0, 1, 2),
    "Australia": lambda f: f.h(0).union(4, 4).dots(1, (2, 6), (6, 2), (5, 5), (7, 4)),
    "Austria": lambda f: f.h(0, 1, 2),
    "Azerbaijan": lambda f: f.h(0, 1, 2).dots(WHITE, (3, 3), (3, 4), (4, 3), (4, 4)),
    "Bahamas": lambda f: f.h(0, 1, 0).tri(2, 4),
    "Bahrain": lambda f: (
        f.h(0).rect(1, 0, 0, 2, 8).dots(1, (2, 1), (2, 3), (2, 5), (2, 7))
    ),
    "Bangladesh": lambda f: f.h(0).disc(1, 3.6, 4, 2.2),
    "Barbados": lambda f: f.v(0, 1, 0).rect(2, 3, 2, 5, 6).dots(1, (3, 6), (4, 6)),
    "Belarus": lambda f: f.h(0, 1, w=(2, 1)).rect(2, 0, 0, 1, 8),
    "Belgium": lambda f: f.v(0, 1, 2),
    "Belize": lambda f: f.h(1, 0, 1, w=(1, 6, 1)).disc(2, 4, 4, 2),
    "Benin": lambda f: f.h(1, 2).rect(0, 0, 0, 3, 8),
    "Bhutan": lambda f: f.below(1).diag(2, 0.5).dots(2, (3, 3)),
    "Bolivia": lambda f: f.h(0, 1, 2),
    "Bosnia and Herzegovina": lambda f: (
        f.h(0)
        .below(1, rising=False)
        .rect(0, 6, 0, 8, 8)
        .dots(2, (2, 0), (3, 1), (4, 2), (5, 3), (6, 4))
    ),
    "Botswana": lambda f: f.h(0, 1, 2, 1, 0, w=(3, 0.5, 1, 0.5, 3)),
    "Brazil": lambda f: (
        f.h(0)
        .rect(1, 2, 2, 6, 6)
        .dots(1, (1, 3), (1, 4), (6, 3), (6, 4), (3, 1), (4, 1), (3, 6), (4, 6))
        .disc(2, 4, 4, 1.3)
    ),
    "Brunei": lambda f: (
        f.h(0)
        .diag(1, 0.6, rising=False)
        .diag(2, 0.6, rising=False)
        .dots(1, (1, 0), (2, 1), (3, 2), (5, 4), (6, 5), (7, 6))
        .disc(3, 4, 4, 1)
    ),
    "Bulgaria": lambda f: f.h(0, 1, 2),
    "Burkina Faso": lambda f: f.h(0, 1).star(2, 3, 3),
    "Burundi": lambda f: f.art(
        "11000011",
        "21100112",
        "22111122",
        "22100122",
        "22100122",
        "22111122",
        "21100112",
        "11000011",
    ),
    "Cabo Verde": lambda f: (
        f.h(0)
        .rect(1, 0, 4, 8, 6)
        .rect(2, 0, 5, 8, 6)
        .dots(3, (2, 3), (2, 6), (1, 5), (3, 5))
    ),
    "Cambodia": lambda f: f.h(0, 1, 0, w=(1, 2, 1)).rect(2, 3, 3, 5, 5),
    "Cameroon": lambda f: f.v(0, 1, 2).star(2, 3, 3),
    "Canada": lambda f: (
        f.v(0, 1, 2, w=(1, 2, 1)).rect(0, 3, 2, 5, 6).dots(0, (2, 3), (5, 3))
    ),
    "Central African Republic": lambda f: (
        f.h(0, 1, 2, 3).rect(4, 3, 0, 5, 8).dots(3, (1, 0))
    ),
    "Chad": lambda f: f.v(0, 1, 2),
    "Chile": lambda f: f.h(0, 1).rect(2, 0, 0, 3, 4).dots(0, (1, 1)),
    "China": lambda f: f.h(0).star(1, 1, 1).dots(1, (4, 0), (5, 2), (4, 4)),
    "Colombia": lambda f: f.h(0, 1, 2, w=(2, 1, 1)),
    "Comoros": lambda f: f.h(0, 1, 2, 3).tri(4, 4).dots(WHITE, (1, 3), (1, 4)),
    "Congo": lambda f: f.h(0).below(2).diag(1, 0.9),
    "Costa Rica": lambda f: f.h(0, 1, 2, 1, 0, w=(1, 1, 2, 1, 1)),
    "Côte d'Ivoire": lambda f: f.v(0, 1, 2),
    "Croatia": lambda f: (
        f.h(0, 1, 2).rect(0, 3, 2, 5, 6).dots(1, (3, 2), (4, 3), (3, 4), (4, 5))
    ),
    "Cuba": lambda f: (
        f.stripes(0, 1, 8).h(0, 1, 0, 1, 0).tri(2, 4).dots(1, (1, 3), (1, 4))
    ),
    "Cyprus": lambda f: f.h(0).rect(1, 2, 2, 6, 4).dots(2, (3, 5), (4, 5)),
    "Czechia": lambda f: f.h(0, 1).tri(2, 4),
    "Democratic Republic of the Congo": lambda f: (
        f.h(0).diag(1, 1.4).diag(2, 0.7).star(1, 1, 1)
    ),
    "Denmark": lambda f: f.h(0).nordic(1),
    "Djibouti": lambda f: f.h(0, 1).tri(2, 4).dots(3, (1, 3), (1, 4)),
    "Dominica": lambda f: (
        f.h(0)
        .rect(1, 3, 0, 5, 8)
        .rect(1, 0, 3, 8, 5)
        .rect(2, 4, 0, 5, 8)
        .rect(2, 0, 4, 8, 5)
        .disc(4, 4, 4, 1.5)
    ),
    "Dominican Republic": lambda f: (
        f.rect(0, 0, 0, 4, 4)
        .rect(2, 4, 0, 8, 4)
        .rect(2, 0, 4, 4, 8)
        .rect(0, 4, 4, 8, 8)
        .plus(1, 0)
    ),
    "Ecuador": lambda f: f.h(0, 1, 2, w=(2, 1, 1)).dots("#6f4e37", (3, 3), (4, 3)),
    "Egypt": lambda f: f.h(0, 1, 2).dots("#c09300", (3, 3), (4, 3), (3, 4), (4, 4)),
    "El Salvador": lambda f: f.h(0, 1, 2).dots(
        "#ffcc00", (3, 3), (4, 3), (3, 4), (4, 4)
    ),
    "Equatorial Guinea": lambda f: f.h(0, 1, 2).tri(3, 3),
    "Eritrea": lambda f: f.h(0, 2).tri(1, 8).disc(3, 2.2, 4, 1),
    "Estonia": lambda f: f.h(0, 1, 2),
    "Eswatini": lambda f: (
        f.h(0, 1, 2, 1, 0, w=(1.5, 0.5, 4, 0.5, 1.5))
        .rect(4, 2, 3, 4, 5)
        .rect(3, 4, 3, 6, 5)
    ),
    "Ethiopia": lambda f: (
        f.h(0, 1, 2).disc(3, 4, 4, 2.2).dots(1, (3, 3), (4, 4), (3, 4), (4, 3))
    ),
    "European Union": lambda f: f.h(0).dots(
        1,
        (3, 1),
        (4, 1),
        (2, 2),
        (5, 2),
        (1, 3),
        (6, 3),
        (1, 4),
        (6, 4),
        (2, 5),
        (5, 5),
        (3, 6),
        (4, 6),
    ),
    "Fiji": lambda f: (
        f.h(0).union(4, 4).rect(3, 5, 4, 7, 7).dots(WHITE, (5, 4), (6, 4))
    ),
    "Finland": lambda f: f.h(0).nordic(1),
    "France": lambda f: f.v(0, 1, 2),
    "Gabon": lambda f: f.h(0, 1, 2),
    "Gambia": lambda f: f.h(0, 1, 2, 1, 3, w=(3, 0.5, 1.5, 0.5, 3)),
    "Georgia": lambda f: f.h(0).plus(1, 0).dots(1, (1, 1), (6, 1), (1, 6), (6, 6)),
    "Germany": lambda f: f.h(0, 1, 2),
    "Ghana": lambda f: f.h(0, 1, 2).star(3, 3, 3),
    "Greece": lambda f: (
        f.stripes(0, 1).rect(0, 0, 0, 4, 4).rect(1, 1, 0, 2, 4).rect(1, 0, 1, 4, 2)
    ),
    "Grenada": lambda f: f.art(
        "00000000",
        "01111110",
        "02111120",
        "02200220",
        "02200220",
        "02111120",
        "01111110",
        "00000000",
    ),
    "Guatemala": lambda f: f.v(0, 1, 2).dots("#6c9f3f", (3, 4), (4, 4)),
    "Guinea": lambda f: f.v(0, 1, 2),
    "Guinea-Bissau": lambda f: f.h(1, 2).rect(0, 0, 0, 3, 8).dots(3, (1, 3), (1, 4)),
    "Guyana": lambda f: f.h(0).tri(1, 8).tri(3, 4, 1, 7).tri(4, 3, 1, 7),
    "Haiti": lambda f: f.h(0, 1).rect(2, 3, 3, 5, 5),
    "Honduras": lambda f: f.h(0, 1, 2).dots(0, (3, 4), (4, 4)),
    "Hungary": lambda f: f.h(0, 1, 2),
    "Iceland": lambda f: f.h(0).nordic(1, 2),
    "India": lambda f: f.h(0, 1, 2).dots("#000080", (3, 3), (4, 3), (3, 4), (4, 4)),
    "Indonesia": lambda f: f.h(0, 1),
    "Iran": lambda f: f.h(0, 1, 2).dots(2, (3, 3), (4, 3), (3, 4), (4, 4)),
    "Iraq": lambda f: f.h(0, 1, 2).dots(3, (2, 3), (3, 4), (4, 3), (5, 4)),
    "Ireland": lambda f: f.v(0, 1, 2),
    "Israel": lambda f: (
        f.h(0)
        .rect(1, 0, 1, 8, 2)
        .rect(1, 0, 6, 8, 7)
        .dots(1, (3, 3), (4, 3), (3, 4), (4, 4))
    ),
    "Italy": lambda f: f.v(0, 1, 2),
    "Jamaica": lambda f: f.art(
        "10000001",
        "21000012",
        "22100122",
        "22211222",
        "22211222",
        "22100122",
        "21000012",
        "10000001",
    ),
    "Japan": lambda f: f.h(0).disc(1, 4, 4, 2.2),
    "Jordan": lambda f: f.h(0, 1, 2).tri(3, 4).dots(WHITE, (1, 4)),
    "Kazakhstan": lambda f: f.h(0).disc(1, 4.5, 3.5, 1.5).rect(1, 0, 0, 1, 8),
    "Kenya": lambda f: (
        f.h(0, 2, 1, 2, 2, w=(2.5, 0.5, 2, 0.5, 2.5))
        .rect(1, 3, 1, 5, 7)
        .rect(0, 3, 3, 5, 5)
    ),
    "Kiribati": lambda f: f.h(0, 2, 3, 2, 3, w=(4, 1, 1, 1, 1)).disc(1, 4, 4, 1.5),
    "Kosovo": lambda f: (
        f.h(0).rect(1, 2, 3, 6, 6).dots(2, (2, 1), (3, 1), (4, 1), (5, 1))
    ),
    "Kuwait": lambda f: f.h(0, 1, 2).rect(3, 0, 0, 2, 8).tri(3, 4),
    "Kyrgyzstan": lambda f: f.h(0).disc(1, 4, 4, 2),
    "Laos": lambda f: f.h(0, 1, 0, w=(1, 2, 1)).disc(2, 4, 4, 1.4),
    "Latvia": lambda f: f.h(0, 1, 2, w=(2, 1, 2)),
    "Lebanon": lambda f: (
        f.h(0, 1, 2, w=(1, 2, 1))
        .rect("#00a651", 3, 2, 5, 6)
        .dots("#00a651", (2, 4), (5, 4))
    ),
    "Lesotho": lambda f: f.h(0, 1, 2, w=(3, 3, 2)).dots(
        3, (3, 3), (4, 3), (2, 4), (5, 4)
    ),
    "Liberia": lambda f: f.stripes(0, 1).rect(2, 0, 0, 4, 4).star(1, 1, 1),
    "Libya": lambda f: f.h(0, 1, 2, w=(1, 2, 1)).dots(3, (3, 3), (3, 4), (4, 4)),
    "Liechtenstein": lambda f: f.h(0, 1).dots(2, (1, 1), (2, 1), (1, 2), (2, 2)),
    "Lithuania": lambda f: f.h(0, 1, 2),
    "Luxembourg": lambda f: f.h(0, 1, 2),
    "Madagascar": lambda f: f.h(1, 2).rect(0, 0, 0, 3, 8),
    "Malawi": lambda f: f.h(0, 1, 2).dots(1, (2, 2), (3, 1), (4, 1), (5, 2)),
    "Malaysia": lambda f: f.stripes(0, 1).rect(2, 0, 0, 4, 4).disc(3, 2, 2, 1.1),
    "Maldives": lambda f: (
        f.h(0).rect(1, 1, 1, 7, 7).disc(2, 4.2, 4, 1.6).disc(1, 4.8, 4, 1.2)
    ),
    "Mali": lambda f: f.v(0, 1, 2),
    "Malta": lambda f: f.v(0, 1).dots("#a0a0a0", (1, 1)),
    "Marshall Islands": lambda f: f.art(
        "00000021",
        "02200211",
        "02202110",
        "00021100",
        "00211000",
        "02110000",
        "21100000",
        "11000000",
    ),
    "Mauritania": lambda f: f.h(0, 1, 0, w=(1, 6, 1)).dots(
        2, (2, 3), (5, 3), (3, 4), (4, 4), (3, 2)
    ),
    "Mauritius": lambda f: f.h(0, 1, 2, 3),
    "Mexico": lambda f: f.v(0, 1, 2).dots("#8c5a2b", (3, 3), (4, 3), (3, 4), (4, 4)),
    "Micronesia": lambda f: f.h(0).dots(1, (4, 1), (2, 4), (6, 4), (4, 6)),
    "Moldova": lambda f: f.v(0, 1, 2).dots("#8c5a2b", (3, 3), (4, 3), (3, 4), (4, 4)),
    "Monaco": lambda f: f.h(0, 1),
    "Mongolia": lambda f: f.v(0, 1, 0).rect(2, 1, 2, 2, 6).dots(2, (1, 1)),
    "Montenegro": lambda f: (
        f.h(0).border(1).rect(1, 3, 2, 5, 6).dots(1, (2, 3), (5, 3))
    ),
    "Morocco": lambda f: f.h(0).dots(
        1,
        (3, 1),
        (4, 1),
        (2, 3),
        (5, 3),
        (3, 5),
        (4, 5),
        (2, 6),
        (5, 6),
        (3, 3),
        (4, 3),
    ),
    "Mozambique": lambda f: (
        f.h(0, 3, 1, 3, 2, w=(2.5, 0.5, 2, 0.5, 2.5)).tri(4, 4).dots(2, (1, 3), (1, 4))
    ),
    "Myanmar": lambda f: f.h(0, 1, 2).star(3, 3, 3),
    "Namibia": lambda f: f.h(0).below(2).diag(3, 1.4).diag(1, 0.6).disc(4, 1.5, 1.5, 1),
    "Nauru": lambda f: f.h(0).rect(1, 0, 3, 8, 4).dots(2, (2, 5)),
    "Nepal": lambda f: f.art(
        "1kkkkkkk",
        "101kkkkk",
        "12001kkk",
        "1000001k",
        "1001kkkk",
        "10201kkk",
        "1000001k",
        "11111111",
    ),
    "Netherlands": lambda f: f.h(0, 1, 2),
    "New Zealand": lambda f: f.h(0).union(4, 4).dots(2, (6, 2), (5, 4), (7, 4), (6, 6)),
    "Nicaragua": lambda f: f.h(0, 1, 2).dots("#ffcc00", (3, 4), (4, 4)),
    "Niger": lambda f: f.h(0, 1, 2).disc(0, 4, 4, 1),
    "Nigeria": lambda f: f.v(0, 1, 2),
    "North Korea": lambda f: (
        f.h(0, 1, 2, 1, 0, w=(1.3, 0.4, 4.6, 0.4, 1.3))
        .disc(WHITE, 2.8, 4, 1.4)
        .dots(2, (2, 3), (2, 4))
    ),
    "North Macedonia": lambda f: (
        f.h(0)
        .diag(1, 0.5)
        .diag(1, 0.5, rising=False)
        .rect(1, 3, 0, 5, 8)
        .rect(1, 0, 3, 8, 5)
        .disc(1, 4, 4, 1.6)
    ),
    "Norway": lambda f: f.h(0).nordic(1, 2),
    "Oman": lambda f: f.h(0, 1, 2).rect(1, 0, 0, 3, 8).dots(0, (1, 1)),
    "Pakistan": lambda f: (
        f.h(1).rect(0, 2, 0, 8, 8).disc(1, 5, 4, 1.8).disc(0, 5.6, 3.6, 1.4)
    ),
    "Palau": lambda f: f.h(0).disc(1, 3.5, 4, 2),
    "Palestine": lambda f: f.h(0, 1, 2).tri(3, 4),
    "Panama": lambda f: (
        f.rect(0, 0, 0, 4, 4)
        .rect(1, 4, 0, 8, 4)
        .rect(2, 0, 4, 4, 8)
        .rect(0, 4, 4, 8, 8)
        .dots(2, (1, 1), (2, 1))
        .dots(1, (5, 6), (6, 6))
    ),
    "Papua New Guinea": lambda f: (
        f.h(0).below(1).dots(2, (4, 1), (5, 2)).dots(WHITE, (2, 5), (1, 6))
    ),
    "Paraguay": lambda f: f.h(0, 1, 2).dots("#0038a8", (3, 3), (4, 4)),
    "Peru": lambda f: f.v(0, 1, 2),
    "Philippines": lambda f: f.h(0, 1).tri(2, 4).dots(3, (1, 3), (1, 4)),
    "Poland": lambda f: f.h(0, 1),
    "Portugal": lambda f: f.v(0, 1, w=(2, 3)).disc(2, 3.2, 4, 1.5).dots(1, (3, 4)),
    "Qatar": lambda f: f.v(0, 1, w=(1, 3)).dots(0, (3, 1), (3, 3), (3, 5), (3, 7)),
    "Romania": lambda f: f.v(0, 1, 2),
    "Russia": lambda f: f.h(0, 1, 2),
    "Rwanda": lambda f: f.h(0, 1, 2, w=(2, 1, 1)).disc(1, 6, 2, 1),
    "Saint Kitts and Nevis": lambda f: (
        f.h(0).below(3).diag(1, 1.8).diag(2, 1).dots(WHITE, (3, 4), (5, 2))
    ),
    "Saint Lucia": lambda f: f.art(
        "00000000",
        "00033000",
        "00322300",
        "00322300",
        "03222230",
        "03211230",
        "32111123",
        "00000000",
    ),
    "Saint Vincent and the Grenadines": lambda f: f.v(0, 1, 2, w=(1, 2, 1)).dots(
        2, (3, 3), (4, 3), (3, 5), (4, 5)
    ),
    "Samoa": lambda f: (
        f.h(0).rect(1, 0, 0, 4, 4).dots(2, (2, 1), (1, 2), (3, 2), (2, 3))
    ),
    "San Marino": lambda f: f.h(0, 1).dots("#d4af37", (3, 3), (4, 3), (3, 4), (4, 4)),
    "São Tomé and Príncipe": lambda f: (
        f.h(0, 1, 0, w=(1, 2, 1)).tri(2, 3).dots(3, (4, 4), (6, 4))
    ),
    "Saudi Arabia": lambda f: f.h(0).rect(1, 1, 3, 7, 4).rect(1, 2, 5, 6, 6),
    "Senegal": lambda f: f.v(0, 1, 2).star(0, 3, 3),
    "Serbia": lambda f: f.h(0, 1, 2).rect(0, 2, 2, 4, 6).dots(2, (2, 3), (3, 4)),
    "Seychelles": lambda f: f.art(
        "00111222",
        "00112222",
        "01122223",
        "01122333",
        "01223334",
        "02233444",
        "02334444",
        "23444444",
    ),
    "Sierra Leone": lambda f: f.h(0, 1, 2),
    "Singapore": lambda f: (
        f.h(0, 1).disc(1, 2, 2, 1.3).disc(0, 2.6, 2, 1).dots(1, (3, 1), (4, 2))
    ),
    "Slovakia": lambda f: f.h(0, 1, 2).rect(2, 2, 2, 4, 6).dots(WHITE, (2, 3), (3, 3)),
    "Slovenia": lambda f: f.h(0, 1, 2).rect(1, 1, 1, 3, 4).dots(0, (1, 2)),
    "Solomon Islands": lambda f: (
        f.h(0).below(2).diag(1, 0.6).dots(WHITE, (1, 1), (3, 1), (2, 2))
    ),
    "Somalia": lambda f: f.h(0).star(1, 3, 3),
    "South Africa": lambda f: f.art(
        "21000000",
        "32100000",
        "43211111",
        "44322222",
        "44322222",
        "43211111",
        "32155555",
        "21555555",
    ),
    "South Korea": lambda f: (
        f.h(0)
        .disc(1, 4, 4, 2)
        .rect(2, 2, 4, 6, 6)
        .disc(2, 4, 4.6, 1.4)
        .dots(1, (2, 3))
        .dots(3, (0, 0), (7, 0), (0, 7), (7, 7))
    ),
    "South Sudan": lambda f: (
        f.h(0, 3, 1, 3, 2, w=(2.5, 0.5, 2, 0.5, 2.5)).tri(4, 4).dots(5, (1, 3), (1, 4))
    ),
    "Spain": lambda f: f.h(0, 1, 2, w=(1, 2, 1)).dots(0, (2, 3), (2, 4)),
    "Sri Lanka": lambda f: (
        f.h(1)
        .rect(2, 1, 1, 2, 7)
        .rect(3, 2, 1, 3, 7)
        .rect(0, 4, 1, 7, 7)
        .dots(1, (5, 3), (5, 4))
    ),
    "Sudan": lambda f: f.h(0, 1, 2).tri(3, 4),
    "Suriname": lambda f: f.h(0, 1, 2, 1, 0, w=(2, 0.5, 3, 0.5, 2)).star(3, 3, 3),
    "Sweden": lambda f: f.h(0).nordic(1),
    "Switzerland": lambda f: f.h(0).plus(1),
    "Syria": lambda f: f.h(0, 1, 2).dots(
        3, (2, 3), (2, 4), (4, 3), (4, 4), (6, 3), (6, 4)
    ),
    "Taiwan": lambda f: f.h(0).rect(1, 0, 0, 4, 4).disc(2, 2, 2, 1.1),
    "Tajikistan": lambda f: f.h(0, 1, 2, w=(2, 3, 2)).dots(
        3, (3, 3), (4, 3), (3, 4), (4, 4)
    ),
    "Tanzania": lambda f: f.h(0).below(3).diag(1, 1.6).diag(2, 0.8),
    "Thailand": lambda f: f.h(0, 1, 2, 1, 0, w=(1, 1, 2, 1, 1)),
    "Timor-Leste": lambda f: f.h(0).tri(1, 6).tri(2, 4).dots(3, (1, 3), (1, 4)),
    "Togo": lambda f: f.h(0, 1, 0, 1, 0).rect(2, 0, 0, 4, 4).star(3, 1, 1),
    "Tonga": lambda f: (
        f.h(0).rect(1, 0, 0, 4, 4).rect(0, 1, 1, 3, 3).dots(0, (2, 0), (0, 2))
    ),
    "Trinidad and Tobago": lambda f: (
        f.h(0).diag(1, 1.8, rising=False).diag(2, 1, rising=False)
    ),
    "Tunisia": lambda f: f.h(0).disc(1, 4, 4, 2.2).disc(0, 4.5, 4, 1.2),
    "Turkey": lambda f: (
        f.h(0).disc(1, 3.2, 4, 2.2).disc(0, 3.8, 4, 1.8).dots(1, (5, 4), (6, 4))
    ),
    "Turkmenistan": lambda f: (
        f.h(0).rect(2, 1, 0, 3, 8).dots(1, (4, 1), (5, 1), (5, 2))
    ),
    "Tuvalu": lambda f: (
        f.h(0).union(4, 4).dots(4, (5, 1), (6, 3), (4, 5), (6, 6), (2, 6))
    ),
    "Uganda": lambda f: f.h(0, 1, 2, 0, 1, 2).disc(3, 4, 4, 1.6).dots(2, (4, 4)),
    "Ukraine": lambda f: f.h(0, 1),
    "United Arab Emirates": lambda f: f.h(1, 2, 3).rect(0, 0, 0, 2, 8),
    "United Kingdom": lambda f: f.union(),
    "United States": lambda f: (
        f.stripes(0, 1)
        .rect(2, 0, 0, 4, 4)
        .dots(1, (0, 0), (2, 0), (1, 1), (3, 1), (0, 2), (2, 2), (1, 3), (3, 3))
    ),
    "Uruguay": lambda f: f.stripes(0, 1).rect(0, 0, 0, 4, 4).disc(2, 2, 2, 1.2),
    "Uzbekistan": lambda f: f.h(0, 3, 1, 3, 2, w=(2.5, 0.5, 2, 0.5, 2.5)).dots(
        1, (1, 1), (2, 1)
    ),
    "Vanuatu": lambda f: f.art(
        "32000000",
        "23200000",
        "22322222",
        "22233333",
        "22233333",
        "22322222",
        "23211111",
        "32111111",
    ),
    "Vatican City": lambda f: f.v(0, 1).dots("#c0c0c0", (5, 3), (5, 4), (6, 4)),
    "Venezuela": lambda f: f.h(0, 1, 2).dots(3, (2, 3), (3, 3), (4, 3), (5, 3)),
    "Vietnam": lambda f: f.h(0).star(1, 3, 3),
    "Yemen": lambda f: f.h(0, 1, 2),
    "Zambia": lambda f: (
        f.h(0)
        .rect(1, 5, 4, 6, 8)
        .rect(2, 6, 4, 7, 8)
        .rect(3, 7, 4, 8, 8)
        .dots(3, (6, 1), (7, 1))
    ),
    "Zimbabwe": lambda f: f.h(0, 1, 2, 3, 2, 1, 0).tri(4, 4).dots(2, (1, 3), (1, 4)),
}

# Pride flags (as in the preset name) -> drawing
PRIDE_DRAW: dict[str, Callable[[Flag], object]] = {
    "Rainbow pride": lambda f: f.h(0, 1, 2, 3, 4, 5),
    "Progress pride": lambda f: (
        f.h(4, 5, 6, 7, 8, 9).tri(0, 5).tri(1, 4).tri(2, 3).tri(3, 2)
    ),
    "Transgender": lambda f: f.h(0, 1, 2, 3, 4),
    "Bisexual": lambda f: f.h(0, 1, 2, w=(2, 1, 2)),
    "Pansexual": lambda f: f.h(0, 1, 2),
    "Non-binary": lambda f: f.h(0, 1, 2, 3),
    "Lesbian": lambda f: f.h(0, 1, 2, 3, 4),
    "Asexual": lambda f: f.h(0, 1, 2, 3),
    "Intersex": lambda f: f.h(0).disc(1, 4, 4, 2.7).disc(0, 4, 4, 1.7),
}


def _png(pixels: list[list[str]]) -> bytes:
    """An 8x8 RGB PNG."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return (
            struct.pack(">I", len(data))
            + body
            + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)
        )

    raw = b"".join(
        b"\x00" + b"".join(bytes.fromhex(c.lstrip("#")) for c in row) for row in pixels
    )
    header = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


WAVE_FRAMES = 8
WAVE_DELAY = 12  # 1/100 s per frame


def _wave(pixels: list[list[str]]) -> list[list[list[str]]]:
    """Frames of the flag waving: columns rise and fall along a travelling
    wave and are lit more on the crests."""
    frames = []
    for t in range(WAVE_FRAMES):
        frame = [[BLACK] * SIZE for _ in range(SIZE)]
        for x in range(SIZE):
            phase = 2 * math.pi * (x / SIZE - t / WAVE_FRAMES)
            shift = round(0.7 * math.sin(phase))
            light = 0.82 + 0.18 * math.cos(phase)
            for y in range(SIZE):
                source = y - shift
                if 0 <= source < SIZE:
                    rgb = bytes.fromhex(pixels[source][x].lstrip("#"))
                    frame[y][x] = (
                        "#" + bytes(min(255, round(v * light)) for v in rgb).hex()
                    )
        frames.append(frame)
    return frames


def _lzw(indices: list[int], min_size: int) -> bytes:
    """GIF LZW compression of one frame's colour indices."""
    clear, end = 1 << min_size, (1 << min_size) + 1
    codes: dict[tuple[int, ...], int] = {(i,): i for i in range(clear)}
    next_code, size = end + 1, min_size + 1
    bits, count, out = 0, 0, bytearray()

    def write(code: int) -> None:
        nonlocal bits, count
        bits |= code << count
        count += size
        while count >= 8:
            out.append(bits & 0xFF)
            bits >>= 8
            count -= 8

    write(clear)
    word: tuple[int, ...] = ()
    for index in indices:
        grown = (*word, index)
        if grown in codes:
            word = grown
            continue
        write(codes[word])
        codes[grown] = next_code
        next_code += 1
        if next_code > (1 << size) and size < 12:
            size += 1
        word = (index,)
    write(codes[word])
    write(end)
    if count:
        out.append(bits & 0xFF)
    return bytes(out)


def _gif(frames: list[list[list[str]]]) -> bytes:
    """An animated 8x8 GIF that loops forever."""
    palette = sorted({c for frame in frames for row in frame for c in row})
    bits = max(1, (len(palette) - 1).bit_length())
    palette += ["#000000"] * ((1 << bits) - len(palette))
    lookup = {c: i for i, c in enumerate(palette)}
    data = bytearray(b"GIF89a")
    data += struct.pack("<HHBBB", SIZE, SIZE, 0x80 | 0x70 | (bits - 1), 0, 0)
    data += b"".join(bytes.fromhex(c.lstrip("#")) for c in palette)
    data += b"\x21\xff\x0bNETSCAPE2.0\x03\x01\x00\x00\x00"  # loop forever
    min_size = max(2, bits)
    for frame in frames:
        data += b"\x21\xf9\x04" + struct.pack("<BHB", 0x04, WAVE_DELAY, 0) + b"\x00"
        data += b"\x2c" + struct.pack("<HHHHB", 0, 0, SIZE, SIZE, 0)
        packed = _lzw([lookup[c] for row in frame for c in row], min_size)
        data.append(min_size)
        for start in range(0, len(packed), 255):
            block = packed[start : start + 255]
            data += bytes([len(block)]) + block
        data += b"\x00"
    data += b"\x3b"
    return bytes(data)


def _flag(colors: tuple[str, ...], draw: Callable[[Flag], object]) -> Flag:
    flag = Flag(colors)
    draw(flag)
    return flag


STATIC, ANIMATED = "static", "animated"


def _sources(kind: str) -> dict[str, tuple[tuple[str, ...], Callable[[Flag], object]]]:
    """Flag name -> (preset colours, drawing) for "country" or "pride"."""
    # "049 Germany (black, red, gold)" -> "049 Germany", drawn as "Germany":
    # the flag keeps the number of its colour preset
    if kind == "country":
        return {
            name.partition(" (")[0]: (colors, DRAW[_bare(name)])
            for name, colors in COUNTRY_PRESETS.items()
        }
    return {
        name.partition(" (")[0]: (colors, PRIDE_DRAW[_bare(name)])
        for name, colors in PRIDE_PRESETS.items()
        if _bare(name) in PRIDE_DRAW
    }


def _bare(name: str) -> str:
    """ "049 Germany (black, red, gold)" -> "Germany"."""
    return plain_name(name).partition(" (")[0]


@cache
def flag_names(kind: str) -> tuple[str, ...]:
    """Options "<Flag> (static)" and "<Flag> (animated)" (cheap: no pictures)."""
    return tuple(
        f"{flag} ({variant})"
        for flag in _sources(kind)
        for variant in (STATIC, ANIMATED)
    )


@cache
def _pixels(kind: str, flag: str) -> tuple[tuple[str, ...], ...]:
    colors, draw = _sources(kind)[flag]
    return tuple(tuple(row) for row in _flag(colors, draw).px)


@cache
def _static(kind: str, flag: str) -> str:
    png = _png([list(row) for row in _pixels(kind, flag)])
    return "data:image/png;base64," + base64.b64encode(png).decode()


@cache
def _animated(kind: str, flag: str) -> str:
    gif = _gif(_wave([list(row) for row in _pixels(kind, flag)]))
    return "data:image/gif;base64," + base64.b64encode(gif).decode()


def flag_image(kind: str, option: str, *, still: bool = False) -> str | None:
    """The picture of one option (data URI), drawn when first needed.

    ``still``: the static picture also for an animated option (previews, so
    Home Assistant shows no animations).
    """
    flag, _, variant = option.rpartition(" (")
    if flag not in _sources(kind) or variant not in (f"{STATIC})", f"{ANIMATED})"):
        return None
    if still or variant == f"{STATIC})":
        return _static(kind, flag)
    return _animated(kind, flag)


def still_flags(kind: str) -> dict[str, str]:
    """Each flag once, as its static picture (for overviews)."""
    return {flag: _static(kind, flag) for flag in _sources(kind)}


def flag_images(kind: str) -> dict[str, str]:
    """All options' pictures (slow the first time: run it in the executor)."""
    return {
        name: image for name in flag_names(kind) if (image := flag_image(kind, name))
    }


def country_flags() -> dict[str, str]:
    """ "<Country> (static)" / "<Country> (animated)" -> 8x8 PNG / waving GIF."""
    return flag_images("country")


def pride_flags() -> dict[str, str]:
    """ "<Flag> (static)" / "<Flag> (animated)" for the pride presets with a flag."""
    return flag_images("pride")
