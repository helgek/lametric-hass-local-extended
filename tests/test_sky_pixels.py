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


def _text_x(frame: Image.Image) -> int:
    """Leftmost lit column."""
    xs = [i % W for i, p in enumerate(frame.getdata()) if any(p)]
    return min(xs)


def test_text_runs_left_or_right() -> None:
    options = {"text": "Hi", "colors": [(0, 255, 0)], "text_position": 0.5}
    left = TextEffect(W, H, {**options, "text_direction": "left"})
    right = TextEffect(W, H, {**options, "text_direction": "right"})
    t0, t1 = 2.0, 2.5  # the text is fully on the canvas
    assert _text_x(left.render(left.started + t1)) < _text_x(
        left.render(left.started + t0)
    )
    assert _text_x(right.render(right.started + t1)) > _text_x(
        right.render(right.started + t0)
    )


def test_text_runs_up_and_rejects_unknown_directions() -> None:
    effect = TextEffect(W, H, {"text": "Hi", "text_direction": "up"})
    frame = effect.render(effect.started + 0.1)
    assert _lit(frame) > 0
    with pytest.raises(ValueError, match="text_direction"):
        effect.update({"text_direction": "sideways"})


def test_text_runs_diagonally() -> None:
    effect = TextEffect(W, H, {"text": "Hi", "text_direction": "diagonal_up"})
    ys = []
    for t in (1.0, 2.0, 3.0):
        frame = effect.render(effect.started + t)
        rows = [i // W for i, p in enumerate(frame.getdata()) if any(p)]
        ys.append(min(rows))
    assert ys[0] > ys[1] > ys[2]  # rising


def test_text_letters_take_the_colours_in_turn() -> None:
    colors = [(255, 0, 0), (0, 0, 255)]
    effect = TextEffect(W, H, {"text": "AB", "colors": colors})
    shown = set(effect._strip.getdata())
    assert any(r > 150 and b == 0 for r, _, b in shown)  # red letter
    assert any(b > 150 and r == 0 for r, _, b in shown)  # blue letter


def test_zones_cycle_the_colours() -> None:
    colors = [(255, 0, 0), (0, 0, 255)]
    effect = ZonesEffect(W, H, {"colors": colors, "transition": 0, "cycle": True})
    effect.grid = GRID
    start = effect._cycle_began
    first = effect.render(start).getpixel((5, H // 2))
    later = effect.render(start + 2.0).getpixel((5, H // 2))  # one step on
    assert first == (255, 0, 0) and later == (0, 0, 255)


def test_text_gradient_and_cycling_colours() -> None:
    colors = [(255, 0, 0), (0, 0, 255)]
    gradient = TextEffect(
        W, H, {"text": "ABCDE", "colors": colors, "text_color_mode": "gradient"}
    )
    shown = set(gradient._strip.getdata())
    assert any(r > 60 and b > 60 for r, _, b in shown)  # mixed in the middle
    cycle = TextEffect(
        W, H, {"text": "AB", "colors": colors, "text_color_mode": "cycle"}
    )
    cycle.render(cycle.started + 0.0)
    assert cycle.color == (255, 0, 0)
    cycle.render(cycle.started + 2.0)
    assert cycle.color == (0, 0, 255)


@pytest.mark.parametrize("name", ["rain", "matrix", "fireworks", "shooting_stars"])
def test_particle_effects_take_density(name: str) -> None:
    sparse = EFFECTS[name](W, H, {"colors": [(255, 255, 255)], "density": 0.0})
    dense = EFFECTS[name](W, H, {"colors": [(255, 255, 255)], "density": 1.0})
    for effect in (sparse, dense):
        effect._rng.seed(1)
    lit = []
    for effect in (sparse, dense):
        total = 0
        for step in range(150):
            total += _lit(effect.render(100 + step / 30))
        lit.append(total)
    assert lit[1] > lit[0]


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


def test_panels_grow_into_the_pixels_next_to_them() -> None:
    """LED cells at tips sample pixels just beside the panel: those light too."""
    from custom_components.lametric_local_extended.sky_pixels import (
        PANEL_MARGIN,
        PanelGeometry,
    )

    grid = Grid(
        40,
        20,
        (
            Panel("a", "t64", 0, (Point(0, 0), Point(10, 10), Point(0, 20))),
            Panel("b", "t64", 0, (Point(40, 0), Point(40, 20), Point(30, 10))),
        ),
    )
    geometry = PanelGeometry(grid, 40, 20)
    labels = geometry.labels
    assert labels.getpixel((2, 10)) == 1  # inside the left panel
    assert labels.getpixel((10 + PANEL_MARGIN - 1, 10)) == 1  # beside its tip
    assert labels.getpixel((10 + PANEL_MARGIN + 3, 10)) == 0  # further away
    assert labels.getpixel((38, 10)) == 2  # the right panel keeps its own
    assert geometry.coverage.getpixel((10 + PANEL_MARGIN - 1, 10)) == 255
    assert geometry.panel_masks[0].getpixel((10 + PANEL_MARGIN - 1, 10)) == 255
    assert geometry.panel_masks[1].getpixel((10 + PANEL_MARGIN - 1, 10)) == 0


def test_zones_light_the_margin_in_the_panel_colour() -> None:
    effect = ZonesEffect(W, H, {"colors": [(255, 0, 0), (0, 0, 255)], "transition": 0})
    effect.grid = GRID
    frame = effect.render(0)
    # the left panel's tip lies at x = 50 / 110 * 90 = 40.9 (middle row)
    assert frame.getpixel((42, H // 2)) == (255, 0, 0)


def test_each_led_cell_lights_its_own_panel() -> None:
    """A t64 panel has 8 cells per leg; each cell's pixel belongs to the panel."""
    from custom_components.lametric_local_extended.sky_pixels import (
        PanelGeometry,
        _cell_centres,
        _cells_per_side,
    )

    assert _cells_per_side("t64") == 8
    assert _cells_per_side("odd") == 8
    grid = Grid(
        50,
        30,
        (
            Panel("a", "t64", 135, (Point(42, 14), Point(34, 14), Point(42, 6))),
            Panel("b", "t64", 315, (Point(34, 14), Point(42, 14), Point(34, 22))),
            Panel("c", "t64", 180, (Point(28, 12), Point(24, 16), Point(24, 8))),
        ),
    )
    geometry = PanelGeometry(grid, 43, 23)
    for number, poly in enumerate(geometry.polygons, start=1):
        centres = _cell_centres(poly, 8)
        assert len(centres) == 36
        shown = [geometry.labels.getpixel((int(x), int(y))) for x, y in centres]
        assert 0 not in shown  # no cell shows an unlit pixel
        assert shown.count(number) >= 30  # only a few share a pixel at the seam


def test_gif_plays_on_the_panels() -> None:
    from custom_components.lametric_local_extended.sky_gif import (
        GIF_FITS,
        GifEffect,
    )

    sprite = Image.new("RGBA", (16, 16), (255, 200, 0, 255))
    second = Image.new("RGBA", (16, 16), (0, 0, 255, 255))
    data = io.BytesIO()
    sprite.save(data, "GIF", save_all=True, append_images=[second], duration=100)
    for fit in GIF_FITS:
        effect = GifEffect(W, H, {"gif_image": data.getvalue(), "fit": fit})
        effect.grid = GRID
        frame = effect.render(10.0)
        assert frame.size == (W, H)
        assert frame.getpixel((W // 2, 1)) == effect.background
        assert _lit(frame) > 0
    effect = GifEffect(W, H, {})  # the built-in heart
    effect.grid = GRID
    assert _lit(effect.render(1.0)) > 0
    with pytest.raises(ValueError):
        GifEffect(W, H, {"gif_image": b"not a picture"})
    with pytest.raises(ValueError):
        GifEffect(W, H, {"fit": "stretch"})


def test_candles_kinds_sizes_and_arrangements() -> None:
    from custom_components.lametric_local_extended.sky_animations import CandleEffect

    scattered = CandleEffect(W, H, {"density": 1.0})
    scattered.grid = GRID
    assert _lit(scattered.render(100)) > 0
    candles = scattered._candles
    assert candles is not None and len(candles) > len(GRID.panels)
    assert len({c.style for c in candles}) > 1  # mixed kinds
    assert len({round(c.flame_h, 1) for c in candles}) > 1  # different sizes
    scattered.update({"shuffle": 1})
    assert scattered._candles is None  # placed anew with the next frame
    per_panel = CandleEffect(W, H, {"candle_layout": "panels", "candle_style": "taper"})
    per_panel.grid = GRID
    per_panel.render(100)
    assert len(per_panel._candles) == len(GRID.panels)
    assert {c.style for c in per_panel._candles} == {"taper"}
    with pytest.raises(ValueError, match="candle_style"):
        per_panel.update({"candle_style": "lantern"})


def test_a_few_large_candles() -> None:
    from custom_components.lametric_local_extended.sky_animations import CandleEffect

    effect = CandleEffect(W, H, {"candle_count": 2, "size": 1.0})
    effect.grid = GRID
    effect.render(100)
    assert effect._candles is not None and len(effect._candles) == 2
    with pytest.raises(ValueError, match="candle_count"):
        effect.update({"candle_count": 999})


def test_gif_crop_shows_the_chosen_part() -> None:
    from custom_components.lametric_local_extended.sky_gif import GifEffect

    # 200 x 200: left half red, right half blue
    picture = Image.new("RGB", (200, 200), (255, 0, 0))
    picture.paste((0, 0, 255), (100, 0, 200, 200))
    data = io.BytesIO()
    picture.save(data, "PNG")

    def colours(crop_x: float) -> set:
        effect = GifEffect(
            W, H, {"gif_image": data.getvalue(), "fit": "crop", "crop_x": crop_x}
        )
        effect.grid = GRID
        frame = effect.render(1.0)
        return {c for c in frame.getdata() if c != effect.background}

    assert colours(0.0) == {(255, 0, 0)}
    assert colours(1.0) == {(0, 0, 255)}
    with pytest.raises(ValueError):
        GifEffect(W, H, {"fit": "crop", "crop_y": 2})


def test_gif_made_for_the_canvas_is_shown_one_to_one() -> None:
    from custom_components.lametric_local_extended.sky_gif import GifEffect

    picture = Image.new("RGB", (W, H), (0, 0, 0))
    for x in range(W):
        for y in range(H):
            picture.putpixel((x, y), (x * 2 % 256, y * 3 % 256, 200))
    data = io.BytesIO()
    picture.save(data, "PNG")
    for fit in ("sprite", "fill", "crop", "tile"):
        effect = GifEffect(W, H, {"gif_image": data.getvalue(), "fit": fit})
        effect.grid = GRID
        frame = effect.render(1.0)
        lit = [
            (x, y)
            for x in range(W)
            for y in range(H)
            if frame.getpixel((x, y)) != effect.background
        ]
        assert lit and all(frame.getpixel(p) == picture.getpixel(p) for p in lit), fit
