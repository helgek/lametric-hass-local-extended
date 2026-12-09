"""Pixel effects, breathing and the stream templates."""

from __future__ import annotations

import io
from unittest.mock import patch

import pytest
from PIL import Image

from custom_components.lametric_local_extended.light import (
    EFFECTS,
    MOTION_EFFECTS,
    START_RENDERER_SCHEMA,
)
from custom_components.lametric_local_extended.sky_layout import Grid, Panel, Point
from custom_components.lametric_local_extended.sky_motion import BreatheMotion
from custom_components.lametric_local_extended.sky_pixels import (
    LevelEffect,
    TextEffect,
    ZonesEffect,
    panel_order,
)
from custom_components.lametric_local_extended.stream_templates import TEMPLATES

W, H = 90, 44
GRID = Grid(
    110,
    74,
    (
        Panel("right", "t64", 0, (Point(110, 0), Point(110, 74), Point(60, 37))),
        Panel("left", "t64", 0, (Point(0, 0), Point(50, 37), Point(0, 74))),
    ),
)


def _lit(image: Image.Image) -> int:
    return sum(1 for pixel in image.getdata() if any(pixel))


def test_zones_colour_each_panel_left_to_right() -> None:
    assert panel_order(GRID) == [1, 0]
    effect = ZonesEffect(W, H, {"colors": [(255, 0, 0), (0, 0, 255)], "transition": 0})
    effect.grid = GRID
    frame = effect.render(0)
    assert frame.getpixel((5, H // 2)) == (255, 0, 0)  # left panel: first colour
    assert frame.getpixel((W - 5, H // 2)) == (0, 0, 255)
    assert frame.getpixel((W // 2, 1)) == (0, 0, 0)  # between the panels


def test_zones_need_the_layout() -> None:
    effect = ZonesEffect(W, H, {"colors": [(1, 2, 3)]})
    with pytest.raises(ValueError, match="layout"):
        effect.render(0)


def test_text_scrolls_and_shows_an_icon() -> None:
    icon = io.BytesIO()
    Image.new("RGBA", (8, 8), (255, 0, 0, 255)).save(icon, format="PNG")
    effect = TextEffect(
        W,
        H,
        {"text": "Hi", "colors": [(0, 255, 0)], "icon_image": icon.getvalue()},
    )
    first = effect.render(effect.started + 1.0)
    later = effect.render(effect.started + 2.0)
    assert first.size == (W, H)
    assert list(first.getdata()) != list(later.getdata())
    assert any(p == (255, 0, 0) for p in effect._strip.getdata())  # the icon


def test_level_bars_follow_the_level() -> None:
    effect = LevelEffect(W, H, {"level": 0.1, "bpm": 60})
    low = _lit(effect.render(10.0))
    effect.update({"level": 1.0})
    high = _lit(effect.render(10.0))
    assert high > low > 0
    with pytest.raises(ValueError):
        effect.update({"level": 2})


@pytest.mark.parametrize("name", ["fireworks", "rain", "matrix", "shooting_stars"])
def test_animations_draw_something(name: str) -> None:
    effect = EFFECTS[name](W, H, {"colors": [(255, 255, 255)]})
    frame = None
    for step in range(90):
        frame = effect.render(100 + step / 30)
    assert frame is not None and frame.size == (W, H)
    assert _lit(frame) > 0


def test_breathing_follows_4_7_8() -> None:
    motion = BreatheMotion(W, H, {"breathe_floor": 0.1})
    start = motion.started
    assert motion.level(start) == pytest.approx(0.1)
    assert motion.level(start + 4) == pytest.approx(1.0)
    assert motion.level(start + 10) == pytest.approx(1.0)  # holding
    assert motion.level(start + 19) == pytest.approx(0.1)  # breathed out
    frame = motion.apply(Image.new("RGB", (W, H), (200, 200, 200)), start)
    assert frame.getpixel((0, 0))[0] == round(200 * round(255 * 0.1) / 255)
    assert "breathe" in MOTION_EFFECTS


@pytest.mark.parametrize("name", list(TEMPLATES))
def test_every_template_starts(name: str) -> None:
    """Every template is valid for the renderer and draws its first frame."""
    options = dict(TEMPLATES[name])
    options.pop("mask", None)
    options = START_RENDERER_SCHEMA(options)
    for key in ("clock", "clock_color", "motion", "fading_pixels", "fps"):
        options.pop(key, None)
    effect = EFFECTS[options.pop("effect")](W, H, options)
    if getattr(effect, "NEEDS_LAYOUT", False):
        effect.grid = GRID
    with patch("custom_components.lametric_local_extended.sky_pixels.monotonic"):
        assert effect.render(1.0).size == (W, H)


def test_level_follows_the_panels() -> None:
    effect = LevelEffect(W, H, {"level": 1.0, "bpm": 60})
    effect.grid = GRID
    frame = effect.render(10.0)
    assert frame.getpixel((W // 2, 1)) == (0, 0, 0)  # between the panels: dark
    assert _lit(frame) > 0
    effect.update({"level_mode": "canvas"})
    assert _lit(effect.render(10.0)) > 0
    with pytest.raises(ValueError):
        effect.update({"level_mode": "nope"})


def test_fire_rises_inside_the_panels() -> None:
    effect = EFFECTS["fire"](W, H, {"flame_color": "blue/orange", "sparks": 1})
    effect.grid = GRID
    frame = None
    for step in range(60):
        frame = effect.render(100 + step / 30)
    assert frame is not None and _lit(frame) > 0
    assert frame.getpixel((W // 2, 1)) == effect.background
    with pytest.raises(ValueError):
        effect.update({"flame_color": "pink"})


def test_template_previews() -> None:
    from custom_components.lametric_local_extended.sky_layout import SkyLayout
    from custom_components.lametric_local_extended.stream_preview import (
        render_template_gif,
        render_templates_overview,
    )

    layout = SkyLayout(GRID, GRID, None)
    png = render_templates_overview(
        {name: TEMPLATES[name] for name in ("Fireplace", "Level", "Sunset")},
        layout,
        W,
        H,
    )
    assert png.startswith(b"\x89PNG")
    gif = render_template_gif(TEMPLATES["Fireworks"], layout, W, H, seconds=1)
    picture = Image.open(io.BytesIO(gif))
    assert picture.format == "GIF" and picture.n_frames >= 2


@pytest.mark.parametrize(
    "name",
    [
        "candle",
        "aurora",
        "lava",
        "plasma",
        "water",
        "storm",
        "snow",
        "fireflies",
        "warp",
        "bubbles",
        "confetti",
        "string_lights",
        "heartbeat",
        "panel_chase",
    ],
)
def test_animations_stay_inside_the_panels(name: str) -> None:
    from custom_components.lametric_local_extended.sky_animations import (
        ANIMATIONS,
        PATTERNS,
    )

    for pattern in PATTERNS.get(name, (None,)):
        options = {"pattern": pattern} if pattern else {}
        effect = ANIMATIONS[name](W, H, options)
        effect.grid = GRID
        frame = None
        for step in range(90):
            frame = effect.render(100 + step / 30)
        assert frame is not None and frame.size == (W, H)
        assert frame.getpixel((W // 2, 1)) == effect.background
    with pytest.raises(ValueError):
        ANIMATIONS[name](W, H, {}).update({"density": 2})


def test_animation_options_are_checked() -> None:
    from custom_components.lametric_local_extended.sky_animations import ANIMATIONS

    with pytest.raises(ValueError):
        ANIMATIONS["water"](W, H, {"pattern": "chase"})
    with pytest.raises(ValueError):
        ANIMATIONS["snow"](W, H, {"wind": 3})
    with pytest.raises(ValueError):
        ANIMATIONS["panel_chase"](W, H, {"direction": "up"})
    candle = ANIMATIONS["candle"](W, H, {"flame_color": "blue"})
    assert candle.colors[0] == (0, 0, 70)
