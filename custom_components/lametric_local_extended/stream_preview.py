"""Previews of the stream templates without streaming (overview and animation).

Like the style overview / preview of the apps: every template is rendered
here, on the SKY's own panel layout, as the stream renderer would draw it
(effect, waves / breathing, sparkle, clock; masks are left out). The
overview shows one frame of every template with its name; the preview is a
short animated GIF of one template.
"""

from __future__ import annotations

import io
from collections.abc import Mapping
from datetime import datetime
from time import monotonic
from typing import Any

from PIL import Image, ImageChops, ImageDraw, ImageFont

from .sky_layout import SkyLayout, render_clock, stream_grid
from .sky_mask import draw_stream_preview
from .sky_render import FadingPixelsLayer

PREVIEW_FPS = 10
OVERVIEW_COLUMNS = 4
OVERVIEW_TILE = 240
WARM_UP_SECONDS = 3.0


def _template_frames(
    options: Mapping[str, Any],
    layout: SkyLayout,
    width: int,
    height: int,
    times: list[float],
) -> list[bytes]:
    """Frames of a template (renderer options) at seconds after its start."""
    # light imports this module's callers; import here to keep it light
    from .light import EFFECTS, MOTION_EFFECTS, START_RENDERER_SCHEMA  # noqa: PLC0415

    opts = dict(
        START_RENDERER_SCHEMA({k: v for k, v in options.items() if k != "mask"})
    )
    name = opts.pop("effect")
    clock = bool(opts.pop("clock", False))
    clock_color = opts.pop("clock_color", None)
    motion_spec = opts.pop("motion", None)
    fading_spec = opts.pop("fading_pixels", None)
    opts.pop("fps", None)
    opts.pop("icon", None)  # no icon pictures in previews
    effect = EFFECTS[name](width, height, opts)
    if getattr(effect, "NEEDS_LAYOUT", False):
        effect.grid = stream_grid(layout)  # type: ignore[attr-defined]
    motion = (
        MOTION_EFFECTS[motion_spec[0]](width, height, motion_spec[1])
        if motion_spec
        else None
    )
    fading = FadingPixelsLayer(width, height, **fading_spec) if fading_spec else None
    start = monotonic()
    frames: list[bytes] = []
    step = 1 / 15
    elapsed = 0.0
    for wanted in sorted(times):
        while elapsed + step <= wanted:  # animations need their steps
            elapsed += step
            effect.render(start + elapsed)
        elapsed = wanted
        now = start + wanted
        frame = effect.render(now)
        if motion is not None:
            frame = motion.apply(frame, now)
        if fading is not None:
            frame = ImageChops.multiply(frame, fading.level(now))
        data = frame.tobytes()
        if clock:
            color: tuple[int, int, int] = (
                (int(clock_color[0]), int(clock_color[1]), int(clock_color[2]))
                if clock_color
                else (255, 255, 255)
            )
            data = render_clock(
                data,
                width,
                height,
                layout,
                datetime.now(),
                color,
            )
        frames.append(data)
    return frames


def render_template_gif(
    options: Mapping[str, Any],
    layout: SkyLayout,
    width: int,
    height: int,
    seconds: float = 4.0,
    size: int = 360,
) -> bytes:
    """A short animation of a template on the panels, as GIF."""
    count = max(2, round(seconds * PREVIEW_FPS))
    times = [WARM_UP_SECONDS + i / PREVIEW_FPS for i in range(count)]
    pictures = [
        draw_stream_preview(layout, data, width, height, True, size)
        .convert("RGB")
        .quantize(colors=128)
        for data in _template_frames(options, layout, width, height, times)
    ]
    buffer = io.BytesIO()
    pictures[0].save(
        buffer,
        format="GIF",
        save_all=True,
        append_images=pictures[1:],
        duration=round(1000 / PREVIEW_FPS),
        loop=0,
        optimize=True,
    )
    return buffer.getvalue()


def render_templates_overview(
    templates: Mapping[str, Mapping[str, Any]],
    layout: SkyLayout,
    width: int,
    height: int,
) -> bytes:
    """One frame of every template with its name, in a grid, as PNG."""
    font = ImageFont.load_default()
    tiles: list[Image.Image] = []
    for name, options in templates.items():
        try:
            data = _template_frames(options, layout, width, height, [WARM_UP_SECONDS])[
                0
            ]
        except ValueError, KeyError:
            data = None
        picture = draw_stream_preview(layout, data, width, height, True, OVERVIEW_TILE)
        tile = Image.new("RGB", (picture.width, picture.height + 18), (16, 16, 16))
        tile.paste(picture, (0, 0), picture)
        ImageDraw.Draw(tile).text(
            (6, picture.height + 3), name, fill=(230, 230, 230), font=font
        )
        tiles.append(tile)
    if not tiles:
        raise ValueError("No templates")
    tile_w = max(tile.width for tile in tiles)
    tile_h = max(tile.height for tile in tiles)
    rows = (len(tiles) + OVERVIEW_COLUMNS - 1) // OVERVIEW_COLUMNS
    sheet = Image.new(
        "RGB", (tile_w * OVERVIEW_COLUMNS + 4, tile_h * rows + 4), (8, 8, 8)
    )
    for index, tile in enumerate(tiles):
        sheet.paste(
            tile,
            (
                2 + (index % OVERVIEW_COLUMNS) * tile_w,
                2 + (index // OVERVIEW_COLUMNS) * tile_h,
            ),
        )
    buffer = io.BytesIO()
    sheet.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()
