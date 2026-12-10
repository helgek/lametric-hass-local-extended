"""Ready-made stream templates of the "SKY Effects" device.

Every template is a set of stream renderer options (as for start_stream's
``renderer``), started with the "Stream template" select or the
``start_effect`` action (template), whose options can override any of them
(e.g. the colours of the album cover for "Music"). ``mask`` chooses the
streaming mask (an id from get_sky_masks, ``none`` for none); without it the
mask chosen in the "Streaming mask" select stays.
"""

from __future__ import annotations

from typing import Any, Final

TEMPLATE_OFF: Final = "Off"

_DEEP_BLUE = [(10, 16, 70), (35, 18, 95), (10, 40, 110)]

TEMPLATES: Final[dict[str, dict[str, Any]]] = {
    # ---- calm ----------------------------------------------------------
    "Starry sky": {
        "effect": "gradient",
        "colors": _DEEP_BLUE,
        "gradient_angle": 90,
        "transition": 3,
        "fading_pixels": {"fade_speed": 0.008, "pixel_base": 0.25},
    },
    "Starry sky with clock": {
        "effect": "gradient",
        "colors": _DEEP_BLUE,
        "gradient_angle": 90,
        "transition": 3,
        "clock": True,
        "clock_color": (120, 140, 255),
        "fading_pixels": {"fade_speed": 0.008, "pixel_base": 0.08},
    },
    "Breathing": {
        "effect": "gradient",
        "colors": [(40, 90, 160), (90, 60, 170), (40, 140, 150)],
        "gradient_angle": 90,
        "transition": 3,
        # 4-7-8 breathing: 4 s in, 7 s hold, 8 s out
        "motion": {
            "effect": "breathe",
            "inhale_seconds": 4,
            "hold_seconds": 7,
            "exhale_seconds": 8,
            "breathe_floor": 0.15,
        },
    },
    "Focus": {
        "effect": "gradient",
        "colors": [(10, 40, 110), (20, 70, 140)],
        "gradient_angle": 90,
        "transition": 4,
        "clock": True,
        "clock_color": (200, 220, 255),
    },
    "Break": {
        "effect": "gradient",
        "colors": [(20, 130, 60), (90, 170, 40), (20, 150, 110)],
        "gradient_angle": 45,
        "transition": 4,
        "clock": True,
        "clock_color": (255, 255, 255),
        "motion": {"effect": "waves", "wave_count": 2, "wave_seconds": 6},
    },
    "Night": {
        "effect": "gradient",
        "colors": [(2, 2, 18), (6, 3, 24)],
        "gradient_angle": 90,
        "transition": 5,
        "clock": True,
        "clock_color": (70, 25, 0),
    },
    "Cinema": {
        "effect": "gradient",
        "colors": [(30, 12, 2), (12, 4, 20)],
        "gradient_angle": 0,
        "transition": 6,
    },
    # ---- colourful ------------------------------------------------------
    "Music": {
        "effect": "gradient",
        "colors": [(255, 0, 120), (0, 160, 255), (255, 180, 0)],
        "gradient_angle": 45,
        "transition": 2,
        "lift_brightness": True,
        "motion": {"effect": "waves", "wave_count": 2, "wave_seconds": 5},
    },
    "Party": {
        "effect": "gradient",
        "colors": [(255, 0, 140), (0, 220, 255), (255, 230, 0), (130, 0, 255)],
        "transition": 0.5,
        "dynamics": {
            "palette": [
                (255, 0, 140),
                (0, 220, 255),
                (255, 230, 0),
                (130, 0, 255),
                (0, 255, 90),
            ],
            "speed": 1.0,
        },
        "fading_pixels": {"fade_speed": 0.04, "pixel_base": 0.3},
    },
    "Sunset": {
        "effect": "gradient",
        "colors": [(255, 94, 0), (255, 0, 110), (90, 0, 160)],
        "gradient_angle": 45,
        "transition": 2,
    },
    "Ocean waves": {
        "effect": "gradient",
        "colors": [(0, 30, 90), (0, 110, 170), (0, 200, 210)],
        "gradient_angle": 90,
        "transition": 2,
        "motion": {"effect": "waves", "wave_count": 3, "wave_seconds": 5},
    },
    "Rainbow": {
        "effect": "gradient",
        "colors": [(255, 0, 0), (0, 255, 0), (0, 0, 255)],
        "transition": 1,
        "dynamics": {
            "palette": [
                (255, 0, 0),
                (255, 160, 0),
                (255, 255, 0),
                (0, 255, 0),
                (0, 120, 255),
                (160, 0, 255),
            ],
            "speed": 0.4,
        },
    },
    "Embers": {
        "effect": "gradient",
        "colors": [(255, 50, 0), (180, 10, 0), (255, 120, 0)],
        "gradient_angle": 270,
        "transition": 2,
        "motion": {"effect": "waves", "wave_count": 2, "wave_seconds": 6},
        "fading_pixels": {"fade_speed": 0.008, "pixel_base": 0.3},
    },
    "Northern lights": {
        "effect": "gradient",
        "colors": [(0, 255, 120), (0, 160, 200), (120, 0, 200)],
        "gradient_angle": 0,
        "transition": 2,
        "dynamics": {
            "palette": [
                (0, 255, 120),
                (0, 200, 180),
                (0, 120, 255),
                (120, 0, 200),
                (0, 255, 60),
            ],
            "speed": 0.15,
        },
    },
    # ---- weather (colours are set by an automation) ----------------------
    "Weather": {
        "effect": "gradient",
        "colors": [(255, 190, 40), (120, 180, 255)],
        "gradient_angle": 90,
        "transition": 4,
    },
    # ---- seasons and holidays ---------------------------------------------
    "Christmas": {
        "effect": "gradient",
        "colors": [(200, 0, 0), (0, 120, 30), (255, 190, 60)],
        "gradient_angle": 45,
        "transition": 3,
        "fading_pixels": {"fade_speed": 0.01, "pixel_base": 0.4},
    },
    "New Year's Eve": {
        "effect": "fireworks",
        "colors": [(255, 215, 0), (255, 60, 160), (80, 200, 255), (255, 255, 255)],
        "clock": True,
        "clock_color": (255, 255, 255),
    },
    "Halloween": {
        "effect": "gradient",
        "colors": [(255, 90, 0), (90, 0, 140)],
        "gradient_angle": 270,
        "transition": 2,
        "motion": {"effect": "waves", "wave_count": 1, "wave_seconds": 7},
    },
    "Easter": {
        "effect": "gradient",
        "colors": [(255, 230, 120), (170, 230, 150), (230, 170, 230), (150, 210, 255)],
        "gradient_angle": 30,
        "transition": 3,
    },
    "Valentine's Day": {
        "effect": "gradient",
        "colors": [(220, 0, 40), (255, 80, 140), (255, 170, 200)],
        "gradient_angle": 90,
        "transition": 3,
        "mask": "107",  # Hearts
    },
    "Spring": {
        "effect": "gradient",
        "colors": [(150, 230, 80), (255, 230, 90), (255, 150, 200)],
        "gradient_angle": 45,
        "transition": 3,
    },
    "Summer": {
        "effect": "gradient",
        "colors": [(255, 200, 0), (255, 120, 0), (0, 190, 220)],
        "gradient_angle": 90,
        "transition": 3,
        "motion": {"effect": "waves", "wave_count": 2, "wave_seconds": 6},
    },
    "Autumn": {
        "effect": "gradient",
        "colors": [(150, 60, 10), (230, 120, 0), (200, 40, 0), (230, 180, 30)],
        "gradient_angle": 270,
        "transition": 3,
    },
    "Winter": {
        "effect": "gradient",
        "colors": [(240, 250, 255), (150, 200, 255), (40, 90, 180)],
        "gradient_angle": 90,
        "transition": 3,
        "fading_pixels": {"fade_speed": 0.006, "pixel_base": 0.5},
    },
    # ---- fire --------------------------------------------------------------
    "Fireplace": {"effect": "fire", "flame_color": "orange"},
    "Fireplace (blue/orange)": {"effect": "fire", "flame_color": "blue/orange"},
    "Fireplace (low embers)": {
        "effect": "fire",
        "flame_color": "red",
        "flame_height": 0.3,
        "intensity": 0.5,
        "speed": 0.6,
        "sparks": 0.15,
    },
    "Blue fire": {"effect": "fire", "flame_color": "blue", "background": (0, 2, 20)},
    "Purple fire": {
        "effect": "fire",
        "flame_color": "purple",
        "background": (10, 0, 20),
    },
    "Green fire": {"effect": "fire", "flame_color": "green", "background": (0, 10, 0)},
    "Candles": {"effect": "candle", "flame_color": "orange"},
    "Candles (windy)": {"effect": "candle", "wind": 0.8, "intensity": 0.6},
    "Candles (pillars)": {
        "effect": "candle",
        "candle_style": "pillar",
        "density": 0.3,
        "size": 0.6,
    },
    "Candles (tapers)": {"effect": "candle", "candle_style": "taper", "density": 0.5},
    "Candles (tealights)": {
        "effect": "candle",
        "candle_style": "tealight",
        "density": 0.7,
        "size": 0.4,
    },
    "Candles (one per panel)": {"effect": "candle", "candle_layout": "panels"},
    "Candles (three large)": {
        "effect": "candle",
        "candle_style": "pillar",
        "candle_count": 3,
        "size": 1.0,
    },
    # ---- nature ------------------------------------------------------------
    "Aurora": {"effect": "aurora"},
    "Aurora (pink)": {
        "effect": "aurora",
        "colors": [(255, 60, 160), (160, 60, 255), (60, 120, 255)],
    },
    "Thunderstorm": {"effect": "storm"},
    "Snowfall": {"effect": "snow"},
    "Snow storm": {"effect": "snow", "density": 1.0, "wind": 0.7, "speed": 1.5},
    "Fireflies": {"effect": "fireflies"},
    "Ripples": {"effect": "water", "pattern": "ripples"},
    "Pool": {"effect": "water", "pattern": "pool", "speed": 0.7},
    # ---- flowing -----------------------------------------------------------
    "Lava lamp": {"effect": "lava"},
    "Lava lamp (blue)": {
        "effect": "lava",
        "colors": [(0, 140, 255), (0, 230, 200)],
        "background": (10, 0, 50),
    },
    "Plasma": {"effect": "plasma", "speed": 0.6},
    "Bubbles": {"effect": "bubbles"},
    "Warp speed": {"effect": "warp"},
    # ---- party and festive ------------------------------------------------
    "Confetti": {"effect": "confetti"},
    "Christmas lights": {"effect": "string_lights", "pattern": "twinkle"},
    "Christmas lights (warm white)": {
        "effect": "string_lights",
        "pattern": "twinkle",
        "colors": [(255, 170, 60)],
    },
    "Heartbeat": {"effect": "heartbeat", "bpm": 60},
    "Panel chase": {"effect": "panel_chase", "pattern": "chase"},
    "Panel wipe": {"effect": "panel_chase", "pattern": "wipe", "speed": 0.6},
    "Panel spiral": {"effect": "panel_chase", "pattern": "spiral"},
    # ---- pictures ------------------------------------------------------------
    "Pixel art": {"effect": "gif", "fit": "sprite"},
    "Pixel art on every panel": {"effect": "gif", "fit": "panels"},
    # ---- animations and pixel effects ------------------------------------
    "Fireworks": {
        "effect": "fireworks",
        "colors": [(255, 215, 0), (255, 60, 160), (80, 200, 255), (120, 255, 120)],
    },
    "Rain drops": {
        "effect": "rain",
        "colors": [(60, 140, 255), (150, 200, 255)],
        "background": (0, 4, 20),
    },
    "Matrix rain": {
        "effect": "matrix",
        "colors": [(0, 255, 70)],
        "background": (0, 6, 0),
    },
    "Shooting stars": {
        "effect": "shooting_stars",
        "colors": [(255, 255, 255), (180, 210, 255)],
        "background": (3, 5, 25),
    },
    "Level": {
        "effect": "level",
        "colors": [(0, 220, 80), (255, 200, 0), (255, 20, 0)],
        "level": 0.5,
        "bpm": 110,
    },
    "Zones": {
        "effect": "zones",
        "colors": [(255, 140, 40)],
        "transition": 1,
    },
    "Text": {
        "effect": "text",
        "text": "Hello",
        "colors": [(255, 255, 255)],
        "background": (0, 0, 30),
    },
}

# Template names offered in the select, "Off" first
TEMPLATE_OPTIONS: Final = [TEMPLATE_OFF, *TEMPLATES]

# Sources a stream can come from (sensor "Stream source")
SOURCE_TEMPLATE: Final = "template"
SOURCE_SCRIPT: Final = "script"
