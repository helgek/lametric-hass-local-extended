"""How the settings of LaMetric SKY effects (apps) are described.

The descriptions come from each app's settings page on the SKY (see
``settings_analysis``); apps whose page could not be read yet fall back to a
description derived from their current settings values.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

KIND_PERCENT = "percent"  # slider 0-100, stored as string
KIND_SWITCH = "switch"  # boolean
KIND_CHOICE = "choice"  # fixed options, stored as int
KIND_MASK = "mask"  # surface style ("Style")
KIND_COLOR_LIST = "color_list"  # list of "#rrggbb"
KIND_GRADIENT = "gradient"  # {"name", "style", "values": [{"color", "position"}]}
KIND_HSV_COLOR = "hsv_color"  # color_h (0-360), color_s / color_v (0-255)
KIND_RAW_NUMBER = "raw_number"  # free number (debug ranges etc.)
KIND_FLAG_LIST = "flag_list"  # [{"image": "res/assets/flags/x.png", "name"}]
KIND_CLOCK_ICON = "clock_icon"  # {"id"?, "name", "icon": data URI}
KIND_HEX_COLOR = "hex_color"  # single "#rrggbb"
KIND_GIF_LIST = "gif_list"  # [{"icon": data URI, "id"?, "name"?}], max 25
# Settings worked out by running the app's settings page (live_page): what
# they offer and what changing them writes comes from the page itself
KIND_LIVE_CHOICE = "live_choice"  # one of the choices the page shows now
KIND_LIVE_ITEM = "live_item"  # an entry of a list the page loads (a pattern)
KIND_LIVE_COLOR = "live_color"  # a colour the page lets you pick
LIVE_KINDS = frozenset({KIND_LIVE_CHOICE, KIND_LIVE_ITEM, KIND_LIVE_COLOR})
# Answers of the app actions a page asks (merged into the settings for rules:
# "@action:settings.alignmentVisibility|verticalOffset")
PAGE_DATA_KEY = "@page_data"

MAX_GIFS = 25
# Debug settings that start enabled anyway (asked for by users)
ENABLED_DEBUG_SETTINGS: dict[str, frozenset[str]] = {
    "com.lametric.effects.patchworks": frozenset({"darker"}),
}

_HEX_COLOR = re.compile(r"#[0-9a-fA-F]{6}")
_NUMBER = re.compile(r"-?\d+(\.\d+)?")
_FALLBACK_SKIP = frozenset({"_title", "rotate", "collisions"})

# Apps whose settings hold mostly internal data: without an analysis of their
# page, no settings are guessed from the values (they would be wrong).
SPECIAL_PACKAGES = frozenset(
    {"com.lametric.clock", "com.lametric.icon.sky", "com.lametric.effects.patchworks"}
)


@dataclass(frozen=True, slots=True)
class FieldOption:
    """One option of a choice field."""

    label: str
    value: Any


@dataclass(frozen=True, slots=True)
class EffectField:
    """One setting of an effect."""

    key: str
    label: str
    kind: str
    options: tuple[FieldOption, ...] = ()
    min_colors: int = 1
    max_colors: int = 10
    keys: tuple[str, ...] = ()
    # Value the LaMetric app assumes while the setting was never saved
    default: Any = None
    # Only shown while other settings match, as in the LaMetric app:
    # "key" (switch on), "!key" (switch off) or "key=value"; several = all
    requires: str | tuple[str, ...] | None = None
    # Only on the app's hidden Debug tab (slider ranges and similar)
    debug: bool = False
    # Live settings: where the control is on the page (sub-page titles,
    # control title, occurrence)
    locator: tuple[str, ...] = ()

    @property
    def requires_all(self) -> tuple[str, ...]:
        """All conditions of the setting (empty: always shown)."""
        if self.requires is None:
            return ()
        return (self.requires,) if isinstance(self.requires, str) else self.requires

    @property
    def fixed_colors(self) -> bool:
        """Colour list with a fixed number of colours (no add/remove)."""
        return self.kind == KIND_COLOR_LIST and self.min_colors == self.max_colors

    def available_in(self, settings: dict[str, Any]) -> bool:
        """Return whether the setting exists in a widget's settings.

        For nested keys ("a.b.c") only the top-level object has to exist;
        the app creates the inner parts on first use. Settings with a default
        are always available (the app writes them on first change).
        """
        if not all(_requirement_met(r, settings) for r in self.requires_all):
            return False
        if self.default is not None:
            return True
        return all(k.split(".")[0] in settings for k in (self.keys or (self.key,)))


@dataclass(frozen=True, slots=True)
class EffectMeta:
    """Settings description of one app."""

    package: str
    title: str
    fields: tuple[EffectField, ...] = field(default_factory=tuple)


def fallback_metadata(package: str, title: str, settings: dict[str, Any]) -> EffectMeta:
    """Derive metadata from current values (page not read yet)."""
    if package in SPECIAL_PACKAGES:
        return EffectMeta(package=package, title=title)
    fields: list[EffectField] = []
    for key, value in settings.items():
        if key in _FALLBACK_SKIP or key.endswith(("_min", "_max")):
            continue
        label = key.replace("_", " ").strip().capitalize()
        if key == "mask" and isinstance(value, dict):
            fields.append(EffectField(key=key, label="Style", kind=KIND_MASK))
        elif isinstance(value, bool):
            fields.append(EffectField(key=key, label=label, kind=KIND_SWITCH))
        elif isinstance(value, str) and _NUMBER.fullmatch(value):
            fields.append(EffectField(key=key, label=label, kind=KIND_PERCENT))
        elif (
            isinstance(value, list)
            and value
            and all(isinstance(v, str) and _HEX_COLOR.fullmatch(v) for v in value)
        ):
            fields.append(EffectField(key=key, label="Colors", kind=KIND_COLOR_LIST))
    return EffectMeta(package=package, title=title, fields=tuple(fields))


def _requirement_met(requires: str, settings: dict[str, Any]) -> bool:
    """Check "key" (on), "!key" (off) or "key=value" against the settings.

    "@source|path" (or "!@source|path") checks an answer the page asked the
    app for; while that answer is not known the setting is shown.
    """
    if requires.lstrip("!").startswith("@"):
        negate = requires.startswith("!")
        source, _, path = requires.lstrip("!")[1:].partition("|")
        answers = settings.get(PAGE_DATA_KEY)
        if not isinstance(answers, dict) or source not in answers:
            return True
        value = answers[source]
        found = get_path(value, path) if path and isinstance(value, dict) else value
        return bool(found) != negate
    if "=" in requires:
        key, _, wanted = requires.partition("=")
        return str(get_path(settings, key)) == wanted
    key = requires.removeprefix("!")
    return bool(get_path(settings, key)) != requires.startswith("!")


def get_path(settings: dict[str, Any] | None, key: str) -> Any:
    """Return the value at a dotted path ("color.scheme"), or ``None``."""
    value: Any = settings or {}
    for part in key.split("."):
        if not isinstance(value, dict):
            return None
        value = value.get(part)
    return value


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    """Convert "#rrggbb" to an RGB tuple."""
    value = value.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def rgb_to_hex(rgb: tuple[int, int, int] | list[int]) -> str:
    """Convert an RGB tuple to lower-case "#rrggbb"."""
    r, g, b = (max(0, min(255, int(c))) for c in rgb)
    return f"#{r:02x}{g:02x}{b:02x}"


def parse_color_list(text: str) -> list[str] | None:
    """Parse "#ff0000, #00ff00" into a list; ``None`` if anything is invalid."""
    parts = [p.strip().lower() for p in text.split(",")]
    if not parts or not all(_HEX_COLOR.fullmatch(p) for p in parts):
        return None
    return parts


def format_gradient(palette: dict[str, Any]) -> str:
    """Render a gradient as "#ff0000 0%, #ffff00 20%, ..."."""
    stops = palette.get("values") or []
    return ", ".join(
        f"{s['color'].lower()} {round(float(s['position']) * 100)}%" for s in stops
    )


_STOP = re.compile(r"(#[0-9a-fA-F]{6})\s*(?:@|\s)\s*(\d{1,3}(?:\.\d+)?)\s*%?")


def parse_gradient(text: str) -> dict[str, Any] | None:
    """Parse "#ff0000 0%, #0000ff 100%" into the device's gradient object."""
    stops: list[dict[str, Any]] = []
    for part in text.split(","):
        match = _STOP.fullmatch(part.strip())
        if not match:
            return None
        position = float(match.group(2))
        if not 0 <= position <= 100:
            return None
        stops.append({"color": match.group(1).lower(), "position": position / 100})
    if len(stops) < 2:
        return None
    return make_gradient(stops)


MAX_GRADIENT_STOPS = 19  # most stops that fit a 255-character gradient text


def make_gradient(stops: list[dict[str, Any]]) -> dict[str, Any]:
    """Build the device's gradient object from stops (color, position 0-1)."""
    stops = sorted(
        ({"color": s["color"].lower(), "position": s["position"]} for s in stops),
        key=lambda s: s["position"],
    )
    for stop in stops:
        if float(stop["position"]).is_integer():
            stop["position"] = int(stop["position"])
    css = ", ".join(f"{s['color']} {round(s['position'] * 100)}%" for s in stops)
    return {
        "name": "Custom",
        "style": f"background-image: linear-gradient(to top, {css});",
        "values": stops,
    }


def spread_evenly(colors: list[str]) -> dict[str, Any]:
    """Gradient with the colours spread evenly from 0 % to 100 %."""
    last = max(len(colors) - 1, 1)
    return make_gradient(
        [{"color": c, "position": round(i / last, 4)} for i, c in enumerate(colors)]
    )
