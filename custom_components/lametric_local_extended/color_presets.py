"""Colour presets for apps / effects with several colours.

Common palettes of LED and pixel-art projects, named after what they show
and the colours they set. At most 10 colours each (the most a colour list
takes and a good maximum for gradients); a list with fewer slots gets an even
selection of the colours, one that needs more repeats them.
"""

from __future__ import annotations

import math
import unicodedata
from collections.abc import Iterable
from typing import Any

PRESET_CUSTOM = "Custom"
MAX_PRESET_COLORS = 10

# name -> colours ("#rrggbb"), in order
COLOR_PRESETS: dict[str, tuple[str, ...]] = {
    "Classic rainbow (red, orange, yellow, green, blue, indigo, violet)": (
        "#ff0000",
        "#ff7f00",
        "#ffff00",
        "#00ff00",
        "#0000ff",
        "#4b0082",
        "#9400d3",
    ),
    "Full spectrum (10 hues from red to pink)": (
        "#ff0000",
        "#ff9900",
        "#ccff00",
        "#33ff00",
        "#00ff66",
        "#00ffff",
        "#0066ff",
        "#3300ff",
        "#cc00ff",
        "#ff0099",
    ),
    "Pastel rainbow (soft pink, peach, yellow, mint, sky blue, lilac)": (
        "#ffb3ba",
        "#ffdfba",
        "#ffffba",
        "#baffc9",
        "#bae1ff",
        "#d7baff",
    ),
    "Neon (magenta, cyan, lime, yellow, violet)": (
        "#ff00ff",
        "#00ffff",
        "#39ff14",
        "#ffff00",
        "#9d00ff",
    ),
    "Party (purple, magenta, red, orange, yellow)": (
        "#5500ab",
        "#84007c",
        "#b5004b",
        "#e5001b",
        "#e81700",
        "#b84700",
        "#ab7700",
        "#abab00",
    ),
    "Fire (dark red, red, orange, yellow)": (
        "#400000",
        "#b00000",
        "#ff2000",
        "#ff6000",
        "#ffa000",
        "#ffd000",
    ),
    "Lava (deep red, red, orange, light orange)": (
        "#5a0000",
        "#c00000",
        "#ff3300",
        "#ff8000",
        "#ffcc66",
    ),
    "Heat (red, orange, yellow, warm white)": (
        "#ff0000",
        "#ff5500",
        "#ffaa00",
        "#ffff00",
        "#ffffcc",
    ),
    "Ice (white, light blue, blue)": (
        "#e0ffff",
        "#a0e6ff",
        "#50b4ff",
        "#0078ff",
        "#0040c0",
    ),
    "Ocean (navy, blue, teal, aqua)": (
        "#000080",
        "#0040ff",
        "#0080c0",
        "#00b3b3",
        "#40e0d0",
        "#7fffd4",
    ),
    "Deep sea (dark blue, blue, teal)": (
        "#001a33",
        "#003366",
        "#004d99",
        "#0066cc",
        "#0080b3",
        "#00a3a3",
    ),
    "Aurora (green, teal, blue, purple)": (
        "#00ff7f",
        "#00e5a0",
        "#00bfff",
        "#4169e1",
        "#8a2be2",
    ),
    "Forest (dark green, green, olive, lime)": (
        "#004d00",
        "#006400",
        "#228b22",
        "#556b2f",
        "#6b8e23",
        "#9acd32",
    ),
    "Sunset (purple, magenta, red, orange, yellow)": (
        "#2e0854",
        "#7b1fa2",
        "#d81b60",
        "#f4511e",
        "#ff9800",
        "#ffd54f",
    ),
    "Sunrise (dark blue, purple, pink, orange, yellow)": (
        "#0d1b4c",
        "#5b2a86",
        "#c2185b",
        "#ff7043",
        "#ffca28",
    ),
    "Tropical (pink, orange, yellow, green, turquoise)": (
        "#ff1493",
        "#ff8c00",
        "#ffd700",
        "#32cd32",
        "#00ced1",
    ),
    "Synthwave (pink, purple, blue, cyan)": (
        "#ff00a0",
        "#c000ff",
        "#6000ff",
        "#0080ff",
        "#00f0ff",
    ),
    "Candy (pink, orchid, light blue, mint, cream)": (
        "#ff69b4",
        "#da70d6",
        "#87cefa",
        "#98fb98",
        "#fffacd",
    ),
    "Orange and teal (orange, light orange, teal, aqua)": (
        "#ff7f00",
        "#ffa64d",
        "#008080",
        "#00b3b3",
    ),
    "Spring (light green, yellow green, yellow, pink)": (
        "#7cfc00",
        "#adff2f",
        "#ffff66",
        "#ffb6c1",
        "#ff69b4",
    ),
    "Summer (yellow, orange, red orange, turquoise, blue)": (
        "#ffd700",
        "#ff8c00",
        "#ff4500",
        "#00ced1",
        "#1e90ff",
    ),
    "Autumn (brown, orange, gold, red, dark red)": (
        "#8b4513",
        "#d2691e",
        "#ff8c00",
        "#ffb300",
        "#b22222",
        "#800000",
    ),
    "Winter (white, ice blue, sky blue, steel blue, dark blue)": (
        "#ffffff",
        "#cfe8ff",
        "#87ceeb",
        "#4682b4",
        "#1e3a8a",
    ),
    "Christmas (red, green, white, gold)": (
        "#ff0000",
        "#00b000",
        "#ffffff",
        "#ffd700",
    ),
    "Halloween (orange, purple, green)": ("#ff6600", "#7f00ff", "#39ff14"),
    "Valentine (red, pink, light pink)": (
        "#ff0033",
        "#ff3399",
        "#ff99cc",
        "#ffccdd",
    ),
    "Easter (pastel yellow, green, blue, pink, lilac)": (
        "#fff5a5",
        "#c1f0c1",
        "#b5d8ff",
        "#ffc1dc",
        "#e0c3fc",
    ),
    "Warm white (candle to soft white)": (
        "#ff9329",
        "#ffb46b",
        "#ffc58f",
        "#ffd6aa",
    ),
    "Cool white (daylight to blue white)": (
        "#fff4e5",
        "#f0f8ff",
        "#e0ecff",
        "#cde4ff",
    ),
    "Gold (dark gold, gold, light gold)": (
        "#b8860b",
        "#daa520",
        "#ffd700",
        "#ffec8b",
    ),
    "Reds (dark red to light red)": (
        "#4d0000",
        "#8b0000",
        "#cc0000",
        "#ff0000",
        "#ff4d4d",
    ),
    "Oranges (dark orange to apricot)": (
        "#cc3300",
        "#ff5500",
        "#ff7f00",
        "#ffa040",
        "#ffc080",
    ),
    "Yellows (amber to lemon)": ("#ffbf00", "#ffd000", "#ffe135", "#fff44f"),
    "Greens (dark green to lime)": (
        "#004d00",
        "#008000",
        "#32cd32",
        "#7cfc00",
        "#adff2f",
    ),
    "Blues (navy to light blue)": (
        "#000080",
        "#0000cd",
        "#0047ab",
        "#1e90ff",
        "#87cefa",
    ),
    "Purples (dark purple to lavender)": (
        "#2e004f",
        "#4b0082",
        "#6a0dad",
        "#8a2be2",
        "#b388ff",
    ),
    "Pinks (deep pink to light pink)": (
        "#c71585",
        "#ff1493",
        "#ff69b4",
        "#ffb6c1",
    ),
    "Police (red, blue)": ("#ff0000", "#0000ff"),
    # two-colour pairs, also for apps that take exactly two colours
    "Fire and ice (orange, light blue)": ("#ff6a00", "#6ad1ff"),
    "Sunset duo (magenta, orange)": ("#ff1f8e", "#ff8c00"),
    "Ocean duo (navy, turquoise)": ("#002a7f", "#00e0d0"),
    "Forest duo (dark green, lime)": ("#0b5d1e", "#9be15d"),
    "Royal (purple, gold)": ("#5b1fa6", "#ffc300"),
    "Candy duo (pink, mint)": ("#ff6fb5", "#7dffc8"),
    "Neon duo (magenta, cyan)": ("#ff00ff", "#00ffff"),
    "Lava duo (red, yellow)": ("#ff1a00", "#ffd000"),
    "Twilight (indigo, rose)": ("#3a1c71", "#ff6f91"),
    "Citrus (orange, lime)": ("#ff8c00", "#a8ff00"),
    "Berry (crimson, violet)": ("#c2185b", "#7b1fa2"),
    "Mint and coral (mint, coral)": ("#3dffb5", "#ff6f61"),
    "Gold and teal (gold, teal)": ("#ffc107", "#008b8b"),
    "Warm and cool white (warm white, cool white)": ("#ffb46b", "#e0ecff"),
    "Peach and lavender (peach, lavender)": ("#ffb38a", "#b9a2ff"),
    "Emerald and ruby (green, red)": ("#00a86b", "#e0115f"),
}


def fit_colors(colors: tuple[str, ...] | list[str], least: int, most: int) -> list[str]:
    """The colours for a list taking ``least`` to ``most`` colours.

    Too many: an even selection keeping the first and last colour; too few:
    the colours repeated in order.
    """
    base = list(colors)
    colors = list(base)
    most = max(1, most)
    least = max(1, min(least, most))
    if len(colors) > most:
        if most == 1:
            return colors[:1]
        last = len(colors) - 1
        return [colors[round(i * last / (most - 1))] for i in range(most)]
    while len(colors) < least:
        colors.append(base[len(colors) % len(base)])
    return colors


def preset_for(
    colors: list[str],
    least: int,
    most: int,
    names: Iterable[str] | None = None,
    table: dict[str, tuple[str, ...]] = COLOR_PRESETS,
) -> str:
    """Name of the preset these colours come from, else Custom."""
    wanted = [c.lower() for c in colors]
    return next(
        (
            name
            for name in (table if names is None else names)
            if fit_colors(table[name], least, most) == wanted
        ),
        PRESET_CUSTOM,
    )


_Stops = list[tuple[float, tuple[int, int, int]]]

# Average colour difference (RGB distance, 0-441) along the whole gradient
# below which two gradients look alike
ALIKE = 25.0


def _rgb(color: str) -> tuple[int, int, int]:
    value = color.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def _color_at(
    stops: list[tuple[float, tuple[int, int, int]]], at: float
) -> list[float]:
    if at <= stops[0][0]:
        return list(stops[0][1])
    for (start, low), (end, high) in zip(stops, stops[1:], strict=False):
        if start <= at <= end:
            part = 0.0 if end == start else (at - start) / (end - start)
            return [low[i] + (high[i] - low[i]) * part for i in range(3)]
    return list(stops[-1][1])


def _stops(values: Any) -> _Stops:
    stops = [
        (float(s["position"]), _rgb(str(s["color"])))
        for s in values or []
        if isinstance(s, dict) and "position" in s and "color" in s
    ]
    return sorted(stops, key=lambda s: s[0])


def gradient_difference(first: Any, second: Any) -> float:
    """Average colour difference of two gradients' stops ("values")."""
    a, b = _stops(first), _stops(second)
    if not a or not b:
        return math.inf
    points = [i / 40 for i in range(41)]
    return sum(math.dist(_color_at(a, t), _color_at(b, t)) for t in points) / len(
        points
    )


# Themed presets, each in its own dropdown: key -> (dropdown name, presets)
FESTIVAL_PRESETS: dict[str, tuple[str, ...]] = {
    "Lunar New Year (red, gold)": ("#d40000", "#ffb300", "#ff2b2b", "#ffd700"),
    "Diwali (gold, orange, magenta, purple)": (
        "#ffc107",
        "#ff8f00",
        "#e91e63",
        "#8e24aa",
    ),
    "Holi (pink, yellow, green, blue, purple, orange)": (
        "#ff1493",
        "#ffeb3b",
        "#4caf50",
        "#2196f3",
        "#9c27b0",
        "#ff9800",
    ),
    "Ramadan and Eid (gold, green, deep blue, light gold)": (
        "#d4af37",
        "#1b5e20",
        "#0d47a1",
        "#ffe082",
    ),
    "Hanukkah (blue, white, silver, light blue)": (
        "#0038b8",
        "#ffffff",
        "#c0c0c0",
        "#4f83cc",
    ),
    "Nowruz (green, red, white, gold)": ("#2e7d32", "#c62828", "#ffffff", "#fbc02d"),
    "Day of the Dead (orange, magenta, purple, yellow, turquoise)": (
        "#ff6f00",
        "#e91e63",
        "#7b1fa2",
        "#ffd600",
        "#00bcd4",
    ),
    "Carnival (purple, gold, green)": ("#6a1b9a", "#ffd700", "#2e7d32"),
    "St. Patrick's Day (green, light green, gold, white)": (
        "#009a49",
        "#7cfc00",
        "#ffd700",
        "#ffffff",
    ),
    "Songkran (aqua, blue, white, light aqua)": (
        "#00e5ff",
        "#2979ff",
        "#ffffff",
        "#80deea",
    ),
    "Mid-Autumn Festival (gold, orange, red, cream)": (
        "#ffcc33",
        "#ff8c00",
        "#d84315",
        "#fff3c4",
    ),
    "Oktoberfest (blue, white)": ("#0066b3", "#ffffff"),
    "Thanksgiving (orange, brown, gold, red)": (
        "#e65100",
        "#6d4c41",
        "#ffb300",
        "#b71c1c",
    ),
    "New Year's Eve (gold, silver, white, midnight blue)": (
        "#ffd700",
        "#c0c0c0",
        "#ffffff",
        "#191970",
    ),
}
PRIDE_PRESETS: dict[str, tuple[str, ...]] = {
    "Rainbow pride (red, orange, yellow, green, blue, violet)": (
        "#e40303",
        "#ff8c00",
        "#ffed00",
        "#008026",
        "#004dff",
        "#750787",
    ),
    "Progress pride (brown, light blue, pink, white, "
    "red, orange, yellow, green, blue, violet)": (
        "#784f17",
        "#5bcefa",
        "#f5a9b8",
        "#ffffff",
        "#e40303",
        "#ff8c00",
        "#ffed00",
        "#008026",
        "#004dff",
        "#750787",
    ),
    "Transgender (light blue, pink, white, pink, light blue)": (
        "#5bcefa",
        "#f5a9b8",
        "#ffffff",
        "#f5a9b8",
        "#5bcefa",
    ),
    "Bisexual (magenta, lavender, blue)": ("#d60270", "#9b4f96", "#0038a8"),
    "Pansexual (pink, yellow, cyan)": ("#ff218c", "#ffd800", "#21b1ff"),
    "Non-binary (yellow, white, purple, black)": (
        "#fcf434",
        "#ffffff",
        "#9c59d1",
        "#2c2c2c",
    ),
    "Lesbian (dark orange, orange, white, pink, dark pink)": (
        "#d52d00",
        "#ff9a56",
        "#ffffff",
        "#d362a4",
        "#a30262",
    ),
    "Asexual (black, grey, white, purple)": (
        "#000000",
        "#a3a3a3",
        "#ffffff",
        "#800080",
    ),
    "Intersex (yellow, purple)": ("#ffd800", "#7902aa"),
    "Breast cancer awareness (pink shades)": (
        "#ff1493",
        "#ff69b4",
        "#ffc0cb",
        "#ffe4ec",
    ),
}
NATURE_PRESETS: dict[str, tuple[str, ...]] = {
    "Northern lights (green, teal, violet, magenta)": (
        "#00ff9c",
        "#00d4b4",
        "#7f5af0",
        "#d100d1",
    ),
    "Sahara (sand, ochre, burnt orange, brown)": (
        "#f4d29c",
        "#e3a857",
        "#c8742a",
        "#8b4513",
    ),
    "Coral reef (coral, turquoise, yellow, purple, blue)": (
        "#ff7f50",
        "#40e0d0",
        "#ffd700",
        "#9370db",
        "#00bfff",
    ),
    "Cherry blossom (pink, white, light pink, rose)": (
        "#ffb7c5",
        "#ffffff",
        "#ffd1dc",
        "#f48fb1",
    ),
    "Lavender field (lavender, purple, light lavender, olive)": (
        "#b57edc",
        "#8e44ad",
        "#c9a0dc",
        "#6b8e23",
    ),
    "Glacier (white, ice blue, light turquoise, turquoise)": (
        "#ffffff",
        "#d6f0ff",
        "#9be7ff",
        "#5ec8e5",
    ),
    "Rainforest (dark green, emerald, green, lime)": (
        "#0b3d0b",
        "#1e7b34",
        "#2ecc71",
        "#9be15d",
    ),
    "Volcano (dark red, red, orange, amber, yellow)": (
        "#3b0000",
        "#8b0000",
        "#ff3d00",
        "#ff9100",
        "#ffd600",
    ),
    "Meadow (green, yellow, white, sky blue)": (
        "#7cb342",
        "#fdd835",
        "#ffffff",
        "#64b5f6",
    ),
    "Deep space (navy, purple, violet, magenta, blue)": (
        "#0b0033",
        "#370075",
        "#8b00ff",
        "#ff00c8",
        "#0066ff",
    ),
}
CITY_PRESETS: dict[str, tuple[str, ...]] = {
    "Tokyo neon (magenta, cyan, violet, blue)": (
        "#ff00aa",
        "#00e5ff",
        "#a100ff",
        "#0047ff",
    ),
    "Las Vegas (gold, red, purple, white)": (
        "#ffd700",
        "#ff1744",
        "#aa00ff",
        "#ffffff",
    ),
    "Paris at night (gold, warm white, navy)": ("#ffcc33", "#ffe7b0", "#1a237e"),
    "Miami (pink, turquoise, orange, lavender)": (
        "#ff6ec7",
        "#00e5d4",
        "#ffa552",
        "#c3a6ff",
    ),
    "New York (taxi yellow, white, steel blue)": ("#ffd100", "#ffffff", "#4682b4"),
    "Hong Kong harbour (red, magenta, blue, green)": (
        "#ff1744",
        "#ff00ff",
        "#2979ff",
        "#00e676",
    ),
    "Venice (terracotta, teal, gold, wheat)": (
        "#d2691e",
        "#008080",
        "#ffd700",
        "#f5deb3",
    ),
}
ART_PRESETS: dict[str, tuple[str, ...]] = {
    "Bauhaus (red, yellow, blue, black)": ("#e53935", "#fdd835", "#1e88e5", "#000000"),
    "Mondrian (red, yellow, blue, white)": ("#dd0100", "#fac901", "#225095", "#ffffff"),
    "Starry night (deep blue, blue, yellow, cream)": (
        "#0b1f4f",
        "#1f4e9c",
        "#f2c12e",
        "#fff7d1",
    ),
    "Japanese woodblock (indigo, red, cream, teal)": (
        "#233c6b",
        "#c0392b",
        "#f5e6c8",
        "#2e8b8b",
    ),
    "Memphis 80s (pink, yellow, turquoise, purple, mint)": (
        "#ff71ce",
        "#fffb96",
        "#01cdfe",
        "#b967ff",
        "#05ffa1",
    ),
    "Art Deco (gold, black, cream, teal)": ("#d4af37", "#000000", "#f5f0e1", "#1f6f6f"),
    "Pop art (red, yellow, blue, pink)": ("#ff0000", "#ffeb00", "#0047ff", "#ff4fd8"),
    "Impressionist (lilac, sky blue, sage, peach)": (
        "#c8a2c8",
        "#87ceeb",
        "#9caf88",
        "#ffcba4",
    ),
}
SPORTS_PRESETS: dict[str, tuple[str, ...]] = {
    "Olympic rings (blue, yellow, black, green, red)": (
        "#0081c8",
        "#fcb131",
        "#000000",
        "#00a651",
        "#ee334e",
    ),
    "Medals (gold, silver, bronze)": ("#ffd700", "#c0c0c0", "#cd7f32"),
    "Football pitch (dark green, green, white)": ("#2e7d32", "#66bb6a", "#ffffff"),
    "Racing (red, white, black)": ("#ff0000", "#ffffff", "#000000"),
}
ACCESSIBLE_PRESETS: dict[str, tuple[str, ...]] = {
    "Okabe-Ito (orange, sky blue, green, yellow, blue, vermillion, purple)": (
        "#e69f00",
        "#56b4e9",
        "#009e73",
        "#f0e442",
        "#0072b2",
        "#d55e00",
        "#cc79a7",
    ),
    "Blue and orange (blue, orange, sky blue, vermillion)": (
        "#0072b2",
        "#e69f00",
        "#56b4e9",
        "#d55e00",
    ),
    "Viridis (purple, blue, teal, green, yellow)": (
        "#440154",
        "#3b528b",
        "#21918c",
        "#5ec962",
        "#fde725",
    ),
    "Cividis (navy, grey, khaki, yellow)": ("#00224e", "#575c6d", "#a59c74", "#fee838"),
    "Tol bright (blue, cyan, green, yellow, red, purple)": (
        "#4477aa",
        "#66ccee",
        "#228833",
        "#ccbb44",
        "#ee6677",
        "#aa3377",
    ),
}

# key -> (name in the dropdown's name, presets); all start disabled
THEMES: dict[str, tuple[str, dict[str, tuple[str, ...]]]] = {
    "festival": ("festival", FESTIVAL_PRESETS),
    "pride": ("pride", PRIDE_PRESETS),
    "nature": ("nature", NATURE_PRESETS),
    "city": ("city", CITY_PRESETS),
    "art": ("art", ART_PRESETS),
    "sports": ("sports", SPORTS_PRESETS),
    "accessible": ("color-blind", ACCESSIBLE_PRESETS),
}


# Left out for gradients: look like one of the LaMetric app's own gradients.
# A fixed list, so the options never change by themselves (automations may
# use them).
_GRADIENT_LEFT_OUT = frozenset(
    {
        "Cool white (daylight to blue white)",  # like "Cloudy Apple"
        "Peach and lavender (peach, lavender)",  # like "Mean Fruit"
    }
)

# Flags of all UN member states, the observer states (Vatican City, Palestine),
# Kosovo, Taiwan and the European Union: name (flag colours) -> colours in the
# flag's order (stripes top to bottom or left to right, then emblems). Offered
# only where the setting takes the colours of every flag; a gradient shows them
# as bands like the flag.
COUNTRY_PRESETS: dict[str, tuple[str, ...]] = {
    "Afghanistan (black, red, green)": (
        "#000000",
        "#d32011",
        "#007a36",
    ),
    "Albania (red, black)": (
        "#e41e20",
        "#000000",
    ),
    "Algeria (green, white, red)": (
        "#006233",
        "#ffffff",
        "#d21034",
    ),
    "Andorra (blue, yellow, red)": (
        "#10069f",
        "#fedf00",
        "#d50032",
    ),
    "Angola (red, black, yellow)": (
        "#cc092f",
        "#000000",
        "#ffcb00",
    ),
    "Antigua and Barbuda (red, black, blue, white, yellow)": (
        "#ce1126",
        "#000000",
        "#0072c6",
        "#ffffff",
        "#fcd116",
    ),
    "Argentina (light blue, white, light blue)": (
        "#74acdf",
        "#ffffff",
        "#74acdf",
    ),
    "Armenia (red, blue, orange)": (
        "#d90012",
        "#0033a0",
        "#f2a800",
    ),
    "Australia (blue, white, red)": (
        "#012169",
        "#ffffff",
        "#e4002b",
    ),
    "Austria (red, white, red)": (
        "#ed2939",
        "#ffffff",
        "#ed2939",
    ),
    "Azerbaijan (blue, red, green)": (
        "#00b5e2",
        "#ef3340",
        "#509e2f",
    ),
    "Bahamas (aquamarine, yellow, black)": (
        "#00abc9",
        "#fae042",
        "#000000",
    ),
    "Bahrain (red, white)": (
        "#ce1126",
        "#ffffff",
    ),
    "Bangladesh (green, red)": (
        "#006a4e",
        "#f42a41",
    ),
    "Barbados (blue, gold, black)": (
        "#00267f",
        "#ffc726",
        "#000000",
    ),
    "Belarus (red, green, white)": (
        "#c8313e",
        "#4aa657",
        "#ffffff",
    ),
    "Belgium (black, yellow, red)": (
        "#000000",
        "#fdda24",
        "#ef3340",
    ),
    "Belize (blue, red, white)": (
        "#003f87",
        "#ce1126",
        "#ffffff",
    ),
    "Benin (green, yellow, red)": (
        "#008751",
        "#fcd116",
        "#e8112d",
    ),
    "Bhutan (yellow, orange, white)": (
        "#ffd520",
        "#ff4e12",
        "#ffffff",
    ),
    "Bolivia (red, yellow, green)": (
        "#d52b1e",
        "#f9e300",
        "#007934",
    ),
    "Bosnia and Herzegovina (blue, yellow, white)": (
        "#002395",
        "#fecb00",
        "#ffffff",
    ),
    "Botswana (light blue, white, black)": (
        "#75aadb",
        "#ffffff",
        "#000000",
    ),
    "Brazil (green, yellow, blue)": (
        "#009c3b",
        "#ffdf00",
        "#002776",
    ),
    "Brunei (yellow, white, black, red)": (
        "#f7e017",
        "#ffffff",
        "#000000",
        "#cf1126",
    ),
    "Bulgaria (white, green, red)": (
        "#ffffff",
        "#00966e",
        "#d62612",
    ),
    "Burkina Faso (red, green, yellow)": (
        "#ef2b2d",
        "#009e49",
        "#fcd116",
    ),
    "Burundi (red, white, green)": (
        "#ce1126",
        "#ffffff",
        "#1eb53a",
    ),
    "Cabo Verde (blue, white, red, yellow)": (
        "#003893",
        "#ffffff",
        "#cf2027",
        "#f7d116",
    ),
    "Cambodia (blue, red, white)": (
        "#032ea1",
        "#e00025",
        "#ffffff",
    ),
    "Cameroon (green, red, yellow)": (
        "#007a5e",
        "#ce1126",
        "#fcd116",
    ),
    "Canada (red, white, red)": (
        "#ff0000",
        "#ffffff",
        "#ff0000",
    ),
    "Central African Republic (blue, white, green, yellow, red)": (
        "#003082",
        "#ffffff",
        "#289728",
        "#ffce00",
        "#d21034",
    ),
    "Chad (blue, yellow, red)": (
        "#002664",
        "#fecb00",
        "#c60c30",
    ),
    "Chile (white, red, blue)": (
        "#ffffff",
        "#d52b1e",
        "#0039a6",
    ),
    "China (red, yellow)": (
        "#ee1c25",
        "#ffff00",
    ),
    "Colombia (yellow, blue, red)": (
        "#fcd116",
        "#003893",
        "#ce1126",
    ),
    "Comoros (yellow, white, red, blue, green)": (
        "#ffc61e",
        "#ffffff",
        "#ce1126",
        "#3a75c4",
        "#3d8e33",
    ),
    "Congo (green, yellow, red)": (
        "#009543",
        "#fbde4a",
        "#dc241f",
    ),
    "Costa Rica (blue, white, red)": (
        "#002b7f",
        "#ffffff",
        "#ce1126",
    ),
    "Côte d'Ivoire (orange, white, green)": (
        "#f77f00",
        "#ffffff",
        "#009e60",
    ),
    "Croatia (red, white, blue)": (
        "#ff0000",
        "#ffffff",
        "#171796",
    ),
    "Cuba (blue, white, red)": (
        "#002a8f",
        "#ffffff",
        "#cf142b",
    ),
    "Cyprus (white, copper, green)": (
        "#ffffff",
        "#d57800",
        "#4e5b31",
    ),
    "Czechia (white, red, blue)": (
        "#ffffff",
        "#d7141a",
        "#11457e",
    ),
    "Democratic Republic of the Congo (sky blue, yellow, red)": (
        "#007fff",
        "#f7d618",
        "#ce1021",
    ),
    "Denmark (red, white)": (
        "#c8102e",
        "#ffffff",
    ),
    "Djibouti (light blue, green, white, red)": (
        "#6ab2e7",
        "#12ad2b",
        "#ffffff",
        "#d7141a",
    ),
    "Dominica (green, yellow, black, white, red)": (
        "#006b3f",
        "#fcd116",
        "#000000",
        "#ffffff",
        "#d41c30",
    ),
    "Dominican Republic (blue, white, red)": (
        "#002d62",
        "#ffffff",
        "#ce1126",
    ),
    "Ecuador (yellow, blue, red)": (
        "#ffdd00",
        "#034ea2",
        "#ed1c24",
    ),
    "Egypt (red, white, black)": (
        "#ce1126",
        "#ffffff",
        "#000000",
    ),
    "El Salvador (blue, white, blue)": (
        "#0047ab",
        "#ffffff",
        "#0047ab",
    ),
    "Equatorial Guinea (green, white, red, blue)": (
        "#3e9a00",
        "#ffffff",
        "#e32118",
        "#0073ce",
    ),
    "Eritrea (green, red, blue, yellow)": (
        "#12ad2b",
        "#ea0437",
        "#4189dd",
        "#ffc726",
    ),
    "Estonia (blue, black, white)": (
        "#0072ce",
        "#000000",
        "#ffffff",
    ),
    "Eswatini (blue, yellow, red, black, white)": (
        "#3e5eb9",
        "#ffd900",
        "#b10c0c",
        "#000000",
        "#ffffff",
    ),
    "Ethiopia (green, yellow, red, blue)": (
        "#078930",
        "#fcdd09",
        "#da121a",
        "#0f47af",
    ),
    "European Union (blue, yellow)": (
        "#003399",
        "#ffcc00",
    ),
    "Fiji (light blue, blue, white, red)": (
        "#68bfe5",
        "#012169",
        "#ffffff",
        "#c8102e",
    ),
    "Finland (white, blue)": (
        "#ffffff",
        "#002f6c",
    ),
    "France (blue, white, red)": (
        "#0055a4",
        "#ffffff",
        "#ef4135",
    ),
    "Gabon (green, yellow, blue)": (
        "#009e60",
        "#fcd116",
        "#3a75c4",
    ),
    "Gambia (red, white, blue, green)": (
        "#ce1126",
        "#ffffff",
        "#0c1c8c",
        "#3a7728",
    ),
    "Georgia (white, red)": (
        "#ffffff",
        "#ff0000",
    ),
    "Germany (black, red, gold)": (
        "#000000",
        "#dd0000",
        "#ffce00",
    ),
    "Ghana (red, yellow, green, black)": (
        "#ce1126",
        "#fcd116",
        "#006b3f",
        "#000000",
    ),
    "Greece (blue, white)": (
        "#0d5eaf",
        "#ffffff",
    ),
    "Grenada (red, yellow, green)": (
        "#ce1126",
        "#fcd116",
        "#007a5e",
    ),
    "Guatemala (sky blue, white, sky blue)": (
        "#4997d0",
        "#ffffff",
        "#4997d0",
    ),
    "Guinea (red, yellow, green)": (
        "#ce1126",
        "#fcd116",
        "#009460",
    ),
    "Guinea-Bissau (red, yellow, green, black)": (
        "#ce1126",
        "#fcd116",
        "#009e49",
        "#000000",
    ),
    "Guyana (green, white, yellow, black, red)": (
        "#009e49",
        "#ffffff",
        "#fcd116",
        "#000000",
        "#ce1126",
    ),
    "Haiti (blue, red, white)": (
        "#00209f",
        "#d21034",
        "#ffffff",
    ),
    "Honduras (blue, white, blue)": (
        "#0073cf",
        "#ffffff",
        "#0073cf",
    ),
    "Hungary (red, white, green)": (
        "#ce2939",
        "#ffffff",
        "#477050",
    ),
    "Iceland (blue, white, red)": (
        "#02529c",
        "#ffffff",
        "#dc1e35",
    ),
    "India (saffron, white, green)": (
        "#ff9933",
        "#ffffff",
        "#138808",
    ),
    "Indonesia (red, white)": (
        "#ff0000",
        "#ffffff",
    ),
    "Iran (green, white, red)": (
        "#239f40",
        "#ffffff",
        "#da0000",
    ),
    "Iraq (red, white, black, green)": (
        "#ce1126",
        "#ffffff",
        "#000000",
        "#007a3d",
    ),
    "Ireland (green, white, orange)": (
        "#169b62",
        "#ffffff",
        "#ff883e",
    ),
    "Israel (white, blue)": (
        "#ffffff",
        "#0038b8",
    ),
    "Italy (green, white, red)": (
        "#009246",
        "#ffffff",
        "#ce2b37",
    ),
    "Jamaica (green, yellow, black)": (
        "#009b3a",
        "#fed100",
        "#000000",
    ),
    "Japan (white, red)": (
        "#ffffff",
        "#bc002d",
    ),
    "Jordan (black, white, green, red)": (
        "#000000",
        "#ffffff",
        "#007a3d",
        "#ce1126",
    ),
    "Kazakhstan (sky blue, yellow)": (
        "#00afca",
        "#fec50c",
    ),
    "Kenya (black, red, green, white)": (
        "#000000",
        "#bb0000",
        "#006600",
        "#ffffff",
    ),
    "Kiribati (red, yellow, blue, white)": (
        "#ce1126",
        "#fcd116",
        "#003f87",
        "#ffffff",
    ),
    "Kosovo (blue, gold, white)": (
        "#244aa5",
        "#d0a650",
        "#ffffff",
    ),
    "Kuwait (green, white, red, black)": (
        "#007a3d",
        "#ffffff",
        "#ce1126",
        "#000000",
    ),
    "Kyrgyzstan (red, yellow)": (
        "#e8112d",
        "#ffef00",
    ),
    "Laos (red, blue, white)": (
        "#ce1126",
        "#002868",
        "#ffffff",
    ),
    "Latvia (carmine, white, carmine)": (
        "#9e3039",
        "#ffffff",
        "#9e3039",
    ),
    "Lebanon (red, white, green)": (
        "#ed1c24",
        "#ffffff",
        "#00a651",
    ),
    "Lesotho (blue, white, green, black)": (
        "#00209f",
        "#ffffff",
        "#009543",
        "#000000",
    ),
    "Liberia (red, white, blue)": (
        "#bf0a30",
        "#ffffff",
        "#002868",
    ),
    "Libya (red, black, green, white)": (
        "#e70013",
        "#000000",
        "#239e46",
        "#ffffff",
    ),
    "Liechtenstein (blue, red, gold)": (
        "#002b7f",
        "#ce1126",
        "#ffd83d",
    ),
    "Lithuania (yellow, green, red)": (
        "#fdb913",
        "#006a44",
        "#c1272d",
    ),
    "Luxembourg (red, white, light blue)": (
        "#ed2939",
        "#ffffff",
        "#00a1de",
    ),
    "Madagascar (white, red, green)": (
        "#ffffff",
        "#fc3d32",
        "#007e3a",
    ),
    "Malawi (black, red, green)": (
        "#000000",
        "#ce1126",
        "#339e35",
    ),
    "Malaysia (red, white, blue, yellow)": (
        "#cc0001",
        "#ffffff",
        "#010066",
        "#ffcc00",
    ),
    "Maldives (red, green, white)": (
        "#d21034",
        "#007e3a",
        "#ffffff",
    ),
    "Mali (green, yellow, red)": (
        "#14b53a",
        "#fcd116",
        "#ce1126",
    ),
    "Malta (white, red)": (
        "#ffffff",
        "#cf142b",
    ),
    "Marshall Islands (blue, orange, white)": (
        "#003893",
        "#dd7500",
        "#ffffff",
    ),
    "Mauritania (red, green, yellow)": (
        "#d01c1f",
        "#00a95c",
        "#ffd700",
    ),
    "Mauritius (red, blue, yellow, green)": (
        "#ea2839",
        "#1a206d",
        "#ffd500",
        "#00a551",
    ),
    "Mexico (green, white, red)": (
        "#006847",
        "#ffffff",
        "#ce1126",
    ),
    "Micronesia (light blue, white)": (
        "#75b2dd",
        "#ffffff",
    ),
    "Moldova (blue, yellow, red)": (
        "#0046ae",
        "#ffd200",
        "#cc092f",
    ),
    "Monaco (red, white)": (
        "#ce1126",
        "#ffffff",
    ),
    "Mongolia (red, blue, yellow)": (
        "#c4272f",
        "#015197",
        "#f9cf02",
    ),
    "Montenegro (red, gold)": (
        "#c40308",
        "#d3ae3b",
    ),
    "Morocco (red, green)": (
        "#c1272d",
        "#006233",
    ),
    "Mozambique (green, black, yellow, white, red)": (
        "#007168",
        "#000000",
        "#fce100",
        "#ffffff",
        "#d21034",
    ),
    "Myanmar (yellow, green, red, white)": (
        "#fecb00",
        "#34b233",
        "#ea2839",
        "#ffffff",
    ),
    "Namibia (blue, red, green, white, yellow)": (
        "#003580",
        "#d21034",
        "#009543",
        "#ffffff",
        "#ffce00",
    ),
    "Nauru (blue, yellow, white)": (
        "#002b7f",
        "#ffc61e",
        "#ffffff",
    ),
    "Nepal (crimson, blue, white)": (
        "#dc143c",
        "#003893",
        "#ffffff",
    ),
    "Netherlands (red, white, blue)": (
        "#ae1c28",
        "#ffffff",
        "#21468b",
    ),
    "New Zealand (blue, white, red)": (
        "#012169",
        "#ffffff",
        "#c8102e",
    ),
    "Nicaragua (blue, white, blue)": (
        "#0067c6",
        "#ffffff",
        "#0067c6",
    ),
    "Niger (orange, white, green)": (
        "#e05206",
        "#ffffff",
        "#0db02b",
    ),
    "Nigeria (green, white, green)": (
        "#008751",
        "#ffffff",
        "#008751",
    ),
    "North Korea (blue, white, red)": (
        "#024fa2",
        "#ffffff",
        "#ed1c27",
    ),
    "North Macedonia (red, yellow)": (
        "#ce2028",
        "#f9d616",
    ),
    "Norway (red, white, blue)": (
        "#ba0c2f",
        "#ffffff",
        "#00205b",
    ),
    "Oman (white, red, green)": (
        "#ffffff",
        "#db161b",
        "#008000",
    ),
    "Pakistan (green, white)": (
        "#01411c",
        "#ffffff",
    ),
    "Palau (light blue, yellow)": (
        "#4aadd6",
        "#ffde00",
    ),
    "Palestine (black, white, green, red)": (
        "#000000",
        "#ffffff",
        "#007a3d",
        "#ce1126",
    ),
    "Panama (white, red, blue)": (
        "#ffffff",
        "#d21034",
        "#005293",
    ),
    "Papua New Guinea (red, black, yellow)": (
        "#ce1126",
        "#000000",
        "#fcd116",
    ),
    "Paraguay (red, white, blue)": (
        "#d52b1e",
        "#ffffff",
        "#0038a8",
    ),
    "Peru (red, white, red)": (
        "#d91023",
        "#ffffff",
        "#d91023",
    ),
    "Philippines (blue, red, white, yellow)": (
        "#0038a8",
        "#ce1126",
        "#ffffff",
        "#fcd116",
    ),
    "Poland (white, red)": (
        "#ffffff",
        "#dc143c",
    ),
    "Portugal (green, red, yellow)": (
        "#006600",
        "#ff0000",
        "#ffcc00",
    ),
    "Qatar (white, maroon)": (
        "#ffffff",
        "#8a1538",
    ),
    "Romania (blue, yellow, red)": (
        "#002b7f",
        "#fcd116",
        "#ce1126",
    ),
    "Russia (white, blue, red)": (
        "#ffffff",
        "#0039a6",
        "#d52b1e",
    ),
    "Rwanda (blue, yellow, green)": (
        "#00a1de",
        "#fad201",
        "#20603d",
    ),
    "Saint Kitts and Nevis (green, yellow, black, red)": (
        "#009e49",
        "#fcd116",
        "#000000",
        "#ce1126",
    ),
    "Saint Lucia (light blue, yellow, black, white)": (
        "#65cfff",
        "#fcd116",
        "#000000",
        "#ffffff",
    ),
    "Saint Vincent and the Grenadines (blue, yellow, green)": (
        "#0072c6",
        "#fcd022",
        "#009e60",
    ),
    "Samoa (red, blue, white)": (
        "#ce1126",
        "#002b7f",
        "#ffffff",
    ),
    "San Marino (white, light blue)": (
        "#ffffff",
        "#5eb6e4",
    ),
    "São Tomé and Príncipe (green, yellow, red, black)": (
        "#12ad2b",
        "#ffce00",
        "#d21034",
        "#000000",
    ),
    "Saudi Arabia (green, white)": (
        "#006c35",
        "#ffffff",
    ),
    "Senegal (green, yellow, red)": (
        "#00853f",
        "#fdef42",
        "#e31b23",
    ),
    "Serbia (red, blue, white)": (
        "#c6363c",
        "#0c4076",
        "#ffffff",
    ),
    "Seychelles (blue, yellow, red, white, green)": (
        "#003f87",
        "#fcd856",
        "#d62828",
        "#ffffff",
        "#007a3d",
    ),
    "Sierra Leone (green, white, blue)": (
        "#1eb53a",
        "#ffffff",
        "#0072c6",
    ),
    "Singapore (red, white)": (
        "#ef3340",
        "#ffffff",
    ),
    "Slovakia (white, blue, red)": (
        "#ffffff",
        "#0b4ea2",
        "#ee1c25",
    ),
    "Slovenia (white, blue, red)": (
        "#ffffff",
        "#005da4",
        "#ed1c24",
    ),
    "Solomon Islands (blue, yellow, green, white)": (
        "#0051ba",
        "#fcd116",
        "#215b33",
        "#ffffff",
    ),
    "Somalia (light blue, white)": (
        "#4189dd",
        "#ffffff",
    ),
    "South Africa (red, white, green, yellow, black, blue)": (
        "#e03c31",
        "#ffffff",
        "#007749",
        "#ffb612",
        "#000000",
        "#001489",
    ),
    "South Korea (white, red, blue, black)": (
        "#ffffff",
        "#cd2e3a",
        "#0047a0",
        "#000000",
    ),
    "South Sudan (black, red, green, white, blue, yellow)": (
        "#000000",
        "#da121a",
        "#078930",
        "#ffffff",
        "#0f47af",
        "#fcdd09",
    ),
    "Spain (red, yellow, red)": (
        "#aa151b",
        "#f1bf00",
        "#aa151b",
    ),
    "Sri Lanka (maroon, gold, green, orange)": (
        "#8d153a",
        "#ffbe29",
        "#00534e",
        "#eb7400",
    ),
    "Sudan (red, white, black, green)": (
        "#d21034",
        "#ffffff",
        "#000000",
        "#007229",
    ),
    "Suriname (green, white, red, yellow)": (
        "#377e3f",
        "#ffffff",
        "#b40a2d",
        "#ecc81d",
    ),
    "Sweden (blue, yellow)": (
        "#006aa7",
        "#fecc00",
    ),
    "Switzerland (red, white)": (
        "#da291c",
        "#ffffff",
    ),
    "Syria (green, white, black, red)": (
        "#007a3d",
        "#ffffff",
        "#000000",
        "#ce1126",
    ),
    "Taiwan (red, blue, white)": (
        "#fe0000",
        "#000095",
        "#ffffff",
    ),
    "Tajikistan (red, white, green, yellow)": (
        "#cc0000",
        "#ffffff",
        "#006600",
        "#f8c300",
    ),
    "Tanzania (green, yellow, black, blue)": (
        "#1eb53a",
        "#fcd116",
        "#000000",
        "#00a3dd",
    ),
    "Thailand (red, white, blue)": (
        "#a51931",
        "#ffffff",
        "#2d2a4a",
    ),
    "Timor-Leste (red, yellow, black, white)": (
        "#dc241f",
        "#ffc726",
        "#000000",
        "#ffffff",
    ),
    "Togo (green, yellow, red, white)": (
        "#006a4e",
        "#ffce00",
        "#d21034",
        "#ffffff",
    ),
    "Tonga (red, white)": (
        "#c10000",
        "#ffffff",
    ),
    "Trinidad and Tobago (red, white, black)": (
        "#ce1126",
        "#ffffff",
        "#000000",
    ),
    "Tunisia (red, white)": (
        "#e70013",
        "#ffffff",
    ),
    "Turkey (red, white)": (
        "#e30a17",
        "#ffffff",
    ),
    "Turkmenistan (green, white, red)": (
        "#00843d",
        "#ffffff",
        "#d22630",
    ),
    "Tuvalu (light blue, blue, white, red, yellow)": (
        "#5b97b1",
        "#012169",
        "#ffffff",
        "#c8102e",
        "#ffce00",
    ),
    "Uganda (black, yellow, red, white)": (
        "#000000",
        "#fcdc04",
        "#d90000",
        "#ffffff",
    ),
    "Ukraine (blue, yellow)": (
        "#0057b7",
        "#ffd700",
    ),
    "United Arab Emirates (red, green, white, black)": (
        "#ff0000",
        "#00732f",
        "#ffffff",
        "#000000",
    ),
    "United Kingdom (blue, white, red)": (
        "#012169",
        "#ffffff",
        "#c8102e",
    ),
    "United States (red, white, blue)": (
        "#b22234",
        "#ffffff",
        "#3c3b6e",
    ),
    "Uruguay (white, blue, yellow)": (
        "#ffffff",
        "#0038a8",
        "#fcd116",
    ),
    "Uzbekistan (blue, white, green, red)": (
        "#0099b5",
        "#ffffff",
        "#1eb53a",
        "#ce1126",
    ),
    "Vanuatu (red, green, black, yellow)": (
        "#d21034",
        "#009543",
        "#000000",
        "#fdce12",
    ),
    "Vatican City (yellow, white)": (
        "#ffe000",
        "#ffffff",
    ),
    "Venezuela (yellow, blue, red, white)": (
        "#ffcc00",
        "#00247d",
        "#cf142b",
        "#ffffff",
    ),
    "Vietnam (red, yellow)": (
        "#da251d",
        "#ffff00",
    ),
    "Yemen (red, white, black)": (
        "#ce1126",
        "#ffffff",
        "#000000",
    ),
    "Zambia (green, red, black, orange)": (
        "#198a00",
        "#de2010",
        "#000000",
        "#ef7d00",
    ),
    "Zimbabwe (green, yellow, red, black, white)": (
        "#319208",
        "#ffd200",
        "#de2010",
        "#000000",
        "#ffffff",
    ),
}


# Most colours of a flag; country presets go to settings taking that many
MAX_FLAG_COLORS = max(len(colors) for colors in COUNTRY_PRESETS.values())


def banded(colors: list[str] | tuple[str, ...]) -> list[dict[str, Any]]:
    """Gradient stops showing the colours as equal bands (like a flag)."""
    count = len(colors)
    stops: list[dict[str, Any]] = []
    for i, color in enumerate(colors):
        stops.append({"color": color, "position": round(i / count, 4)})
        stops.append({"color": color, "position": round((i + 1) / count, 4)})
    return stops


def evenly(colors: list[str] | tuple[str, ...]) -> list[dict[str, Any]]:
    """Gradient stops with the colours spread evenly from 0 % to 100 %."""
    last = max(len(colors) - 1, 1)
    return [{"color": c, "position": round(i / last, 4)} for i, c in enumerate(colors)]


# Numbering ------------------------------------------------------------------
# Every preset list is sorted alphabetically and numbered ("07 Fire (dark red,
# red, orange, yellow)"), so a preset is quick to find in a long dropdown and
# in its overview picture, which shows the same numbers. A preset's number
# comes from its whole list: it is the same in every app / effect, also where
# presets that do not fit are left out (and a country's flag pictures share
# its number).


def _sort_key(name: str) -> str:
    """Alphabetical, accents ignored ("Côte d'Ivoire" with the C's)."""
    plain = unicodedata.normalize("NFKD", name)
    return "".join(c for c in plain if not unicodedata.combining(c)).casefold()


def plain_name(label: str) -> str:
    """A preset's name without its number ("07 Fire (…)" -> "Fire (…)")."""
    number, _, rest = label.partition(" ")
    return rest if number.isdigit() and rest else label


def number_labels(names: list[str]) -> list[str]:
    """ "01 First", "02 Second", ... (two digits, or three from 100 on)."""
    width = max(2, len(str(len(names))))
    return [f"{index:0{width}d} {name}" for index, name in enumerate(names, 1)]


def _number(table: dict[str, tuple[str, ...]]) -> None:
    """Sort and number a preset list in place (other tables refer to it)."""
    names = sorted(table, key=_sort_key)
    numbered = dict(zip(number_labels(names), (table[n] for n in names), strict=True))
    table.clear()
    table.update(numbered)


for _table in (COLOR_PRESETS, COUNTRY_PRESETS, *(t for _, t in THEMES.values())):
    _number(_table)

# Left out for gradients (numbered names)
GRADIENT_LEFT_OUT = frozenset(
    name for name in COLOR_PRESETS if plain_name(name) in _GRADIENT_LEFT_OUT
)
