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

from PIL import Image, ImageChops, ImageDraw, ImageFont

from .sky_layout import Grid
from .sky_render import SkyEffect

Color = tuple[int, int, int]
BLACK: Color = (0, 0, 0)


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


class ZonesEffect(SkyEffect):
    """Every panel in its own colour; ``colors`` are used left to right.

    With fewer colours than panels they repeat. New colours fade in over
    ``transition`` seconds. Needs the layout (``grid``), set by the light
    before the first frame.
    """

    OPTIONS = frozenset({"colors", "transition"})
    NEEDS_LAYOUT = True

    def configure(self, options: Mapping[str, Any], *, initial: bool) -> None:
        """Store the colours (faded in) and the transition."""
        if initial:
            if "colors" not in options:
                raise ValueError("The zones effect requires colors")
            self.grid: Grid | None = None
            self._map: Image.Image | None = None
            self._order: list[int] = []
            self.transition = 1.0
            self._from: list[Color] = []
            self._to: list[Color] = []
            self._began = monotonic()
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
            points = [p for panel in self.grid.panels for p in panel.vertexes]
            max_x = max(p.x for p in points)
            max_y = max(p.y for p in points)
            sx, sy = self.width / max_x, self.height / max_y
            image = Image.new("P", (self.width, self.height), 0)
            draw = ImageDraw.Draw(image)
            self._order = panel_order(self.grid)
            for zone, index in enumerate(self._order):
                panel = self.grid.panels[index]
                draw.polygon(
                    [(p.x * sx, p.y * sy) for p in panel.vertexes], fill=zone + 1
                )
            self._map = image
        return self._map

    def render(self, now: float) -> Image.Image:
        """Each panel area in its zone's colour."""
        image = self._panel_map().copy()
        colors = self._current(now)
        palette = [0, 0, 0]
        for zone in range(len(self._order)):
            palette.extend(colors[zone % len(colors)])
        image.putpalette(palette + [0, 0, 0] * (256 - len(palette) // 3))
        return image.convert("RGB")


# ---------------------------------------------------------------------------
# text


class TextEffect(SkyEffect):
    """Text scrolling right to left, with an optional icon in front."""

    OPTIONS = frozenset({"text", "colors", "background", "speed", "icon_image"})

    def configure(self, options: Mapping[str, Any], *, initial: bool) -> None:
        """Store text, colours and speed (canvas widths per second)."""
        if initial:
            self.text = ""
            self.color: Color = (255, 255, 255)
            self.background: Color = BLACK
            self.speed = 0.25
            self.icon: Image.Image | None = None
            self.started = monotonic()
        if "text" in options:
            self.text = str(options["text"])[:200]
        if "colors" in options:
            self.color = _colors(options["colors"])[0]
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
        ImageDraw.Draw(strip).text(
            (icon_w + gap - box[0], (height - text_h) // 2 - box[1]),
            self.text,
            fill=self.color,
            font=font,
        )
        scale = max(1, round(self.height * 0.7 / height))
        return strip.resize(
            (strip.width * scale, strip.height * scale), Image.Resampling.NEAREST
        )

    def render(self, now: float) -> Image.Image:
        """The strip at its current scroll position."""
        frame = Image.new("RGB", (self.width, self.height), self.background)
        travel = self._strip.width + self.width
        offset = ((now - self.started) * self.speed * self.width) % travel
        x = round(self.width - offset)
        y = (self.height - self._strip.height) // 2
        frame.paste(self._strip, (x, y))
        return frame


# ---------------------------------------------------------------------------
# level


class LevelEffect(SkyEffect):
    """Equalizer bars around ``level`` (0..1), pulsing with ``bpm``.

    Home Assistant knows the volume, not the sound, so the bars follow the
    level and a beat rather than the music itself.
    """

    OPTIONS = frozenset({"colors", "background", "level", "bpm", "bars"})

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
        self._heights = (self._heights + [0.0] * self.bars)[: self.bars]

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
        for i in range(self.bars):
            target = (
                self.level * (0.55 + 0.45 * pulse) * (0.6 + 0.4 * self._rng.random())
            )
            current = self._heights[i]
            self._heights[i] = (
                max(target, current - dt * 1.5) if target < current else target
            )
        frame = Image.new("RGB", (self.width, self.height), self.background)
        draw = ImageDraw.Draw(frame)
        width = self.width / self.bars
        for i, height in enumerate(self._heights):
            top = self.height * (1 - min(1.0, height))
            steps = max(1, round(self.height - top))
            for step in range(steps):
                y = self.height - 1 - step
                draw.line(
                    [(i * width + 1, y), ((i + 1) * width - 2, y)],
                    fill=self._color_at(step / max(1, self.height - 1)),
                )
        return frame


# ---------------------------------------------------------------------------
# animations


@dataclass
class _Particle:
    x: float
    y: float
    vx: float
    vy: float
    life: float
    color: Color
    kind: str = "spark"


class _AnimationEffect(SkyEffect):
    """Particles over a background, with fading trails."""

    OPTIONS = frozenset({"colors", "background", "speed"})
    TRAIL = 0.80  # brightness kept per 1/30 s

    def configure(self, options: Mapping[str, Any], *, initial: bool) -> None:
        """Store colours, background and speed (1 = normal)."""
        if initial:
            self.colors: list[Color] = [(255, 255, 255)]
            self.background: Color = BLACK
            self.speed = 1.0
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
        return ImageChops.lighter(background, self._trail)


class FireworksEffect(_AnimationEffect):
    """Rockets rise and burst into sparks of the given colours."""

    TRAIL = 0.86

    def setup(self) -> None:
        """Nothing in the sky yet."""
        self._next = 0.0

    def step(self, dt: float, now: float) -> None:
        """Launch, fly, burst, fall."""
        self._next -= dt
        if self._next <= 0:
            self._next = self._rng.uniform(0.4, 1.4)
            self._particles.append(
                _Particle(
                    x=self._rng.uniform(0.15, 0.85) * self.width,
                    y=self.height,
                    vx=self._rng.uniform(-3, 3),
                    vy=-self._rng.uniform(0.9, 1.25) * self.height,
                    life=self._rng.uniform(0.45, 0.75),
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
            p.vy += gravity * dt * (0.4 if p.kind == "rocket" else 1.0)
            if p.kind == "rocket" and p.life <= 0:
                color = self._rng.choice(self.colors)
                for _ in range(26):
                    angle = self._rng.uniform(0, 2 * math.pi)
                    power = self._rng.uniform(0.2, 0.55) * self.height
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
    """Drops falling with short trails."""

    TRAIL = 0.70

    def step(self, dt: float, now: float) -> None:
        """New drops at the top, falling at different speeds."""
        for _ in range(self._rng.randint(0, 2) if dt else 0):
            self._particles.append(
                _Particle(
                    x=self._rng.uniform(0, self.width),
                    y=-1,
                    vx=0,
                    vy=self._rng.uniform(0.8, 1.6) * self.height,
                    life=10,
                    color=self._rng.choice(self.colors),
                )
            )
        for p in self._particles:
            p.y += p.vy * dt
        self._particles = [p for p in self._particles if p.y < self.height + 1]


class MatrixEffect(_AnimationEffect):
    """Falling columns of light with a bright head (as in the film)."""

    TRAIL = 0.88

    def setup(self) -> None:
        """One possible stream per column."""
        self._columns: dict[int, _Particle] = {}

    def step(self, dt: float, now: float) -> None:
        """Start streams in free columns; move them down."""
        for x in range(0, self.width, 2):
            if x not in self._columns and self._rng.random() < dt * 0.6:
                self._columns[x] = _Particle(
                    x,
                    -1,
                    0,
                    self._rng.uniform(0.5, 1.1) * self.height,
                    10,
                    self._rng.choice(self.colors),
                )
        for x, p in list(self._columns.items()):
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

    TRAIL = 0.82

    def setup(self) -> None:
        """A fixed field of stars."""
        self._stars = [
            (
                self._rng.uniform(0, self.width),
                self._rng.uniform(0, self.height),
                self._rng.uniform(0, 2 * math.pi),
            )
            for _ in range(max(6, self.width * self.height // 90))
        ]
        self._next = 1.0

    def step(self, dt: float, now: float) -> None:
        """Every few seconds a shooting star."""
        self._next -= dt
        if self._next <= 0:
            self._next = self._rng.uniform(2.0, 6.0)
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
        for x, y, phase in self._stars:
            twinkle = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(now * 1.7 + phase))
            draw.point((x, y), fill=_scaled(base, twinkle * 0.6))
        super().draw(draw, now)


PIXEL_EFFECTS: dict[str, type[SkyEffect]] = {
    "zones": ZonesEffect,
    "text": TextEffect,
    "level": LevelEffect,
    "fireworks": FireworksEffect,
    "rain": RainEffect,
    "matrix": MatrixEffect,
    "shooting_stars": ShootingStarsEffect,
}
