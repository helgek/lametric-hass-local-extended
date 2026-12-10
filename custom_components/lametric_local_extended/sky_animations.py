"""More animations of the SKY stream renderer, all following the panels.

- ``candle``: a flickering flame in every panel (flame colour, flicker, gusts)
- ``aurora``: waving curtains of light (colours, speed, height)
- ``lava``: blobs rising and sinking in every panel stack (colours, size, count)
- ``plasma``: flowing colour fields (colours, speed, scale)
- ``water``: rings spreading from the panel centres, or pool light (pattern)
- ``storm``: drifting clouds with lightning (frequency, brightness)
- ``snow``: falling flakes settling at the bottom of the panels (density, wind)
- ``fireflies``: slowly floating, glowing points (count, colours)
- ``warp``: stars flying out of the middle (speed, density)
- ``bubbles``: bubbles rising and bursting (count, size)
- ``confetti``: tumbling colour flakes (density, colours)
- ``string_lights``: fairy lights along the panel edges (pattern)
- ``heartbeat``: a double pulse to a beat (bpm, level)
- ``panel_chase``: light running through the panels in their order (pattern)

Common options: ``colors``, ``background``, ``speed`` (1 = normal) and, as
they apply, ``density``, ``size``, ``intensity`` (0..1), ``wind`` (-1..1),
``pattern`` and ``direction``. Fields are computed at half resolution and
scaled up, so a frame stays at a few milliseconds.
"""

from __future__ import annotations

import math
import random
from collections.abc import Mapping
from time import monotonic
from typing import Any

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from .sky_pixels import (
    BLACK,
    FIRE_PALETTES,
    Color,
    _color,
    _colors,
    _LayoutEffect,
    _mix,
    _Particle,
    _positive,
    _scaled,
)

PATTERNS: dict[str, tuple[str, ...]] = {
    "water": ("ripples", "pool"),
    "string_lights": ("twinkle", "steady", "chase", "alternate", "fade"),
    "panel_chase": ("chase", "wipe", "bounce", "spiral", "random"),
}
ALL_PATTERNS = tuple(dict.fromkeys(p for group in PATTERNS.values() for p in group))
DIRECTIONS = ("forward", "backward")


def _gradient(colors: list[Color], share: float, *, cyclic: bool = False) -> Color:
    """A colour along the colours (``cyclic``: back to the first)."""
    stops = [*colors, colors[0]] if cyclic else colors
    if len(stops) == 1:
        return stops[0]
    share = share % 1.0 if cyclic else max(0.0, min(1.0, share))
    position = share * (len(stops) - 1)
    index = min(int(position), len(stops) - 2)
    return _mix(stops[index], stops[index + 1], position - index)


def _add(a: Color, b: Color) -> Color:
    return (min(255, a[0] + b[0]), min(255, a[1] + b[1]), min(255, a[2] + b[2]))


class _Wobble:
    """Smooth noise: a few sines with random frequencies (-1..1)."""

    def __init__(self, rng: random.Random, base: float = 1.0) -> None:
        self._waves = [
            (rng.uniform(0.6, 1.4) * base * f, rng.uniform(0, 2 * math.pi))
            for f in (1.0, 2.3, 4.1)
        ]

    def __call__(self, now: float) -> float:
        return sum(
            math.sin(now * f + p) * w
            for (f, p), w in zip(self._waves, (0.55, 0.3, 0.15), strict=True)
        )


class _Animation(_LayoutEffect):
    """Base: options, time step and clipping to the panels."""

    OPTIONS: frozenset[str] = frozenset({"colors", "background", "speed"})
    COLORS: tuple[Color, ...] = ((255, 255, 255),)
    BACKGROUND: Color = BLACK
    DEFAULTS: Mapping[str, Any] = {}

    def configure(self, options: Mapping[str, Any], *, initial: bool) -> None:
        """Check and store the options this animation takes."""
        if initial:
            self.colors: list[Color] = list(self.COLORS)
            self.background: Color = self.BACKGROUND
            self.speed = 1.0
            self.density = 0.5
            self.size = 0.5
            self.intensity = 0.6
            self.wind = 0.0
            self.level = 1.0
            self.bpm = 60.0
            self.pattern = PATTERNS.get(self._name(), ("",))[0]
            self.direction = "forward"
            for key, value in self.DEFAULTS.items():
                setattr(self, key, value)
            self._rng = random.Random()
            self._last = monotonic()
            self._time = 0.0
            self.setup()
        if "colors" in options:
            self.colors = _colors(options["colors"])
        if "background" in options:
            self.background = _color(options["background"], "background")
        if "speed" in options:
            self.speed = _positive(options["speed"], "speed")
        if "bpm" in options:
            self.bpm = _positive(options["bpm"], "bpm")
        for key in ("density", "size", "intensity", "level"):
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
        if "pattern" in options:
            allowed = PATTERNS.get(self._name(), ())
            if options["pattern"] not in allowed:
                raise ValueError(f"pattern must be one of {', '.join(allowed)}")
            self.pattern = options["pattern"]
        if "direction" in options:
            if options["direction"] not in DIRECTIONS:
                raise ValueError("direction must be forward or backward")
            self.direction = options["direction"]
        self.configured(options)

    def _name(self) -> str:
        return next((k for k, v in ANIMATIONS.items() if v is type(self)), "")

    def setup(self) -> None:
        """Prepare the animation's state."""

    def configured(self, options: Mapping[str, Any]) -> None:
        """React to changed options."""

    def draw(self, dt: float, t: float) -> Image.Image:
        """The frame (before clipping); ``t`` runs with the speed."""
        raise NotImplementedError

    def render(self, now: float) -> Image.Image:
        """Advance the time by the speed and draw inside the panels."""
        dt = max(0.0, min(0.2, now - self._last)) * self.speed
        self._last = now
        self._time += dt
        return self.geometry.clip(self.draw(dt, self._time), self.background)

    # helpers -------------------------------------------------------------

    def _field(self, value: Any, colour: Any) -> Image.Image:
        """Compute ``colour(value(x, y))`` at half size, scaled up smoothly."""
        w, h = max(1, self.width // 2), max(1, self.height // 2)
        image = Image.new("RGB", (w, h))
        image.putdata(
            [colour(value(x * 2 + 1, y * 2 + 1)) for y in range(h) for x in range(w)]
        )
        return image.resize((self.width, self.height), Image.Resampling.BILINEAR)

    def _random_point(self) -> tuple[float, float]:
        x, y = self._rng.choice(self.geometry.points)
        return float(x), float(y)

    def _centre(self) -> tuple[float, float]:
        points = self.geometry.points
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2

    def _panel_centres(self) -> list[tuple[float, float]]:
        return [
            (sum(x for x, _ in poly) / len(poly), sum(y for _, y in poly) / len(poly))
            for poly in self.geometry.polygons
        ]

    def _covered(self, x: float, y: float) -> bool:
        xi, yi = int(x), int(y)
        if not (0 <= xi < self.width and 0 <= yi < self.height):
            return False
        return any(top <= yi <= bottom for top, bottom in self.geometry.runs[xi])

    def _run_at(self, x: int, y: float) -> tuple[int, int] | None:
        """The stretch of light in column ``x`` at or below ``y``."""
        for top, bottom in self.geometry.runs[x]:
            if bottom >= y:
                return top, bottom
        return None


# ---------------------------------------------------------------------------
# candle


CANDLE_STYLES = ("mixed", "pillar", "taper", "tealight", "flame")
CANDLE_LAYOUTS = ("scattered", "panels")
MAX_CANDLES = 60
# wax tones the candles are made of (lit by their flames)
WAX = ((250, 236, 210), (245, 225, 190), (255, 246, 232), (236, 214, 178))


def _mix_rgb(first: Color, second: Color, share: float) -> Color:
    return (
        round(first[0] + (second[0] - first[0]) * share),
        round(first[1] + (second[1] - first[1]) * share),
        round(first[2] + (second[2] - first[2]) * share),
    )


class _Candle:
    """One candle: where it stands, how it looks, how its flame moves."""

    def __init__(
        self,
        rng: random.Random,
        x: float,
        base: float,
        style: str,
        unit: float,
        scale: float,
    ) -> None:
        self.x, self.base, self.style = x, base, style
        # body (wax) and flame sizes in pixels, by the style
        body_h, body_w, flame = {
            "pillar": (0.45, 0.24, 0.30),
            "taper": (0.80, 0.08, 0.26),
            "tealight": (0.09, 0.32, 0.20),
            "flame": (0.0, 0.0, 0.55),
        }[style]
        self.body_h = unit * body_h * scale * rng.uniform(0.85, 1.15)
        self.body_w = max(1.0, unit * body_w * scale)
        self.flame_h = unit * flame * scale * rng.uniform(0.85, 1.15)
        self.flame_w = max(1.2, self.flame_h * 0.22)
        self.wax = rng.choice(WAX)
        self.sway = _Wobble(rng, 1.5)
        self.flick = _Wobble(rng, 3.0)


class CandleEffect(_Animation):
    """Candles of different kinds and sizes, freely placed over the panels.

    ``candle_style``: ``mixed`` (default), ``pillar``, ``taper``,
    ``tealight`` or ``flame`` (only flames); ``candle_layout``:
    ``scattered`` (anywhere, also cut by the panel edges) or ``panels``
    (one per panel); ``candle_count`` = how many (0: by ``density``),
    ``size`` = how large (each candle varies around it; large ones reach
    over several panels), ``intensity`` = flicker, ``wind`` = gusts.
    Any ``shuffle`` value places them anew.
    """

    OPTIONS = frozenset(
        {
            "colors",
            "flame_color",
            "background",
            "speed",
            "intensity",
            "wind",
            "size",
            "density",
            "candle_style",
            "candle_layout",
            "candle_count",
            "shuffle",
        }
    )
    COLORS = tuple(FIRE_PALETTES["orange"])
    BACKGROUND = (12, 3, 0)
    DEFAULTS: Mapping[str, Any] = {
        "intensity": 0.4,
        "wind": 0.2,
        "size": 0.5,
        "density": 0.4,
        "candle_style": "mixed",
        "candle_layout": "scattered",
        "candle_count": 0,
    }

    def setup(self) -> None:
        """Candles are placed with the first frame."""
        self._candles: list[_Candle] | None = None
        self._gust = 0.0
        self._gust_dir = 1.0

    def configured(self, options: Mapping[str, Any]) -> None:
        """A flame colour replaces the colours; new looks: placed anew."""
        name = options.get("flame_color")
        if name is not None and "colors" not in options:
            if str(name).lower() not in FIRE_PALETTES:
                raise ValueError(
                    f"flame_color must be one of {', '.join(FIRE_PALETTES)}"
                )
            self.colors = list(FIRE_PALETTES[str(name).lower()])
        if "candle_style" in options:
            if options["candle_style"] not in CANDLE_STYLES:
                raise ValueError(
                    f"candle_style must be one of {', '.join(CANDLE_STYLES)}"
                )
            self.candle_style = options["candle_style"]
        if "candle_layout" in options:
            if options["candle_layout"] not in CANDLE_LAYOUTS:
                raise ValueError(
                    f"candle_layout must be one of {', '.join(CANDLE_LAYOUTS)}"
                )
            self.candle_layout = options["candle_layout"]
        if "candle_count" in options:
            count = int(options["candle_count"])
            if not 0 <= count <= MAX_CANDLES:
                raise ValueError(f"candle_count must be between 0 and {MAX_CANDLES}")
            self.candle_count = count
        if {
            "candle_style",
            "candle_layout",
            "candle_count",
            "density",
            "size",
            "shuffle",
        } & set(options):
            self._candles = None

    def _style(self) -> str:
        if self.candle_style != "mixed":
            return str(self.candle_style)
        return self._rng.choices(
            ("pillar", "taper", "tealight", "flame"), weights=(4, 3, 3, 1)
        )[0]

    def _place(self) -> list[_Candle]:
        """Where the candles stand (front ones, lower down, drawn last)."""
        geometry = self.geometry
        heights = sorted(y1 - y0 for _, y0, _, y1 in geometry.boxes) or [self.height]
        unit = heights[len(heights) // 2]  # a panel's height
        # 1 at the middle size; up to about 2.5 (a candle over two or three
        # panels), down to about 0.4
        base_scale = 6 ** (self.size - 0.5)
        candles: list[_Candle] = []
        if self.candle_layout == "panels":
            for x0, y0, x1, y1 in geometry.boxes:
                x = (x0 + x1) / 2 + (x1 - x0) * self._rng.uniform(-0.15, 0.15)
                base = y0 + (y1 - y0) * self._rng.uniform(0.72, 0.85)
                scale = base_scale * self._rng.uniform(0.75, 1.2)
                candles.append(_Candle(self._rng, x, base, self._style(), unit, scale))
        else:
            count = self.candle_count or max(
                1, round(len(geometry.boxes) * (0.3 + 2.2 * self.density))
            )
            points = geometry.points
            for _ in range(count):
                scale = base_scale * self._rng.uniform(0.55, 1.45)
                candle = _Candle(self._rng, 0, 0, self._style(), unit, scale)
                # tries for a spot where the flame shows and that is not right
                # on another candle (the wax may be cut off); else the spot
                # where most of the flame shows
                best: tuple[float, float, float] | None = None
                for _try in range(40):
                    x, y = self._rng.choice(points)
                    flame_top = y - candle.body_h - candle.flame_h * 0.8
                    top = geometry.top[int(x)]
                    room = flame_top - (top if top is not None else 0) + 1
                    free = all(
                        abs(c.x - x) > c.body_w + 2 or abs(c.base - y) > 3
                        for c in candles
                    )
                    score = min(room, 0.0) - (0 if free else 1000)
                    if best is None or score > best[2]:
                        best = (float(x), float(y), score)
                    if room >= 0 and free:
                        break
                assert best is not None
                candle.x, candle.base = best[0], best[1]
                candles.append(candle)
        candles.sort(key=lambda c: c.base)
        return candles

    def draw(self, dt: float, t: float) -> Image.Image:
        """Glow, wax and flame of each candle, softened."""
        if self._candles is None:
            self._candles = self._place()
        # gusts: now and then the flames bend and shrink together
        if self._gust <= 0.01 and self._rng.random() < self.wind * dt * 0.5:
            self._gust = self._rng.uniform(0.5, 1.0) * self.wind
            self._gust_dir = self._rng.choice((-1.0, 1.0))
        self._gust = max(0.0, self._gust - dt * 0.8)
        frame = Image.new("RGB", (self.width, self.height), self.background)
        glow_layer = Image.new("RGB", frame.size)
        glow = ImageDraw.Draw(glow_layer)
        draw = ImageDraw.Draw(frame)
        stops = self.colors
        warm = stops[1 if len(stops) > 1 else 0]
        for candle in self._candles:
            jitter = (
                candle.flick(t) * self.intensity
                + (self._rng.random() - 0.5) * self.intensity * 0.3
            )
            light = 0.75 + 0.25 * jitter
            top = candle.base - candle.body_h  # where the flame stands
            height = candle.flame_h * (1 + 0.25 * jitter - 0.4 * self._gust)
            bend = (
                candle.sway(t) * 0.5 * (0.3 + self.intensity)
                + self._gust_dir * self._gust * 1.4
            ) * candle.flame_w
            # warm light around the flame
            reach = candle.flame_h * 1.3
            glow.ellipse(
                [
                    candle.x - reach,
                    top - reach * 1.1,
                    candle.x + reach,
                    top + reach * 0.6,
                ],
                fill=_scaled(warm, 0.28 * light),
            )
            if candle.body_h > 0:
                self._wax(draw, candle, top, light, _gradient(stops, 0.8))
            self._flame(draw, candle.x, top, height, candle.flame_w, bend, stops)
        frame = ImageChops.lighter(
            frame, glow_layer.filter(ImageFilter.GaussianBlur(3))
        )
        return frame.filter(ImageFilter.GaussianBlur(0.6))

    @staticmethod
    def _wax(
        draw: ImageDraw.ImageDraw,
        candle: _Candle,
        top: float,
        light: float,
        tint: Color,
    ) -> None:
        """The candle's body in the flame's warm light (brighter at the top)."""
        half = candle.body_w / 2
        wax = _mix_rgb(candle.wax, tint, 0.3)
        lit = _scaled(wax, 0.5 + 0.3 * light)
        shade = _scaled(wax, 0.25 + 0.12 * light)
        draw.rectangle([candle.x - half, top, candle.x + half, candle.base], fill=shade)
        draw.rectangle(
            [candle.x - half * 0.55, top, candle.x + half * 0.35, candle.base],
            fill=lit,
        )
        rim = max(1.0, candle.body_w * 0.18)
        draw.ellipse(
            [candle.x - half, top - rim, candle.x + half, top + rim],
            fill=_scaled(wax, 0.7 + 0.3 * light),
        )
        draw.line([(candle.x, top), (candle.x, top - 1.5)], fill=(30, 20, 15))

    @staticmethod
    def _flame(
        draw: ImageDraw.ImageDraw,
        cx: float,
        base: float,
        height: float,
        width: float,
        bend: float,
        stops: list[Color],
    ) -> None:
        """Outer flame, inner flame and core."""
        for share, w_share, colour in (
            (1.0, 1.0, _gradient(stops, 0.45)),
            (0.7, 0.65, _gradient(stops, 0.75)),
            (0.4, 0.35, _gradient(stops, 1.0)),
        ):
            top = base - height * share
            tip_x = cx + bend * share
            draw.polygon(
                [
                    (tip_x, top),
                    (
                        cx + bend * share * 0.4 + width * w_share,
                        base - height * share * 0.35,
                    ),
                    (cx + width * w_share * 0.7, base),
                    (cx - width * w_share * 0.7, base),
                    (
                        cx + bend * share * 0.4 - width * w_share,
                        base - height * share * 0.35,
                    ),
                ],
                fill=colour,
            )


# ---------------------------------------------------------------------------
# fields: aurora, plasma, lava, water


class AuroraEffect(_Animation):
    """Curtains of light waving over a night sky; ``size`` = their height."""

    OPTIONS = frozenset({"colors", "background", "speed", "size", "intensity"})
    COLORS = ((40, 255, 120), (0, 200, 180), (150, 60, 255))
    BACKGROUND = (0, 3, 14)
    DEFAULTS: Mapping[str, Any] = {"size": 0.6, "intensity": 0.8}

    def draw(self, dt: float, t: float) -> Image.Image:
        """Two curtains with shimmering rays."""
        h = self.height
        length = max(2.0, h * (0.3 + 0.7 * self.size))
        curtains = (
            (0.85, 0.06, 0.25, 0.0, 1.0),
            (0.55, 0.09, -0.35, 2.0, 0.7),
        )
        bg = self.background

        def value(x: int, y: int) -> tuple[float, float]:
            total, hue = 0.0, 0.0
            for base, freq, drift, phase, weight in curtains:
                edge = h * (
                    base
                    + 0.15 * math.sin(x * freq + t * drift + phase)
                    + 0.07 * math.sin(x * freq * 2.7 - t * 0.6 + phase)
                )
                above = edge - y
                if above < -1.5:
                    continue
                strength = (
                    math.exp(-max(0.0, above) / length)
                    if above >= 0
                    else 1 + above / 1.5
                )
                rays = 0.55 + 0.45 * math.sin(
                    x * 0.45 + t * 1.7 + 3 * math.sin(x * 0.07 + t * 0.4)
                )
                part = max(0.0, strength) * rays * weight
                total += part
                hue = max(hue, min(1.0, max(0.0, above) / length))
            return min(1.0, (total + 0.08) * self.intensity), hue

        def colour(v: tuple[float, float]) -> Color:
            amount, hue = v
            return _mix(bg, _gradient(self.colors, hue), amount)

        return self._field(value, colour)


class PlasmaEffect(_Animation):
    """Flowing colour fields; ``size`` = how large the shapes are."""

    OPTIONS = frozenset({"colors", "background", "speed", "size"})
    COLORS = ((255, 0, 120), (255, 160, 0), (0, 220, 255), (120, 0, 255))
    DEFAULTS: Mapping[str, Any] = {"size": 0.5, "speed": 1.0}

    def draw(self, dt: float, t: float) -> Image.Image:
        """Sum of moving sines, coloured along the colours (cyclic)."""
        scale = 0.25 / (0.3 + 1.4 * self.size)
        cx, cy = self._centre()

        def value(x: int, y: int) -> float:
            v = (
                math.sin(x * scale + t)
                + math.sin(y * scale * 1.6 + t * 0.7)
                + math.sin((x + y) * scale * 0.7 + t * 1.3)
                + math.sin(
                    math.hypot(x - cx - 20 * math.sin(t * 0.3), y - cy) * scale * 1.2
                    - t
                )
            )
            return (v + 4) / 8

        return self._field(
            value, lambda v: _gradient(self.colors, v * 1.5 + t * 0.05, cyclic=True)
        )


class LavaEffect(_Animation):
    """Lava lamp: blobs rising and sinking in every panel stack.

    ``colors``: the blobs; ``background``: the liquid; ``size`` and
    ``density`` (blobs per panel column).
    """

    OPTIONS = frozenset({"colors", "background", "speed", "size", "density"})
    COLORS = ((255, 50, 0), (255, 140, 0))
    BACKGROUND = (50, 0, 35)
    DEFAULTS: Mapping[str, Any] = {"size": 0.5, "density": 0.5, "speed": 1.0}

    def setup(self) -> None:
        """Blobs are placed with the first frame."""
        self._blobs: list[tuple[float, float, float, float, float, float, Color]] = []
        self._key: tuple[float, float] = (-1, -1)

    def _place(self) -> None:
        self._key = (self.density, self.size)
        self._blobs = []
        columns = self.geometry.columns
        count = max(1, round(1 + self.density * 2))
        for index, (x0, top, x1, bottom) in enumerate(columns):
            width = x1 - x0
            for n in range(count):
                radius = max(
                    2.0, width * (0.12 + 0.18 * self.size) * self._rng.uniform(0.8, 1.2)
                )
                self._blobs.append(
                    (
                        x0 + width * self._rng.uniform(0.3, 0.7),
                        top,
                        bottom,
                        radius,
                        self._rng.uniform(0.15, 0.35),  # cycles per 10 s
                        self._rng.uniform(0, 2 * math.pi),
                        self.colors[(index + n) % len(self.colors)],
                    )
                )

    def draw(self, dt: float, t: float) -> Image.Image:
        """Metaballs: where their fields add up past 1 the lava shows."""
        if self._key != (self.density, self.size):
            self._place()
        blobs = []
        for x, top, bottom, radius, freq, phase, colour in self._blobs:
            travel = (math.sin(t * freq + phase) * 0.5 + 0.5) ** 1.3
            y = bottom - radius - (bottom - top - 2 * radius) * travel
            wobble = math.sin(t * freq * 2.1 + phase) * radius * 0.4
            blobs.append((x + wobble, y, radius * radius, colour))
        bg = self.background

        def value(x: int, y: int) -> tuple[float, Color]:
            total, best, best_colour = 0.0, 0.0, bg
            for bx, by, r2, colour in blobs:
                part = r2 / ((x - bx) ** 2 + (y - by) ** 2 + 0.5)
                total += part
                if part > best:
                    best, best_colour = part, colour
            return total, best_colour

        def paint(v: tuple[float, Color]) -> Color:
            total, blob = v
            if total >= 1:
                return _mix(blob, (255, 230, 160), min(0.35, (total - 1) * 0.15))
            return _mix(bg, blob, (total**3) * 0.5)

        return self._field(value, paint)


class WaterEffect(_Animation):
    """Water: ``ripples`` spreading from the panel centres, or ``pool`` light.

    ``density``: drops per second (ripples); ``colors``: the light;
    ``background``: the water.
    """

    OPTIONS = frozenset({"colors", "background", "speed", "density", "pattern", "size"})
    COLORS = ((120, 220, 255),)
    BACKGROUND = (0, 25, 70)
    DEFAULTS: Mapping[str, Any] = {"density": 0.5, "size": 0.5}

    def setup(self) -> None:
        """No drops yet."""
        self._drops: list[tuple[float, float, float, Color]] = []

    def draw(self, dt: float, t: float) -> Image.Image:
        """Rings or caustics."""
        bg = self.background
        if self.pattern == "pool":
            scale = 0.22 / (0.4 + self.size)

            def caustic(x: int, y: int) -> float:
                v = (
                    math.sin(x * scale + t * 0.9)
                    + math.sin(y * scale * 1.7 - t * 1.1)
                    + math.sin((x - y) * scale * 0.8 + t * 0.7)
                    + math.sin((x + y) * scale * 0.6 - t * 0.5)
                ) / 4
                return (1 - abs(v)) ** 6

            light = self.colors[0]
            return self._field(caustic, lambda v: _mix(bg, light, min(1.0, v * 1.3)))
        centres = self._panel_centres()
        if self._rng.random() < dt * (0.4 + 3 * self.density):
            x, y = self._rng.choice(centres)
            self._drops.append((x, y, t, self._rng.choice(self.colors)))
        reach = math.hypot(self.width, self.height) * (0.3 + 0.5 * self.size)
        self._drops = [d for d in self._drops if (t - d[2]) * 18 < reach]
        drops = [(x, y, (t - born) * 18, colour) for x, y, born, colour in self._drops]

        def value(x: int, y: int) -> Color:
            out = bg
            for dx, dy, radius, colour in drops:
                ring = math.hypot(x - dx, y - dy) - radius
                if -3 < ring < 3:
                    fade = 1 - radius / reach
                    share = math.exp(-ring * ring / 1.6) * fade
                    out = _mix(out, colour, min(1.0, share))
            return out

        return self._field(value, lambda c: c)


# ---------------------------------------------------------------------------
# storm


class StormEffect(_Animation):
    """Drifting clouds, rain and lightning.

    ``density``: how often it flashes; ``intensity``: how bright the
    flashes light the clouds; ``colors``: lightning (first) and rain.
    """

    OPTIONS = frozenset({"colors", "background", "speed", "density", "intensity"})
    COLORS = ((230, 235, 255), (70, 90, 140))
    BACKGROUND = (8, 10, 22)
    DEFAULTS: Mapping[str, Any] = {"density": 0.4, "intensity": 0.7}

    def setup(self) -> None:
        """No bolt yet."""
        self._bolt: list[list[tuple[float, float]]] = []
        self._flash = 0.0
        self._flash_at = (0.0, 0.0)
        self._rain: list[_Particle] = []

    def _strike(self) -> None:
        geometry = self.geometry
        x = float(self._rng.choice(geometry.covered_x))
        top = geometry.top[int(x)] or 0
        bottom = geometry.bottom[int(x)] or self.height
        main: list[tuple[float, float]] = [(x, float(top))]
        branches: list[list[tuple[float, float]]] = []
        y = float(top)
        while y < bottom:
            y += self._rng.uniform(1.5, 3.5)
            x += self._rng.uniform(-2.2, 2.2)
            main.append((x, min(y, float(bottom))))
            if self._rng.random() < 0.18:
                bx, by = x, y
                branch = [(bx, by)]
                side = self._rng.choice((-1, 1))
                for _ in range(self._rng.randint(2, 5)):
                    bx += side * self._rng.uniform(1, 3)
                    by += self._rng.uniform(1, 3)
                    branch.append((bx, by))
                branches.append(branch)
        self._bolt = [main, *branches]
        self._flash = 1.0
        self._flash_at = (main[0][0], (top + bottom) / 2)

    def draw(self, dt: float, t: float) -> Image.Image:
        """Clouds lit by the flash, rain, and the bolt while it lasts."""
        if self._flash <= 0 and self._rng.random() < dt * (0.05 + 0.6 * self.density):
            self._strike()
        flash = self._flash
        # a lightning flickers: bright, dark, bright, out
        flicker = flash * (1.0 if flash > 0.7 or 0.35 < flash < 0.55 else 0.3)
        self._flash = max(0.0, flash - dt * 2.2)
        bg = self.background
        lit = _mix(bg, (120, 125, 160), flicker * self.intensity)
        fx, fy = self._flash_at
        reach = self.width * 0.6

        def value(x: int, y: int) -> Color:
            cloud = 0.5 + 0.5 * math.sin(x * 0.11 + t * 0.4) * math.sin(
                y * 0.2 - t * 0.25 + x * 0.03
            )
            near = max(0.0, 1 - math.hypot(x - fx, y - fy) / reach)
            base = _mix(bg, (60, 64, 90), cloud * 0.7)
            return _mix(base, lit, near) if flicker else base

        frame = self._field(value, lambda c: c)
        draw = ImageDraw.Draw(frame)
        rain_colour = (
            self.colors[1] if len(self.colors) > 1 else _scaled(self.colors[0], 0.4)
        )
        if self._rng.random() < dt * 40:
            x = float(self._rng.choice(self.geometry.covered_x))
            self._rain.append(
                _Particle(
                    x,
                    float(self.geometry.top[int(x)] or 0),
                    -2,
                    self.height * 1.4,
                    2,
                    rain_colour,
                )
            )
        for p in self._rain:
            p.x += p.vx * dt
            p.y += p.vy * dt
            draw.line([(p.x, p.y), (p.x + 0.5, p.y - 2)], fill=p.color)
        self._rain = [p for p in self._rain if p.y < self.height + 2]
        if flicker > 0.25:
            colour = _scaled(self.colors[0], min(1.0, flicker + 0.2))
            for index, line in enumerate(self._bolt):
                draw.line(
                    line, fill=colour if index == 0 else _scaled(colour, 0.6), width=1
                )
        return frame


# ---------------------------------------------------------------------------
# particles: snow, fireflies, warp, bubbles, confetti


class SnowEffect(_Animation):
    """Snowflakes drifting down and settling at the bottom of the panels.

    ``density``: flakes per second; ``wind``: sideways (-1..1); ``size``:
    how high the snow may pile up.
    """

    OPTIONS = frozenset({"colors", "background", "speed", "density", "wind", "size"})
    COLORS = ((235, 240, 255),)
    BACKGROUND = (5, 10, 35)
    DEFAULTS: Mapping[str, Any] = {"density": 0.5, "size": 0.3}

    def setup(self) -> None:
        """No flakes, no snow on the ground."""
        self._flakes: list[_Particle] = []
        self._pile: dict[tuple[int, int], float] = {}  # (x, bottom) -> height

    def draw(self, dt: float, t: float) -> Image.Image:
        """Move the flakes; a flake reaching the bottom of its stretch settles."""
        geometry = self.geometry
        for _ in range(int(self._rng.random() < dt * (2 + 25 * self.density)) * 1):
            x = float(self._rng.choice(geometry.covered_x))
            self._flakes.append(
                _Particle(
                    x,
                    float((geometry.top[int(x)] or 0) - 1),
                    0,
                    self._rng.uniform(4, 9),
                    99,
                    _scaled(self._rng.choice(self.colors), self._rng.uniform(0.6, 1.0)),
                )
            )
        alive = []
        for p in self._flakes:
            p.x += (self.wind * 10 + math.sin(t * 2 + p.vy) * 2) * dt
            p.y += p.vy * dt
            xi = int(p.x)
            if not 0 <= xi < self.width or p.y > self.height:
                continue
            run = self._run_at(xi, p.y)
            if run is None:
                continue
            top, bottom = run
            pile = self._pile.get((xi, bottom), 0.0)
            if p.y >= bottom - pile and top <= p.y:
                limit = (bottom - top) * self.size
                if pile < limit:
                    self._pile[(xi, bottom)] = pile + 0.5
                continue
            alive.append(p)
        self._flakes = alive
        # snow on the ground melts slowly
        for key in list(self._pile):
            self._pile[key] = max(0.0, self._pile[key] - dt * 0.03)
        frame = Image.new("RGB", (self.width, self.height), self.background)
        draw = ImageDraw.Draw(frame)
        ground = _scaled(self.colors[0], 0.85)
        for (x, bottom), height in self._pile.items():
            if height >= 0.5:
                draw.line([(x, bottom), (x, bottom - height + 0.5)], fill=ground)
        for p in self._flakes:
            draw.point((p.x, p.y), fill=p.color)
        return frame


class FirefliesEffect(_Animation):
    """Glowing points floating slowly, lighting up now and then.

    ``density``: how many; ``colors``: their light.
    """

    OPTIONS = frozenset({"colors", "background", "speed", "density", "size"})
    COLORS = ((200, 255, 60), (255, 220, 80))
    BACKGROUND = (0, 8, 4)
    DEFAULTS: Mapping[str, Any] = {"density": 0.5}

    def setup(self) -> None:
        """Fireflies are placed with the first frame."""
        self._flies: list[list[float]] = []

    def draw(self, dt: float, t: float) -> Image.Image:
        """Drift, steer back into the panels, glow in pulses."""
        count = max(
            4, round(len(self.geometry.points) / 70 * (0.3 + 1.7 * self.density))
        )
        while len(self._flies) < count:
            x, y = self._random_point()
            self._flies.append(
                [
                    x,
                    y,
                    0.0,
                    0.0,
                    self._rng.uniform(0, 10),
                    self._rng.uniform(3, 7),
                    self._rng.randrange(len(self.colors)),
                ]
            )
        del self._flies[count:]
        frame = Image.new("RGB", (self.width, self.height), self.background)
        glow = Image.new("RGB", frame.size)
        draw = ImageDraw.Draw(glow)
        for fly in self._flies:
            fly[2] += self._rng.uniform(-6, 6) * dt
            fly[3] += self._rng.uniform(-6, 6) * dt
            fly[2] *= 0.97
            fly[3] *= 0.97
            nx, ny = fly[0] + fly[2] * dt * 3, fly[1] + fly[3] * dt * 3
            if not self._covered(nx, ny):
                tx, ty = self._random_point()
                fly[2], fly[3] = (tx - fly[0]) * 0.1, (ty - fly[1]) * 0.1
            else:
                fly[0], fly[1] = nx, ny
            phase = ((t + fly[4]) % fly[5]) / fly[5]
            light = max(0.12, math.sin(phase * math.pi * 2)) if phase < 0.5 else 0.12
            colour = _scaled(self.colors[int(fly[6]) % len(self.colors)], light)
            r = 0.6 + 1.8 * self.size  # 1.5 at the middle size
            draw.ellipse(
                [fly[0] - r, fly[1] - r, fly[0] + r, fly[1] + r],
                fill=_scaled(colour, 0.35),
            )
            draw.point((fly[0], fly[1]), fill=colour)
        return ImageChops.lighter(frame, glow.filter(ImageFilter.GaussianBlur(0.6)))


class WarpEffect(_Animation):
    """Stars flying out of the middle, faster and brighter as they come.

    ``direction`` backward: they fly into the middle instead.
    """

    OPTIONS = frozenset({"colors", "background", "speed", "density", "direction"})
    COLORS = ((255, 255, 255), (150, 190, 255))
    DEFAULTS: Mapping[str, Any] = {"density": 0.5}

    def setup(self) -> None:
        """No stars yet."""
        self._stars: list[list[float]] = []

    def draw(self, dt: float, t: float) -> Image.Image:
        """Streaks from the centre outwards."""
        cx, cy = self._centre()
        count = round(40 + 120 * self.density)
        while len(self._stars) < count:
            angle = self._rng.uniform(0, 2 * math.pi)
            self._stars.append(
                [
                    angle,
                    self._rng.uniform(0.5, 4),
                    self._rng.randrange(len(self.colors)),
                ]
            )
        frame = Image.new("RGB", (self.width, self.height), self.background)
        draw = ImageDraw.Draw(frame)
        far = math.hypot(self.width, self.height) / 2
        kept = []
        for star in self._stars:
            before = star[1]
            star[1] *= 1 + 1.6 * dt
            star[1] += 6 * dt
            if star[1] > far:
                continue
            kept.append(star)
            dx, dy = math.cos(star[0]), math.sin(star[0]) * 0.6
            light = min(1.0, 0.3 + star[1] / far * 1.6)
            near, out = before, star[1]
            if self.direction == "backward":  # from the edge into the middle
                near, out = far - before, far - star[1]
            draw.line(
                [
                    (cx + dx * near, cy + dy * near),
                    (cx + dx * out, cy + dy * out),
                ],
                fill=_scaled(self.colors[int(star[2]) % len(self.colors)], light),
            )
        self._stars = kept
        return frame


class BubblesEffect(_Animation):
    """Bubbles rising, wobbling and bursting at the top of their panels.

    ``density``: how many; ``size``: how large.
    """

    OPTIONS = frozenset({"colors", "background", "speed", "density", "size"})
    COLORS = ((120, 220, 255), (200, 240, 255))
    BACKGROUND = (0, 20, 50)
    DEFAULTS: Mapping[str, Any] = {"density": 0.5, "size": 0.4}

    def setup(self) -> None:
        """No bubbles yet."""
        self._bubbles: list[list[float]] = []
        self._pops: list[_Particle] = []

    def draw(self, dt: float, t: float) -> Image.Image:
        """Rise, wobble, pop."""
        geometry = self.geometry
        if self._rng.random() < dt * (1 + 8 * self.density):
            x = float(self._rng.choice(geometry.covered_x))
            run = geometry.runs[int(x)][-1]
            radius = 1 + self.size * self._rng.uniform(1.5, 3.5)
            self._bubbles.append(
                [
                    x,
                    float(run[1]),
                    radius,
                    self._rng.uniform(8, 16),
                    run[0],
                    self._rng.uniform(0, 6),
                    self._rng.randrange(len(self.colors)),
                ]
            )
        frame = Image.new("RGB", (self.width, self.height), self.background)
        draw = ImageDraw.Draw(frame)
        kept = []
        for b in self._bubbles:
            b[1] -= b[3] * dt
            x = b[0] + math.sin(t * 3 + b[5]) * 1.2
            colour = self.colors[int(b[6]) % len(self.colors)]
            top = geometry.top[int(min(self.width - 1, max(0, x)))]
            if b[1] - b[2] <= (top if top is not None else b[4]):
                for _ in range(6):
                    angle = self._rng.uniform(0, 2 * math.pi)
                    self._pops.append(
                        _Particle(
                            x,
                            b[1],
                            math.cos(angle) * 12,
                            math.sin(angle) * 12,
                            0.25,
                            colour,
                        )
                    )
                continue
            kept.append(b)
            r = b[2]
            draw.ellipse(
                [x - r, b[1] - r, x + r, b[1] + r], outline=_scaled(colour, 0.8)
            )
            draw.point((x - r * 0.4, b[1] - r * 0.4), fill=(255, 255, 255))
        self._bubbles = kept
        alive = []
        for p in self._pops:
            p.life -= dt
            p.x += p.vx * dt
            p.y += p.vy * dt
            if p.life > 0:
                draw.point((p.x, p.y), fill=_scaled(p.color, p.life * 4))
                alive.append(p)
        self._pops = alive
        return frame


class ConfettiEffect(_Animation):
    """Colourful flakes tumbling down (they flash as they turn)."""

    OPTIONS = frozenset({"colors", "background", "speed", "density", "wind", "size"})
    COLORS = (
        (255, 40, 80),
        (255, 200, 0),
        (0, 200, 255),
        (120, 255, 60),
        (200, 80, 255),
    )
    DEFAULTS: Mapping[str, Any] = {"density": 0.5}

    def setup(self) -> None:
        """No confetti yet."""
        self._flakes: list[list[float]] = []

    def draw(self, dt: float, t: float) -> Image.Image:
        """Fall, sway and turn."""
        geometry = self.geometry
        rate = dt * (3 + 40 * self.density)
        while rate > 0:
            if self._rng.random() < rate:
                x = float(self._rng.choice(geometry.covered_x))
                self._flakes.append(
                    [
                        x,
                        float((geometry.top[int(x)] or 0) - 1),
                        self._rng.uniform(5, 12),
                        self._rng.uniform(0, 6),
                        self._rng.uniform(4, 10),
                        self._rng.randrange(len(self.colors)),
                    ]
                )
            rate -= 1
        frame = Image.new("RGB", (self.width, self.height), self.background)
        draw = ImageDraw.Draw(frame)
        kept = []
        for f in self._flakes:
            f[1] += f[2] * dt
            f[0] += (self.wind * 8 + math.sin(t * 2.5 + f[3]) * 4) * dt
            if f[1] > self.height + 1:
                continue
            kept.append(f)
            turn = abs(math.sin(t * f[4] + f[3]))
            colour = _scaled(
                self.colors[int(f[5]) % len(self.colors)], 0.3 + 0.7 * turn
            )
            length = round(self.size * 2)  # 1 at the middle size
            thick = self.size > 0.75
            if turn > 0.5 and length:
                draw.line(
                    [(f[0], f[1]), (f[0] + length, f[1])],
                    fill=colour,
                    width=2 if thick else 1,
                )
            elif thick:
                draw.rectangle([f[0], f[1], f[0] + 1, f[1] + 1], fill=colour)
            else:
                draw.point((f[0], f[1]), fill=colour)
        self._flakes = kept
        return frame


# ---------------------------------------------------------------------------
# string lights, heartbeat, panel chase


class StringLightsEffect(_Animation):
    """Fairy lights along the edges of the panels.

    ``pattern``: twinkle, steady, chase, alternate, fade; ``colors``: the
    bulbs in turn; ``size``: their spacing.
    """

    OPTIONS = frozenset(
        {"colors", "background", "speed", "pattern", "size", "direction"}
    )
    COLORS = (
        (255, 30, 20),
        (40, 255, 60),
        (40, 90, 255),
        (255, 190, 20),
        (255, 60, 200),
    )
    BACKGROUND = (3, 3, 6)
    DEFAULTS: Mapping[str, Any] = {"size": 0.4}

    def setup(self) -> None:
        """Bulbs are placed with the first frame."""
        self._bulbs: list[tuple[float, float, float]] = []
        self._spacing = -1.0

    def _place(self) -> None:
        spacing = 3 + 5 * self.size
        self._spacing = self.size
        bulbs: list[tuple[float, float, float]] = []
        for poly in self.geometry.polygons:
            mx = sum(x for x, _ in poly) / len(poly)
            my = sum(y for _, y in poly) / len(poly)
            for (ax, ay), (bx, by) in zip(poly, [*poly[1:], poly[0]], strict=True):
                length = math.hypot(bx - ax, by - ay)
                for n in range(max(1, int(length / spacing))):
                    share = (n + 0.5) / max(1, int(length / spacing))
                    x, y = ax + (bx - ax) * share, ay + (by - ay) * share
                    # a little inside the panel
                    d = math.hypot(mx - x, my - y) or 1
                    x, y = x + (mx - x) / d * 1.6, y + (my - y) / d * 1.6
                    if all(
                        math.hypot(x - u, y - v) > spacing * 0.6 for u, v, _ in bulbs
                    ):
                        bulbs.append((x, y, self._rng.uniform(0, 2 * math.pi)))
        bulbs.sort(key=lambda b: (b[0], b[1]))
        self._bulbs = bulbs

    def draw(self, dt: float, t: float) -> Image.Image:
        """Each bulb: a bright point with a soft halo."""
        if self._spacing != self.size:
            self._place()
        frame = Image.new("RGB", (self.width, self.height), self.background)
        halo = Image.new("RGB", frame.size)
        hdraw = ImageDraw.Draw(halo)
        count = len(self._bulbs) or 1
        step = int(t * 6)
        sign = -1 if self.direction == "backward" else 1
        bulbs = []
        for index, (x, y, phase) in enumerate(self._bulbs):
            colour = self.colors[index % len(self.colors)]
            if self.pattern == "steady":
                light = 1.0
            elif self.pattern == "twinkle":
                light = 0.35 + 0.65 * max(0.0, math.sin(t * 2.2 + phase * 3)) ** 2
            elif self.pattern == "chase":
                light = 1.0 if (index - sign * step) % 4 == 0 else 0.2
            elif self.pattern == "alternate":
                light = 1.0 if (index + int(t * 1.2)) % 2 else 0.15
            else:  # fade
                light = 0.15 + 0.85 * (
                    0.5
                    + 0.5
                    * math.sin(
                        t * 1.5
                        + (index % len(self.colors)) * 2 * math.pi / len(self.colors)
                    )
                )
            colour = _scaled(colour, light)
            hdraw.ellipse(
                [x - 1.6, y - 1.6, x + 1.6, y + 1.6], fill=_scaled(colour, 0.45)
            )
            bulbs.append((x, y, colour))
        frame = ImageChops.lighter(frame, halo.filter(ImageFilter.GaussianBlur(0.7)))
        draw = ImageDraw.Draw(frame)
        for x, y, colour in bulbs:
            draw.point((x, y), fill=_add(colour, _scaled(colour, 0.3)))
        del count
        return frame


class HeartbeatEffect(_Animation):
    """A double pulse (lub-dub) spreading from the middle to the beat.

    ``bpm``: the heart rate; ``level``: how strong (follows the volume when
    the level follows the music); ``colors``: the heart's light.
    """

    OPTIONS = frozenset({"colors", "background", "bpm", "level", "speed"})
    COLORS = ((255, 0, 40), (255, 80, 120))
    BACKGROUND = (20, 0, 4)
    DEFAULTS: Mapping[str, Any] = {"bpm": 60.0}

    def render(self, now: float) -> Image.Image:
        """The beat follows the clock, not the speed."""
        self._last = now
        self._time = now
        return self.geometry.clip(self.draw(0, now), self.background)

    def draw(self, dt: float, t: float) -> Image.Image:
        """Glow around the middle, growing with each beat."""
        beat = (t * self.bpm / 60) % 1
        pulse = math.exp(-((beat - 0.0) ** 2) / 0.002) + 0.6 * math.exp(
            -((beat - 0.28) ** 2) / 0.003
        )
        pulse += math.exp(-((beat - 1.0) ** 2) / 0.002)
        pulse *= 0.3 + 0.7 * self.level
        cx, cy = self._centre()
        reach = max(self.width, self.height) * (0.25 + 0.35 * pulse)
        inner, outer = self.colors[-1], self.colors[0]
        bg = self.background

        def value(x: int, y: int) -> Color:
            d = math.hypot((x - cx) * 0.7, y - cy) / reach
            amount = max(0.0, 1 - d) * (0.25 + 0.75 * pulse)
            return _mix(
                bg, _mix(outer, inner, max(0.0, 1 - d * 2)), min(1.0, amount * 1.4)
            )

        return self._field(value, lambda c: c)


class PanelChaseEffect(_Animation):
    """Light running through the panels in their order.

    ``pattern``: chase (one runs ahead with a tail), wipe (the panels fill
    one by one, then the next colour), bounce (back and forth), spiral
    (around the middle), random; ``direction``: forward or backward;
    ``speed``: 1 = four panels per second.
    """

    OPTIONS = frozenset({"colors", "background", "speed", "pattern", "direction"})
    COLORS = ((0, 200, 255), (255, 0, 160), (255, 200, 0))
    DEFAULTS: Mapping[str, Any] = {}

    def setup(self) -> None:
        """Panel brightnesses (the tail) start dark."""
        self._light: list[float] = []
        self._colour: list[Color] = []
        self._order_key = ""
        self._order: list[int] = []
        self._pick = 0

    def _ordered(self) -> list[int]:
        key = self.pattern + self.direction
        if key != self._order_key:
            self._order_key = key
            count = len(self.geometry.polygons)
            if self.pattern == "spiral":
                cx, cy = self._centre()
                centres = self._panel_centres()
                order = sorted(
                    range(count),
                    key=lambda i: math.atan2(centres[i][1] - cy, centres[i][0] - cx),
                )
            else:
                order = list(range(count))  # already left to right
            self._order = order[::-1] if self.direction == "backward" else order
        return self._order

    def draw(self, dt: float, t: float) -> Image.Image:
        """Light the current panel, let the others fade."""
        geometry = self.geometry
        count = len(geometry.polygons)
        order = self._ordered()
        if len(self._light) != count:
            self._light = [0.0] * count
            self._colour = [self.colors[0]] * count
        position = t * 4
        lap = int(position // count)
        index = int(position) % count
        colour = self.colors[lap % len(self.colors)]
        if self.pattern == "bounce":
            cycle = int(position) % max(1, 2 * count - 2)
            index = cycle if cycle < count else 2 * count - 2 - cycle
            colour = self.colors[
                (int(position) // max(1, 2 * count - 2)) % len(self.colors)
            ]
        if self.pattern == "random":
            if int(position) != self._pick:
                self._pick = int(position)
                panel = self._rng.randrange(count)
                self._light[panel] = 1.0
                self._colour[panel] = self._rng.choice(self.colors)
            fade = 0.75
        elif self.pattern == "wipe":
            for step in range(index + 1):
                panel = order[step]
                self._light[panel] = 1.0
                self._colour[panel] = colour
            fade = 1.0
        else:
            panel = order[index]
            self._light[panel] = 1.0
            self._colour[panel] = colour
            fade = 2.5
        frame = Image.new("RGB", (self.width, self.height), self.background)
        for panel, mask in enumerate(geometry.panel_masks):
            light = self._light[panel]
            if light > 0.01:
                frame.paste(
                    _mix(self.background, self._colour[panel], light), mask=mask
                )
            if self.pattern != "wipe":
                self._light[panel] = max(0.0, light - dt * fade * 4 / max(1, count / 4))
        return frame


ANIMATIONS: dict[str, type[_Animation]] = {
    "candle": CandleEffect,
    "aurora": AuroraEffect,
    "lava": LavaEffect,
    "plasma": PlasmaEffect,
    "water": WaterEffect,
    "storm": StormEffect,
    "snow": SnowEffect,
    "fireflies": FirefliesEffect,
    "warp": WarpEffect,
    "bubbles": BubblesEffect,
    "confetti": ConfettiEffect,
    "string_lights": StringLightsEffect,
    "heartbeat": HeartbeatEffect,
    "panel_chase": PanelChaseEffect,
}
