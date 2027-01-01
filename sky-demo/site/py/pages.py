"""Drawing functions of the display pages, taken from its Home Assistant programs (generated, see README)."""
import base64
import colorsys
import io
import json
import logging
import math
import os
import random
import re
import sys
import types

from PIL import Image, ImageDraw, ImageFont

SRC = "lametric"
WAIT, CUSTOM = "waiting", "custom"
MEM = {}


def read_json(name, default):
    return json.loads(MEM[name]) if name in MEM else default


def write_json(name, data):
    MEM[name] = json.dumps(data)


FRAMES, BLEND, FPS = 24, 6, 10


TILE_W, TILE_H, PIC_W = 186, 106, 142


CARD = (40, 35, 31)


GROUPS = {
    "Calm": ["Starry sky", "Starry sky with clock", "Breathing", "Focus", "Break", "Night", "Cinema", "Sunset",
             "Ocean waves", "Weather"],
    "Nature": ["Northern lights", "Aurora", "Aurora (pink)", "Thunderstorm", "Snowfall", "Snow storm", "Fireflies",
               "Ripples", "Pool", "Rain drops", "Shooting stars"],
    "Fire": ["Fireplace", "Fireplace (blue/orange)", "Fireplace (low embers)", "Embers", "Blue fire", "Purple fire",
             "Green fire", "Candles", "Candles (windy)", "Candles (pillars)", "Candles (tapers)",
             "Candles (tealights)", "Candles (one per panel)", "Candles (three large)"],
    "Party": ["Music", "Party", "Rainbow", "Plasma", "Lava lamp", "Lava lamp (blue)", "Bubbles", "Warp speed",
              "Confetti", "Fireworks", "Heartbeat", "Panel chase", "Panel wipe", "Panel spiral", "Matrix rain",
              "Level"],
    "Seasons": ["Christmas", "New Year's Eve", "Halloween", "Easter", "Valentine's Day", "Spring", "Summer", "Autumn",
                "Winter", "Christmas lights", "Christmas lights (warm white)"],
    "Text": ["Text", "Zones"],
}


CLOCKS = {"White": (255, 255, 255), "Warm white": (255, 190, 110), "Amber": (255, 110, 0), "Red": (255, 0, 0),
          "Green": (0, 220, 80), "Blue": (60, 120, 255), "Pink": (255, 40, 150), "Dim amber": (70, 25, 0)}


PICTURES = ["Pixel art", "Pixel art on every panel"]


def load():
    """The integration's drawing modules without Home Assistant (nothing of it is started)."""
    def mod(name, **k):
        m = types.ModuleType(name)
        m.__dict__.update(k)
        sys.modules[name] = m
        return m
    mod("homeassistant")
    mod("homeassistant.core", HomeAssistant=object)
    mod("homeassistant.exceptions", HomeAssistantError=Exception)
    mod("homeassistant.util", dt=None)
    try:
        import resvg_py
    except ImportError:
        mod("resvg_py")
    pkg = mod("sky_src")
    pkg.__path__ = [SRC]
    mod("sky_src.const", LOGGER=logging.getLogger("sky_src"))
    import importlib
    names = ("sky_layout", "sky_gradient", "sky_pixels", "sky_animations", "sky_gif", "sky_motion", "sky_render",
             "sky_mask", "stream_templates")
    return types.SimpleNamespace(**{n: importlib.import_module("sky_src." + n) for n in names})


def sky_layout(L, d):
    def grid(g):
        return L.Grid(g["width"], g["height"], tuple(
            L.Panel(str(p.get("uuid", i)), p.get("type", "t64"), p.get("angle", 0),
                    tuple(L.Point(v["x"], v["y"]) for v in p["vertexes"])) for i, p in enumerate(g["panels"])))
    return L.SkyLayout(grid(d["pixel"]), grid(d["triangle"]), None)


def canvas(lay):
    pts = [p for panel in lay.pixel.panels for p in panel.vertexes]
    return max(p.x for p in pts), max(p.y for p in pts)


def panels_text(lay, w, h):
    by = {p.uuid: p for p in lay.pixel.panels}
    out = []
    for p in lay.triangle.panels:
        q = by.get(p.uuid)
        if q is None or len(q.vertexes) != 3 or len(p.vertexes) != 3:
            continue
        out.append(",".join(str(v) for pt in list(p.vertexes) + list(q.vertexes) for v in (pt.x, pt.y)))
    return "%d,%d;%s" % (w, h, ";".join(out))


def draw(m, lay, opts, w, h, n):
    """n frames of a template, FPS per second, after 3 s of running."""
    from datetime import datetime
    from PIL import Image, ImageChops
    from time import monotonic
    kinds = {"gradient": m.sky_gradient.GradientEffect, **m.sky_pixels.PIXEL_EFFECTS, **m.sky_animations.ANIMATIONS,
             "gif": m.sky_gif.GifEffect}
    moves = {"waves": m.sky_motion.WavesMotion, "breathe": m.sky_motion.BreatheMotion}
    o = {k: v for k, v in opts.items() if k not in ("mask", "fps", "icon") and v is not None}
    kind, clock, clock_color = o.pop("effect"), o.pop("clock", False), o.pop("clock_color", None)
    motion, fading = o.pop("motion", None), o.pop("fading_pixels", None)
    eff = kinds[kind](w, h, o)
    if getattr(eff, "NEEDS_LAYOUT", False):
        eff.grid = lay.pixel
    mv = None
    if motion:
        mo = dict(motion)
        mv = moves[mo.pop("effect")](w, h, mo)
    fl = m.sky_render.FadingPixelsLayer(w, h, **fading) if fading else None
    start, run, out = monotonic(), 0.0, []
    for j in range(n):
        t = 3.0 + j / FPS
        while run + 1 / 15 <= t:
            run += 1 / 15
            eff.render(start + run)
        f = eff.render(start + t)
        if mv:
            f = mv.apply(f, start + t)
        if fl:
            f = ImageChops.multiply(f, fl.level(start + t))
        f = f.convert("RGB")
        if clock:
            f = Image.frombytes("RGB", f.size, m.sky_layout.render_clock(
                f.tobytes(), w, h, lay, datetime.now(), tuple(clock_color or (255, 255, 255))))
        out.append(f)
    return out


def loop(frames):
    """FRAMES frames without a jump: the frames after the end fade into the first ones."""
    from PIL import Image
    out = list(frames[:FRAMES])
    for j in range(BLEND):
        out[j] = Image.blend(frames[FRAMES + j], frames[j], (j + 1) / (BLEND + 1))
    return out


def brightest(frames):
    """The frame that shows most of an effect with dark moments (fireworks, heartbeat)."""
    from PIL import ImageStat
    return max(frames, key=lambda f: sum(ImageStat.Stat(f).mean))


def tile(m, lay, frames, w, h):
    from PIL import Image
    pic = m.sky_mask.draw_stream_preview(lay, brightest(frames).tobytes(), w, h, True, PIC_W * 3)
    k = min(1 / 3, TILE_H / pic.height)
    pic = pic.resize((round(pic.width * k), round(pic.height * k)), Image.LANCZOS)
    out = Image.new("RGB", (TILE_W, TILE_H), CARD)
    out.paste(pic, ((TILE_W - pic.width) // 2, (TILE_H - pic.height) // 2), pic)
    return out


def strip_of(frames, w, h):
    from PIL import Image
    im = Image.new("RGB", (w, h * FRAMES))
    for j, f in enumerate(loop(frames)):
        im.paste(f, (0, j * h))
    return im


def text_of(tiles, items):
    """For the display: tiles~number`name`strip version|..."""
    return tiles + "~" + "|".join("%d`%s`%s" % (i["no"], i["name"], i["strip"].split("v=")[-1]) for i in items)


def controls(ui):
    """Rows of the settings: type, label, entity, value, extra."""
    for c in (ui or "").split("^"):
        f = c.split("~")
        if len(f) >= 6:
            yield f


def rgb_list(value):
    out = []
    for v in value.split("`"):
        on, _, hx = v.partition(",")
        if on == "1" and len(hx) == 6:
            out.append(tuple(int(hx[i:i + 2], 16) for i in (0, 2, 4)))
    return out


GRIDS = {"style": (4, 137, 98, 8, (12, 10, 113, 54)), "patchwork": (4, 137, 98, 8, (12, 10, 113, 54)),
         "icons": (4, 137, 98, 8, (12, 10, 113, 54)), "palette": (3, 186, 64, 8, (10, 9, 166, 26)),
         "gradient": (3, 186, 64, 8, (10, 9, 166, 26)), "country": (3, 186, 64, 8, (10, 9, 166, 26)),
         "library": (4, 153, 118, 8, (36, 8, 80, 80))}


PRE = "demo_sky_effects_"


NUM = {"speed": ("speed", 1, 1), "transition": ("transition", 1, 1), "level": ("level", 100, .5), "beat": ("bpm", 1, 110),
       "bars": ("bars", 1, 9), "flame_height": ("flame_height", 100, .6), "intensity": ("intensity", 100, .65),
       "sparks": ("sparks", 100, .3), "density": ("density", 100, .5), "size": ("size", 100, .5), "wind": ("wind", 100, 0),
       "text_position": ("text_position", 100, None), "text_size": ("text_size", 100, .5), "icon": ("icon", 1, 0),
       "candle_count_0_by_density": ("candle_count", 1, 0)}


SEL = {"flame_color": "flame_color", "pattern": "pattern", "direction": "direction", "candle_style": "candle_style",
       "candle_arrangement": "candle_layout", "level_arrangement": "level_mode", "text_direction": "text_direction",
       "text_color_mode": "text_color_mode"}


FIRST = {"flame_color": "orange", "candle_style": "mixed", "candle_arrangement": "scattered", "level_arrangement": "panels",
         "direction": "forward", "text_direction": "left", "text_color_mode": "letters"}


SPARKLE = {"smooth": True, "pixel_fill": 1.0, "fade_speed": 0.008, "pixel_base": 0.2}


ALWAYS = ("output", "music_player")


PRESETS = {"colors_preset_palettes": "COLOR_PRESETS", "colors_preset_countries_extra": "COUNTRY_PRESETS"}


ORDER = ("flame_color", "colors", "background", "angle", "waves", "wave_duration", "clock_color", "clock", "sparkle")


class Look:
    """A template with its settings: own changes of the integration, then the ones that wait."""

    def __init__(self, q):
        self.m = load()
        self.T = self.m.stream_templates.TEMPLATES
        self.no = int(q["no"])
        self.name = list(self.T)[self.no - 1]
        self.ents = q.get("ents") or []
        self.waiting = read_json(WAIT, {})
        w = self.waiting.get(self.name)
        self.reset, self.touched = bool(w and w.get("reset")), list(w["t"]) if w else []
        self.o = dict(w["o"]) if w else {**self.T[self.name], **self.kept()}
        self.effect()

    def kept(self):
        for path in ():
            d = read_json(path, {}).get("data")
            if isinstance(d, dict):
                return d.get(self.name) or {}
        return read_json(CUSTOM, {}).get(self.name) or {}

    def effect(self):
        m, o = self.m, self.o
        kinds = {"gradient": m.sky_gradient.GradientEffect, **m.sky_pixels.PIXEL_EFFECTS, **m.sky_animations.ANIMATIONS,
                 "gif": m.sky_gif.GifEffect}
        k = kinds[o["effect"]]
        self.takes = k.OPTIONS
        self.eff = k(43, 23, {a: b for a, b in o.items() if a not in (
            "effect", "mask", "fps", "icon", "clock", "clock_color", "motion", "fading_pixels", "_gradient")})

    def keep(self):
        self.waiting[self.name] = {"o": self.o, "t": self.touched, "reset": self.reset}
        write_json(WAIT, self.waiting)

    def value(self, key):
        v = self.o.get(key)
        return getattr(self.eff, key, None) if v is None else v

    def presets(self, key, options, overview=None):
        """label -> colors of a list of color presets."""
        if key in PRESETS:
            import importlib
            table = getattr(importlib.import_module("sky_src.color_presets"), PRESETS[key])
            return {n: [rgb(c) for c in v] for n, v in table.items()}
        if not overview:
            return {}
        svg = (raw(overview) or b"").decode("utf-8", "replace")
        rows = [[rgb(c) for c in re.findall(r'stop-color="(#[0-9a-fA-F]{6})"', g)]
                for g in re.findall(r"<linearGradient[^>]*>(.*?)</linearGradient>", svg)]
        names = [n for n in options if n != "Custom"]
        return dict(zip(names, rows)) if len(rows) == len(names) else {}

    def show(self, dom, key, spec, state):
        """State of a setting, None: this effect does not have it."""
        o = self.o
        if dom == "number":
            if key in NUM:
                opt, f, first = NUM[key]
                if ("icon_image" if key == "icon" else opt) not in self.takes:
                    return None
                if key == "icon" and state == "unavailable" and "icon" not in o:
                    return None
                v = o.get(opt) if key == "text_position" else self.value(opt)
                if key == "text_position" and v is None:
                    return -1.0
                return round(float(v if isinstance(v, (int, float)) else first or 0) * f, 3)
            if key == "angle":
                v = self.value("gradient_angle")
                return float(v or 0) if o["effect"] == "gradient" else None
            if key == "wave_duration":
                return float((o["motion"] or {}).get("wave_seconds") or 5) if o.get("motion") else None
            if key == "color_cycling":
                return round(float((o.get("dynamics") or {}).get("speed", 0)) * 100) if "dynamics" in self.takes else None
            if key == "frames_per_second":
                return float(o.get("fps") or 30)
        elif dom == "select":
            if key in ALWAYS:
                return state
            if key in SEL:
                if SEL[key] not in self.takes:
                    return None
                v = self.value(SEL[key])
                if key == "pattern":
                    spec = self.patterns() or spec
                return v if v in spec else FIRST.get(key, spec[0])
            if key == "clock_color":
                c = o.get("clock_color")
                return "Auto" if c is None else next((n for n, v in CLOCKS.items() if tuple(v) == tuple(c)), "Custom")
            if key == "mask":
                v = o.get("mask")
                if v is None:
                    return state
                return next((n for n in spec if n == v or n.endswith("(%s)" % v)), "none")
            if key in PRESETS and "colors" in self.takes:
                now = [tuple(c) for c in o.get("colors") or []]
                return next((n for n, v in self.presets(key, spec).items() if v == now), "Custom")
            if key == "gradient_preset_lametric" and "gradient_angle" in self.takes and len(spec) > 1:
                return o.get("_gradient") or "Custom"
        elif dom == "switch":
            if key == "clock":
                return "on" if o.get("clock") else "off"
            if key == "waves":
                return "on" if o.get("motion") else "off"
            if key == "sparkle":
                return "on" if o.get("fading_pixels") else "off"
            if key == "cycle_through_colors" and "cycle" in self.takes:
                return "on" if self.value("cycle") else "off"
            if key == "lift_dimmed_colors" and "lift_brightness" in self.takes:
                return "on" if o.get("lift_brightness", getattr(self.eff, "lift", False)) else "off"
        elif dom == "light":
            c = None
            if key == "background" and "background" in self.takes:
                c = o.get("background") or (0, 0, 0)
                return "%d,%s" % (any(c), hexa(c))
            if key == "clock_color_custom":
                c = o.get("clock_color")
                return "1," + hexa(c) if c else "0,000000"
            if key.startswith("color_") and key[6:].isdigit() and "colors" in self.takes:
                cs, i = o.get("colors") or [], int(key[6:]) - 1
                return "1," + hexa(cs[i]) if i < len(cs) else "0,000000"
        return None

    def ui(self):
        """As the settings list of the running effect, same order and kinds."""
        rows, cols, order = [], {}, []
        for e, label, state, spec in sorted(self.ents, key=lambda x: x[0]):
            dom, key = e.split(".")[0], e.split(".", 1)[1].replace(PRE, "")
            v = self.show(dom, key, spec or [], state)
            if v is None:
                continue
            ent = e if key in ALWAYS else "tpl.%d.%s" % (self.no, e)
            ll = label.lower()
            if dom == "select":
                if len(spec) > 12 or any(x in ll for x in ("preset", "style", "patchwork", "icon")):
                    kind = ("country" if "countries" in ll else "gradient" if "lametric" in ll else "style" if "style" in ll
                            else "palette" if "preset" in ll else "generic")
                    rows.append(["pick", label, ent, v, kind])
                else:
                    if key == "pattern":
                        spec = self.patterns() or spec
                    rows.append(["seg", label, ent, v, "`".join(spec)])
            elif dom == "switch":
                rows.append(["sw", label, ent, v, ""])
            elif dom == "number":
                rows.append(["num", label, ent, v, "`".join(str(float(x)) for x in spec)])
            else:
                g = label.split(" preset")[0].split(" - color")[0].split(" (")[0].strip()
                if g not in cols:
                    order.append(g)
                cols.setdefault(g, []).append((ent, v))
        for g in order:
            rows.append(["cols", g, cols[g][0][0], "`".join(v for _, v in cols[g]), "`".join(e for e, _ in cols[g])])
        return "^".join("~".join(str(x) for x in r + ["1"]) for r in rows)

    def patterns(self):
        A = self.m.sky_animations
        name = next((k for k, v in A.ANIMATIONS.items() if v is type(self.eff)), "")
        return list(A.PATTERNS.get(name, ()))

    def change(self, e, value, overview=None):
        dom, key = e.split(".")[0], e.split(".", 1)[1].replace(PRE, "")
        o, mark = self.o, key
        spec = next((x[3] for x in self.ents if x[0] == e), None) or []
        if dom == "number":
            v = float(value)
            if len(spec) == 3:
                v = min(max(v, spec[0]), spec[1])
            if key in NUM:
                opt, f, _ = NUM[key]
                o[opt] = int(v) if key in ("bars", "candle_count_0_by_density", "icon") else v / f
                if key == "text_position" and v < 0 or key == "icon" and v == 0:
                    o[opt] = None
            elif key == "angle":
                o["gradient_angle"] = v
                if o.get("motion") and o["motion"].get("effect") == "waves":
                    o["motion"] = {**o["motion"], "gradient_angle": v}
            elif key == "wave_duration":
                mo = o.get("motion") or {}
                o["motion"] = {"effect": "waves", "wave_count": 2, "wave_seconds": v}
                if mo.get("gradient_angle", o.get("gradient_angle")) is not None:
                    o["motion"]["gradient_angle"] = mo.get("gradient_angle", o.get("gradient_angle"))
            elif key == "color_cycling":
                cs = o.get("colors") or []
                o["dynamics"] = {"palette": cs, "speed": v / 100} if v > 0 and len(cs) > 1 else None
            elif key == "frames_per_second":
                o["fps"] = int(v)
            else:
                raise ValueError("unknown setting " + e)
        elif dom == "select":
            if key in PRESETS or key == "gradient_preset_lametric":
                cs = self.presets(key, spec, overview).get(value)
                if not cs:
                    if value == "Custom":
                        return
                    raise ValueError("no colors for " + value)
                self.colors(cs * 2 if o["effect"] == "gradient" and len(cs) < 2 else cs)
                if key == "gradient_preset_lametric":
                    o["_gradient"] = value
                mark = "colors"
            elif key == "mask":
                m = re.search(r"\(([^()]*)\)(?: \[\d+\])?$", value)
                o["mask"] = m.group(1) if m else "none"
            elif key == "clock_color":
                o["clock"] = True
                if value == "Custom":
                    o["clock_color"] = o.get("clock_color") or [255, 255, 255]
                else:
                    o["clock_color"] = CLOCKS.get(value)
            elif key in SEL:
                if key != "pattern" and spec and value not in spec or key == "pattern" and value not in self.patterns():
                    raise ValueError("%s: no %s" % (e, value))
                o[SEL[key]] = value
                if key == "flame_color":
                    o.pop("colors", None)
                    if "colors" in self.touched:
                        self.touched.remove("colors")
            else:
                raise ValueError("unknown setting " + e)
        elif dom == "switch":
            on = str(value) in ("1", "on")
            if key == "clock":
                o["clock"] = on
            elif key == "waves":
                o["motion"] = None
                if on:
                    o["motion"] = {"effect": "waves", "wave_count": 2, "wave_seconds": 5.0}
                    if o.get("gradient_angle") is not None:
                        o["motion"]["gradient_angle"] = o["gradient_angle"]
            elif key == "sparkle":
                o["fading_pixels"] = dict(SPARKLE) if on else None
            elif key == "cycle_through_colors":
                o["cycle"] = on
            elif key == "lift_dimmed_colors":
                o["lift_brightness"] = on
            else:
                raise ValueError("unknown setting " + e)
        elif dom == "light":
            c = None if value == "off" else rgb(value[-6:])
            if key == "background":
                o["background"] = c or [0, 0, 0]
            elif key == "clock_color_custom":
                mark = "clock_color"
                o["clock"], o["clock_color"] = True, c
            elif key.startswith("color_") and key[6:].isdigit():
                i, cs, mark = int(key[6:]) - 1, [list(x) for x in o.get("colors") or []], "colors"
                if c is None:
                    if i >= len(cs) or len(cs) <= (2 if o["effect"] == "gradient" else 1):
                        return
                    del cs[i]
                else:
                    cs += [c] * (i + 1 - len(cs))
                    cs[i] = c
                self.colors(cs)
            else:
                raise ValueError("unknown setting " + e)
        else:
            raise ValueError("unknown setting " + e)
        if mark not in self.touched:
            self.touched.append(mark)
        self.effect()
        self.keep()

    def colors(self, cs):
        self.o["colors"] = [list(c) for c in cs]
        self.o.pop("_gradient", None)
        if self.o.get("dynamics"):
            self.o["dynamics"] = {**self.o["dynamics"], "palette": self.o["colors"]}

    def steps(self):
        """The changes as actions on the settings of the running template."""
        states = {}
        for e, _, state, spec in self.ents:
            dom, key = e.split(".")[0], e.split(".", 1)[1].replace(PRE, "")
            states[(dom, key)] = (e, self.show(dom, key, spec or [], state))
        t = sorted(self.touched, key=lambda k: ORDER.index(k) if k in ORDER else 50)
        if "clock_color" in t and "clock" not in t:
            t.insert(t.index("clock_color") + 1, "clock")
        if "waves" in t and self.o.get("motion") and "wave_duration" not in t:
            t.insert(t.index("waves") + 1, "wave_duration")
        out = []
        for k in t:
            if k == "colors":
                n = len(self.o.get("colors") or [])
                out += [[states[("light", "color_%d" % i)]] for i in range(1, 11) if i <= n and ("light", "color_%d" % i) in states]
                out += [[(states[("light", "color_%d" % i)][0], "off")] for i in range(10, n, -1) if ("light", "color_%d" % i) in states]
                continue
            if k == "clock_color" and ("light", "clock_color_custom") in states and states.get(("select", k), (0, 0))[1] == "Custom":
                out.append([states[("light", "clock_color_custom")]])
                continue
            for dom in ("number", "select", "switch", "light"):
                if (dom, k) in states and states[(dom, k)][1] is not None:
                    e, v = states[(dom, k)]
                    if dom == "light" and v.startswith("0,"):
                        v = "off"
                    if dom == "switch":
                        v = "1" if v == "on" else "0"
                    out.append([(e, v)])
                    break
        return [[e, str(v)] for x in out for e, v in x]


def rgb(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def hexa(c):
    return "%02x%02x%02x" % tuple(int(x) for x in c[:3])


def as_film(im):
    """(picture, kind) of a moving picture, None if it stands still."""

    big = max(im.size)
    box = (80, 80) if big <= 40 else im.size if big <= 120 else (120, 120)
    high = im.height * min(box[0] / im.width, box[1] / im.height)
    r = film(im, box, max(2, min(30, int(1990 // max(1, high)))))
    return None if r is None else (r[0], "f:%d:%d:%d:%d" % r[1:])


MOVES = {
    "rainbow": "slide", "citylights": "twinkle", "rain": "fall", "patchworks": "patches", "color.wheel": "wheel",
    "double.rotating.rainbow": "wheel2", "hypnotoad": "rings", "parabolicrainbow": "parabola", "squarerainbow": "square",
    "radialrainbow": "rings", "clouds": "clouds", "sun.rise": "sun", "circles": "rings", "asteroids": "meteor",
    "ripples": "ripples", "spiral": "spiral", "comet": "flag", "wavy": "waves", "sandwaves": "waves", "snakes": "waves",
    "crossing.beams": "beams", "bouncing.ball": "ball", "breathing.circle": "breathe", "fractal.motion": "rope",
    "moving.panes": "panes", "zig.zag": "cardio", "moving.point": "pendulum", "rotating.beam": "stick", "ufo": "ufo",
    "snow": "snow", "flags": "flag", "spring": "leaves", "summer": "leaves", "autumn": "leaves", "winter": "snow",
    "fourseasons": "leaves", "myseason": "leaves"}


OWN = {"spring": ["2e7d32", "f48fb1", "fff59d"], "summer": ["0288d1", "ffd54f", "ff7043"], "autumn": ["4e2a14", "e65100", "ffb300"],
       "winter": ["0d2a4a", "90caf9", "ffffff"], "citylights": ["101830", "ffcf70", "ff8a50"], "rain": ["0a1a30", "4fa3e0"],
       "snow": ["12263f", "ffffff"], "clouds": ["3f8fd6", "ffffff"], "sun.rise": ["10224a", "ff7a3c", "ffd86b"],
       "fourseasons": ["24301c", "f48fb1", "ffd54f", "e65100", "90caf9"], "myseason": ["24301c", "f48fb1", "ffd54f", "ff7043"],
       "bouncing.ball": ["0c1020", "ff3c78"], "moving.point": ["0c1020", "ffb300"], "rotating.beam": ["0c1020", "00c8ff"], "zig.zag": ["04140a", "30e070"],
       "asteroids": ["0b0b1e", "ffb35c"], "ufo": ["0b1028", "6dff8a"]}


RAINBOW = ["ff0000", "ffa000", "fff000", "00d040", "00a0ff", "6030ff", "ff00c0"]


def move_frames(pkg, colors, tone, w, h, speed=50.0, width=50.0):
    """Endless frames of the canvas: one lap in 24 (fast) to 60 (slow) frames."""
    from PIL import Image
    part = pkg.replace("com.lametric.effects.", "")
    kind = MOVES.get(part)
    if kind is None:
        return []
    if not colors:
        colors = [tuple(int(c[i:i + 2], 16) for i in (0, 2, 4)) for c in OWN.get(part, RAINBOW)]
    n = max(24, min(60, round(60 - 36 * speed / 100)))
    cols = [colors[0]] + [c for a, c in zip(colors, colors[1:]) if c != a]
    if len(cols) > 1 and cols[0] == cols[-1]:
        cols.pop()
    lut = []
    for i in range(256):
        t = i / 256 * len(cols)
        a, b, f = cols[int(t)], cols[(int(t) + 1) % len(cols)], t % 1
        lut.append(tuple(a[k] + (b[k] - a[k]) * f for k in range(3)))
    base, tops = colors[0], cols[1:] or [(255, 255, 255)]
    pat = 60 + 80 * width / 100
    cx, cy, T = w / 2, h / 2, math.tau
    rnd = random.Random(5)
    drops = [(rnd.random() * w, rnd.random(), rnd.choice((1, 1, 2)), rnd.randrange(len(tops)), rnd.random()) for _ in range(46)]
    zone = [tone is None and 255 or v for v in (tone.getdata() if tone is not None else [255] * (w * h))]
    out = []
    for j in range(n):
        q = j / n
        lay = {}

        def spot(x, y, r, c, a=1.0, sx=1.0):
            for Y in range(max(0, int(y - r - 1)), min(h, int(y + r + 2))):
                for X in range(max(0, int(x - r * sx - 1)), min(w, int(x + r * sx + 2))):
                    f = min(1.0, max(0.0, r + .5 - math.hypot((X - x) / sx, Y - y))) * a
                    if f > lay.get((X, Y), (0,))[0]:
                        lay[(X, Y)] = (f, c)

        over = True
        if kind in ("fall", "snow", "leaves", "meteor"):
            for x, p, k, c, z in drops:
                y = ((p + q * k) % 1) * (h + 8) - 4
                if kind == "fall":
                    for e in range(5):
                        spot(x, y - e, .55, tops[c], 1 - e * .18)
                elif kind == "snow":
                    spot(x + 1.6 * math.sin(T * (q * k + z)), y, .6 + .5 * z, tops[-1], .95)
                elif kind == "leaves":
                    spot(x + 2.4 * math.sin(T * (q * k + z)), y, .9 + .6 * z, tops[c], 1, 1.5)
                elif z < .22:
                    X = ((p + q * k) % 1) * (w + 24) - 12
                    for e in range(9):
                        spot(X - e, x / w * h + (X - e) * .3 - 6, 1.1 - e * .09, tops[c], 1 - e * .1)
        elif kind == "twinkle":
            for x, p, k, c, z in drops:
                spot(x, p * h, .8, tops[c], .15 + .85 * (.5 + .5 * math.sin(T * (q * k + z))) ** 2)
        elif kind == "ball":
            a, b = abs(((q * 2) % 2) - 1), abs(((q * 4 + .3) % 2) - 1)
            spot(5 + a * (w - 10), 5 + b * (h - 10), 4.2, tops[0])
        elif kind == "pendulum":
            a = math.sin(T * q) * 1.0
            for e in range(int(h * .75)):
                spot(cx + math.sin(a) * e, math.cos(a) * e, .5, tops[0], .6)
            spot(cx + math.sin(a) * h * .75, math.cos(a) * h * .75, 3.4, tops[0])
        elif kind == "ufo":
            X = cx + math.sin(T * q) * w * .32
            Y = h * .3 + math.sin(T * 2 * q) * 1.5
            for e in range(int(h * .6)):
                spot(X, Y + 2 + e, 1 + e * .28, tops[0], .5 * (1 - e / h))
            spot(X, Y - 1.4, 2.2, (220, 240, 255)); spot(X, Y, 1.7, (190, 195, 210), 1, 3.6)
        elif kind == "stick":
            for e in range(-w, w):
                spot(cx + math.cos(T * q / 2) * e * .5, cy + math.sin(T * q / 2) * e * .5, 1.2, tops[0])
        elif kind == "cardio":
            y0 = cy
            for X in range(w * 2):
                p = ((X / 2 / w) * 2 + 0) % 1
                y = cy - (11 * math.exp(-((p - .45) / .035) ** 2) - 7 * math.exp(-((p - .53) / .03) ** 2) + 2.5 * math.exp(-((p - .75) / .06) ** 2))
                age_ = (q - X / 2 / w) % 1
                for e in range(int(abs(y - y0)) + 1):
                    spot(X / 2, y0 + (y - y0) * e / (int(abs(y - y0)) + 1), .7, tops[0], max(.08, 1 - age_ * 1.2))
                y0 = y
        elif kind == "sun":
            r = 5 + .5 * math.sin(T * q)
            y = h * .45
            spot(cx, y, r + 5 + 1.6 * math.sin(T * q), tops[0], .55); spot(cx, y, r, tops[-1])
        else:
            over = False
        px = []
        for Y in range(h):
            for X in range(w):
                x, y, g = X - cx + .5, Y - cy + .5, 1.0
                if over:
                    c = base
                    a = lay.get((X, Y))
                    if a:
                        c = [base[k] + (a[1][k] - base[k]) * a[0] for k in range(3)]
                else:
                    if kind == "slide":
                        v = (X + Y * .5) / pat - q
                    elif kind == "wheel":
                        v = math.atan2(y, x) / T - q
                    elif kind == "wheel2":
                        v = abs(((math.atan2(y, x) / T * 2 - q) % 1) * 2 - 1) * .5 + abs(((math.atan2(y, x) / T * 2 + q) % 1) * 2 - 1) * .5
                    elif kind == "rings":
                        v = math.hypot(x, y) / pat * 2 - q
                    elif kind == "square":
                        v = max(abs(x), abs(y) * 1.3) / pat * 2 - q
                    elif kind == "parabola":
                        v = (Y + x * x / 22) / pat - q
                    elif kind == "spiral":
                        v = math.log(math.hypot(x, y) + 1.5) * .55 + math.atan2(y, x) / T - q
                    elif kind == "ripples":
                        v = (math.hypot(x, y) / pat * 2 + .04 * math.sin(math.hypot(x, y) * .9 - T * q * 2)) - q
                        g = .7 + .3 * math.sin(math.hypot(x, y) * .8 - T * q * 2)
                    elif kind == "waves":
                        v = (Y + 3 * math.sin(X / w * T * 1.5 - T * q)) / pat * 1.6 - q
                    elif kind == "flag":
                        v = min(.999, max(0, (Y + 1.6 * math.sin(X / w * T * 1.5 - T * q)) / h)) * (len(cols) - 1) / len(cols) + .5 / len(cols) * 0
                        g = .8 + .2 * math.sin(X / w * T * 1.5 - T * q + 1)
                    elif kind == "clouds":
                        s = math.sin(X / 7 - T * q) + math.sin(X / 11 + Y / 4 + T * q) + math.sin(Y / 3.2 + 1.3 * math.sin(X / 9 - T * q))
                        v = min(.999, max(0, (s + .3) / 2.6)) / len(cols)
                    elif kind == "beams":
                        a, b = (math.sin(T * q) + 1) / 2 * w, (math.cos(T * q) + 1) / 2 * h
                        v, g = .5, max(.06, 1 - abs(X - a) / 4, 1 - abs(Y - b) / 4)
                        v = (X / w + q) % 1
                    elif kind == "breathe":
                        r = 5 + 12 * (.5 - .5 * math.cos(T * q))
                        v, g = math.hypot(x, y) / 60, min(1, max(.05, r - math.hypot(x, y)))
                    elif kind == "rope":
                        a = abs(Y - (cy + 8 * math.sin(X / w * T + T * q))); b = abs(Y - (cy - 8 * math.sin(X / w * T + T * q)))
                        v, g = X / w + (.5 if b < a else 0) - q, max(.05, 1 - min(a, b) / 2.6)
                    elif kind == "panes":
                        v = (X / w * .5 + (.5 if (X * math.cos(T * q) + (Y - cy) * 2) % 24 < 12 else 0))
                    else:
                        i = (X // 8) * 7 + (Y // 8) * 3
                        v, g = i * .137 + round(q * 8) / 8, 1
                    c = lut[int(v * 256) % 256]
                k = g * (.14 + .86 * zone[Y * w + X] / 255)
                px.append(tuple(int(max(0, min(255, e * k))) for e in c))
        im = Image.new("RGB", (w, h))
        im.putdata(px)
        out.append(im)
    return out


def tone_of(m, lay, lit, w, h):
    """The style of an app (one triangle) on the canvas."""
    from PIL import Image, ImageDraw
    S = 3
    P, Q = m.sky_layout.Point, m.sky_layout.Panel
    out = Image.new("L", (w * S, h * S))
    for p in lay.pixel.panels:
        v = tuple(P(q.x * S, q.y * S) for q in p.vertexes)
        place = m.sky_mask._transform(Q(p.uuid, p.type, p.angle, v), 1, 1, *lit.size)
        part = lit.transform(out.size, Image.AFFINE, place, Image.BILINEAR)
        shape = Image.new("L", out.size, 0)
        ImageDraw.Draw(shape).polygon([(q.x, q.y) for q in v], fill=255)
        out.paste(part, (0, 0), shape)
    return out.resize((w, h), Image.BOX)


STEP = 150


def film(im, size, most=24):
    """All pictures of a GIF below each other, evenly in time: strip, w, h, n, ms; None if it does not move."""
    from PIL import Image, ImageChops, ImageSequence, ImageStat
    seq, dur = [], []
    for f in ImageSequence.Iterator(im):
        dur.append(max(20, f.info.get("duration", 100) or 100))
        c = f.convert("RGBA")
        b = Image.new("RGBA", c.size, (0, 0, 0, 255))
        b.alpha_composite(c)
        seq.append(b.convert("RGB"))
    if len(seq) < 2:
        return None
    total = sum(dur)
    if total > most * STEP:
        ends, t = [], 0
        for d in dur:
            t += d
            ends.append(t)
        small = [f.convert("L").resize((24, 24), Image.BOX) for f in seq]
        moved = [0] + [sum(ImageStat.Stat(ImageChops.difference(a, b)).sum) for a, b in zip(small, small[1:])]
        best, first = -1, 0
        for i in range(len(seq)):
            begin = ends[i] - dur[i]
            if begin + most * STEP > total:
                break
            v = sum(m for m, e, d in zip(moved, ends, dur) if begin < e - d < begin + most * STEP)
            if v > best:
                best, first = v, i
        begin, at = ends[first] - dur[first], []
        for j in range(most):
            at.append(seq[next(i for i, e in enumerate(ends) if begin + j * STEP < e)])
        return strip(at, size, STEP)
    n = max(2, min(most, round(total / 60), len(seq) * 3))
    if len(set(dur)) == 1 and len(seq) <= most:
        n = len(seq)
    at, k, end = [], 0, dur[0]
    for j in range(n):
        while total * j / n >= end and k < len(seq) - 1:
            k += 1
            end += dur[k]
        at.append(seq[k])
    return strip(at, size, round(total / n))


def strip(at, size, ms):
    from PIL import Image
    n = len(at)
    w, h = at[0].size
    z = min(size[0] / w, size[1] / h)
    z = max(1, int(z)) if z >= 1 else z
    W, H = max(1, round(w * z)), max(1, round(h * z))
    out = Image.new("RGB", (W, H * n))
    for j, f in enumerate(at):
        out.paste(f.resize((W, H), Image.NEAREST if z >= 1 else Image.LANCZOS), (0, j * H))
    return out, W, H, n, ms


LANCZOS = getattr(getattr(Image, "Resampling", Image), "LANCZOS")


BG = (40, 35, 31)


BG2 = (27, 24, 21)


TX = (243, 237, 228)


T2 = (168, 156, 142)


GRID = {"style": (12, 5), "palette": (6, 9), "country": (8, 6), "flag": (8, 6), "gradient": (7, 8),
        "patchwork": (10, 5), "icons": (6, 6), "generic": (5, 8)}


COL = {
    "black": "#111111", "white": "#f5f5f5", "grey": "#8a8a8a", "gray": "#8a8a8a", "silver": "#c0c0c0",
    "red": "#e02424", "dark red": "#8b0000", "deep red": "#9b0f0f", "light red": "#ff7b7b", "crimson": "#c8102e",
    "maroon": "#7b1e2b", "carmine": "#9e1b32", "rose": "#e8698f", "coral": "#ff7f50", "coral pink": "#f88379",
    "pink": "#ff69b4", "soft pink": "#ffb6c1", "light pink": "#ffc6d9", "deep pink": "#ff1493", "dark pink": "#d1477a",
    "magenta": "#ff00ff", "orchid": "#da70d6", "violet": "#8f00ff", "purple": "#7e22ce", "dark purple": "#4b0f6b",
    "lavender": "#b9a6f0", "lilac": "#c8a2c8", "indigo": "#4b0082", "plum": "#8e4585",
    "blue": "#1d4ed8", "dark blue": "#0b2a6f", "light blue": "#7cc4f5", "sky blue": "#87ceeb", "navy": "#0a1f5c",
    "steel blue": "#4682b4", "ice blue": "#c7e8fa", "deep blue": "#0b2f8a", "midnight blue": "#191970",
    "royal blue": "#2b4fd6", "cyan": "#00e5ff", "aqua": "#22d3ee", "light aqua": "#9ff2fb", "turquoise": "#30d5c8",
    "teal": "#0f9e94", "aquamarine": "#2dd4bf", "mint": "#98ffcc", "green": "#16a34a", "dark green": "#14532d",
    "light green": "#90ee90", "lime": "#84cc16", "yellow green": "#9acd32", "olive": "#808000", "emerald": "#10b981",
    "yellow": "#facc15", "lemon": "#fff44f", "gold": "#d4a017", "dark gold": "#a67c00", "light gold": "#f3d77b",
    "amber": "#ffbf00", "orange": "#f97316", "dark orange": "#d9480f", "light orange": "#ffb066", "apricot": "#fbceb1",
    "peach": "#ffcba4", "saffron": "#f4a020", "copper": "#b87333", "bronze": "#cd7f32", "brown": "#7b4a1e",
    "cream": "#fff7d6", "warm white": "#ffe2b0", "cool white": "#eaf3ff", "candle": "#ffb46b", "soft white": "#fff1d6",
    "daylight": "#f4f8ff", "blue white": "#dceaff", "red orange": "#ff5a1f", "pastel yellow": "#fdfd96",
    "pastel green": "#b2f2bb", "pastel blue": "#aec6cf", "midnight": "#191970",
}


def hexrgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def colour(word):
    w = word.strip().lower()
    w = re.sub(r"\s+", " ", w)
    if w in COL:
        return hexrgb(COL[w])
    for k in sorted(COL, key=len, reverse=True):
        if w.endswith(k) or k in w:
            return hexrgb(COL[k])
    return None


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def colours_of(name):
    """Colours from an option like '02 Autumn (brown, orange, gold)' or '(navy to light blue)'."""
    m = re.search(r"\(([^()]*)\)\s*$", name)
    if not m:
        return []
    inner = m.group(1)
    if "hues" in inner:
        return [tuple(int(c * 255) for c in colorsys.hsv_to_rgb(i / 10, 0.9, 1)) for i in range(10)]
    if " to " in inner:
        a, b = inner.split(" to ", 1)
        a = re.sub(r"^\d+ hues from ", "", a)
        ca, cb = colour(a), colour(b)
        if ca and cb:
            return [mix(ca, cb, i / 4) for i in range(5)]
    out = []
    for part in inner.split(","):
        c = colour(part)
        if c:
            out.append(c)
    return out


def label_of(opt):
    s = re.sub(r"\s*\([^()]*\)\s*$", "", opt)
    s = re.sub(r"^\d+\s+", "", s)
    return s.strip() or opt


def font(sz):
    try:
        return ImageFont.load_default(size=sz)
    except TypeError:
        return ImageFont.load_default()


def fit(draw, text, f, w):
    if draw.textlength(text, font=f) <= w:
        return text
    while text and draw.textlength(text + "…", font=f) > w:
        text = text[:-1]
    return text + "…"


def family(cell):
    small = cell.resize((24, 8))
    hs, ss, vs = [], [], []
    for p in small.getdata():
        h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in p))
        hs.append(h * 360)
        ss.append(s)
        vs.append(v)
    v = sum(vs) / len(vs)
    s = sum(ss) / len(ss)
    spread = max(hs) - min(hs) if ss and max(ss) > 0.3 else 0
    if v < 0.35:
        return "dark"
    if spread > 200 and s > 0.4:
        return "rainbow"
    if s < 0.35 and v > 0.7:
        return "pastel"
    hm = sorted(hs)[len(hs) // 2]
    return "warm" if (hm < 70 or hm > 300) else "cool"


def ref_colours(ref):
    out = {}
    for o in ref or []:
        out[label_of(o).lower()] = colours_of(o)
    return out


def draw_thumb(kind, opt, box, d, im, cell_img, refc):
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    if cell_img is not None:
        t = cell_img.copy()
        t.thumbnail((w, h), LANCZOS)
        im.paste(t, (x0 + (w - t.width) // 2, y0 + (h - t.height) // 2))
        return True
    cols = colours_of(opt)
    if kind == "flag":
        cols = refc.get(re.sub(r"\s*\((static|animated)\)\s*$", "", label_of(opt)).lower(), []) or \
            refc.get(label_of(re.sub(r"\s*\((static|animated)\)\s*$", "", opt)).lower(), [])
    if not cols:
        return False
    if kind in ("country", "flag"):
        n = len(cols)
        for i, c in enumerate(cols):
            d.rectangle([x0, y0 + i * h // n, x1, y0 + (i + 1) * h // n], fill=c)
        if kind == "flag" and "animated" in opt:
            for k in range(0, w, 6):
                d.line([x0 + k, y1 - 6 + (2 if (k // 6) % 2 else -2), x0 + k + 6, y1 - 6], fill=(255, 255, 255), width=2)
    else:
        n = len(cols)
        for k in range(w):
            t = k / max(1, w - 1) * (n - 1)
            i = min(int(t), n - 2) if n > 1 else 0
            c = mix(cols[i], cols[min(i + 1, n - 1)], t - i) if n > 1 else cols[0]
            d.line([x0 + k, y0, x0 + k, y1], fill=c)
    return True
