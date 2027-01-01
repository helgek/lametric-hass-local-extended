"""A pretend Home Assistant with a pretend SKY for the demo page.

``call`` takes the actions of the display pages, ``flush`` gives back the values that have changed, ``PICS`` holds the
pictures the pages ask for and ``light`` paints what the panels show now. Nothing here talks to a real device.
"""
import base64
import hashlib
import json
import math
import os
import random
import re
import sys
import time
from datetime import datetime

from PIL import Image, ImageChops, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pages as F  # noqa: E402
import pictures as P  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
F.SRC = os.path.join(HERE, "lametric")
M = F.load()
T = M.stream_templates.TEMPLATES
NAMES = list(T)
import sky_src.color_presets as CP  # noqa: E402
import sky_src.pixel_flags as PF  # noqa: E402

LAY = M.sky_layout
SENSOR = "sensor.demo_display_sky"
APP = "input_text.demo_display_sky_app"


# ================================================================ panels: 16 right-angled triangles, an own arrangement
def arrangement():
    """Octagon of three by three squares with an ear on each side."""
    def corner(cx, cy, k):          # right angle in corner k of the square (0 top left, clockwise)
        c = [(0, 0), (8, 0), (8, 8), (0, 8)]
        return [(cx * 8 + x, cy * 8 + y) for x, y in (c[k], c[(k + 1) % 4], c[(k + 3) % 4])]
    out = [corner(1, 0, 2), corner(3, 0, 3), corner(1, 2, 1), corner(3, 2, 0)]
    for cx, cy, k in ((2, 0, 0), (1, 1, 0), (2, 1, 1), (3, 1, 0), (2, 2, 0)):
        out += [corner(cx, cy, k), corner(cx, cy, k + 2)]
    return out + [corner(0, 1, 2), corner(4, 1, 3)]


TRIANGLES = arrangement()


def layout():
    left = min(x for t in TRIANGLES for x, _ in t)
    def grid(k):
        ps = tuple(LAY.Panel(str(i), "t64", 0, tuple(LAY.Point((x - left) * k, y * k) for x, y in t)) for i, t in enumerate(TRIANGLES))
        return LAY.Grid(max(v.x for p in ps for v in p.vertexes), max(v.y for p in ps for v in p.vertexes), ps)
    return LAY.SkyLayout(grid(1), grid(2), LAY.Rectangle(13, 2, 14, 20))


L = layout()
W, H = F.canvas(L)


def shape(n):
    """The arrangement as a pictogram: n x n, 4 bit, base64."""
    k, s = 4, (n - 2) * 4 / L.triangle.width
    im = Image.new("L", (n * k, n * k))
    d = ImageDraw.Draw(im)
    oy = (n * k - L.triangle.height * s) / 2
    for p in L.triangle.panels:
        d.polygon([(v.x * s + k, v.y * s + oy) for v in p.vertexes], fill=255)
    for p in L.triangle.panels:
        q = [(v.x * s + k, v.y * s + oy) for v in p.vertexes]
        d.line(q + q[:1], fill=100, width=k)
    px = list(im.resize((n, n), Image.BOX).getdata())
    return base64.b64encode(bytes((px[i] >> 4) << 4 | px[i + 1] >> 4 for i in range(0, n * n, 2))).decode()


# ================================================================ values and pictures
S, CHANGED, PICS = {}, {}, {}


def put(key, value):
    value = str(value)
    if S.get(key) != value:
        S[key] = CHANGED[key] = value


def flush():
    out = json.dumps(CHANGED, ensure_ascii=False)
    CHANGED.clear()
    return out


def save(im, name):
    im = im.convert("RGB")
    PICS[name] = im
    return "/local/demo/%s?v=%s" % (name, hashlib.md5(im.tobytes()).hexdigest()[:8])


def picture(name):
    im = PICS.get(name)
    return None if im is None else (im.width, im.height, im.tobytes("raw", "RGBX"))


# ================================================================ the state
DATA = json.load(open(os.path.join(HERE, "apps.json"), encoding="utf-8"))
GRAD = ["Custom"] + list(P.GRADIENTS)
ICONS = list(P.SET)


def options(spec):
    if isinstance(spec, str):
        spec = DATA["lists"][spec]
    if spec == ["@gradients"]:
        return GRAD
    if spec == ["@icons"]:
        return ICONS
    return spec or []


APPS = {a["n"]: a for a in DATA["apps"]}
ROW = {r[0]: r for a in DATA["apps"] for r in a["rows"]}
OF = {r[0]: a["n"] for a in DATA["apps"] for r in a["rows"]}
TABLES = {**CP.COLOR_PRESETS, **CP.FESTIVAL_PRESETS, **CP.PRIDE_PRESETS, **CP.NATURE_PRESETS, **CP.CITY_PRESETS, **CP.ART_PRESETS, **CP.SPORTS_PRESETS,
          **CP.ACCESSIBLE_PRESETS, **CP.COUNTRY_PRESETS}
TABLES = {k: [F.rgb(c) for c in v] for k, v in TABLES.items()}
TABLES.update(P.GRADIENTS)
# first colors of apps that would look alike otherwise
FIRST = {"Spring": "ff9ad5", "Summer": "ffc93c", "Autumn": "d2601a", "Winter": "9fd8ff", "Clouds": "7db7ff", "Rainbow": "ff3b30 ffcc00 34c759 0a84ff af52de", "City Lights": "ffb74d ffe082 4dd0e1",
         "Changing Seasons": "ff9ad5 7bd152 ffb300 9fd8ff", "Kaleidoscope": "ff2d95 7c4dff 00e5ff", "Spectrum": "00e676 00b0ff d500f9", "Parabolic Rainbow": "ff5e3a ff9f43 6a3093",
         "Square Rainbow": "f7ff00 ff2d95 5b2be0", "Radial Rainbow": "00c896 3d5afe a13dff", "Sun": "ff3b00 ffd54f 3a86ff", "Patchwork Quilts": "ff6f61 40c9c0", "Whirpool": "012a4a 2a9d8f a8f5e0",
         "Ray Dance": "7c4dff 00e5ff", "Stick": "ff2d95 ffd54f", "Scissors": "00b0ff ff6f61", "Cardio": "ff2d55", "Ball In The Box": "ffd54f 00e5ff"}
Z = {}           # everything that is kept in the browser


def fresh():
    F.MEM.clear()
    Z.clear()
    Z.update({"on": True, "bri": 70, "mode": "manual", "app": "Effects", "fx": True, "tpl": "Fireplace", "view": "Effects", "val": {k: r[2] for k, r in ROW.items()},
              "recent": ["Fireplace", "Northern lights", "Rainbow", "Ocean waves", "Christmas lights"], "pic": "Heart",
              "lib": {"q": "", "src": "Divoom gallery", "size": "16×16", "choice": "", "recent": ["heart", "animal", "sea"], "saved": ["Smile", "Moon", "Rocket"], "last": "", "page": 0}})
    for app, cs in FIRST.items():
        g = setting(next(r[1] for r in APPS[app]["rows"] if r[0].startswith("light.")))
        cs = cs.split()
        for i, r in enumerate(lights(app, g)):
            Z["val"][r[0]] = "1," + cs[i] if i < len(cs) else "0,000000"
    for k, r in ROW.items():           # a chosen palette is seen in the colors too
        if "preset" in r[1] and r[2] in TABLES:
            spread(k, r[2])


# ================================================================ settings of an app
def setting(label):
    return label.split(" preset")[0].split(" - color")[0].split(" (")[0].strip()


def lights(app, group):
    ls = [r for r in APPS[app]["rows"] if r[0].startswith("light.") and setting(r[1]) == group]
    return sorted(ls, key=lambda r: int((re.findall(r"(\d+)$", r[1]) or ["0"])[0]))


def group_of(ent):
    g = setting(ROW[ent][1])
    return "Gradient" if g == "Gradient color" else g


def spread(ent, value):
    ls = lights(OF[ent], group_of(ent))
    cs = TABLES[value]
    if len(cs) > len(ls):
        cs = [cs[round(i * (len(cs) - 1) / max(1, len(ls) - 1))] for i in range(len(ls))]
    for i, r in enumerate(ls):
        Z["val"][r[0]] = "1," + F.hexa(cs[i]) if i < len(cs) else "0,000000"


def visible(app, row):
    need = row[4]
    if not need:
        return True
    key, want = need.split(" = ") if " = " in need else need.rsplit(" ", 1)
    return all(want.lower() in str(Z["val"][r[0]]).lower() for r in APPS[app]["rows"] if r[0].split(".")[0] in ("switch", "select") and r[1].lower() == key.lower())


def kind_of(label, opts):
    ll = label.lower()
    if len(opts) <= 12 and not any(w in ll for w in ("preset", "style", "patchwork", "icon")):
        return ""
    return ("flag" if "flags" in ll else "country" if "countries" in ll else "gradient" if "lametric" in ll else "style" if "style" in ll else "patchwork" if ll == "patchwork"
            else "icons" if "icon" in ll else "palette" if "preset" in ll else "generic")


def app_ui(app):
    rows, seen = [], []
    for r in APPS[app]["rows"]:
        ent, label, _, spec, _ = r
        dom, v = ent.split(".")[0], Z["val"][ent]
        if not visible(app, r):
            continue
        if dom == "select":
            o = options(spec)
            k = kind_of(label, o)
            rows.append(["pick", label, ent, v, k] if k else ["seg", label, ent, v, "`".join(o)])
        elif dom == "switch":
            rows.append(["sw", label, ent, v, ""])
        elif dom == "number":
            rows.append(["num", label, ent, float(v), "`".join(str(float(x)) for x in spec)])
        elif setting(label) not in seen:
            seen.append(setting(label))
    for g in seen:
        ls = lights(app, g)
        rows.append(["cols", g, ls[0][0], "`".join(Z["val"][x[0]] for x in ls), "`".join(x[0] for x in ls)])
    return "^".join("~".join(str(x) for x in r + ["1"]) for r in rows)


# ================================================================ settings of a template of SKY Effects
ENTS = [[r[0], r[1], r[2] if not r[0].startswith("light.") else "off", options(r[3])] for r in APPS["Effects"]["rows"]]


class Look(F.Look):
    """The settings of one template; own changes stay with it."""

    def __init__(self, name):
        for e in ENTS:
            if e[0].split("_effects_")[-1] in F.ALWAYS:
                e[2] = Z["val"][e[0]]
        super().__init__({"no": NAMES.index(name) + 1, "ents": ENTS})
        own = F.read_json(F.CUSTOM, {}).get(name)
        if own:
            self.o = own
            self.effect()

    def keep(self):
        all_ = F.read_json(F.CUSTOM, {})
        all_[self.name] = self.o
        F.write_json(F.CUSTOM, all_)

    def forget(self):
        all_ = F.read_json(F.CUSTOM, {})
        all_.pop(self.name, None)
        F.write_json(F.CUSTOM, all_)

    def presets(self, key, opts, overview=None):
        return P.GRADIENTS if key == "gradient_preset_lametric" else super().presets(key, opts)


def options_of(name):
    own = F.read_json(F.CUSTOM, {}).get(name)
    o = dict(own if own else T[name])
    return {**{k: None for k in T[name] if k not in o}, **{k: v for k, v in o.items() if k[0] != "_"}}


def fx_ui():
    ui = Look(Z["tpl"]).ui().replace("tpl.%d." % (NAMES.index(Z["tpl"]) + 1), "") if Z["fx"] else ""
    lb = Z["lib"]
    head = ["~".join(["lib", "Picture library", "text.demo_sky_effects_picture_library_search", lb["q"], "%d`%s" % (len(found()), lb["choice"]), "1"])]
    return "^".join(head + ([ui] if ui else []))


# ================================================================ previews of the templates
ITEMS, SHEET = {}, {}          # group -> [{no, name, strip}], picture with the tiles


def frames_of(name, n=F.FRAMES + F.BLEND):
    random.seed(4)
    o = options_of(name)
    if name in F.PICTURES:
        o["gif_image"] = P.gif(Z["pic"])
    fr, t = F.draw(M, L, o, W, H, n), mask_of(o)
    return [ImageChops.multiply(f.convert("RGB"), t) for f in fr] if t else fr


def mask_of(o):
    """The pattern laid over an effect."""
    name = next((x.split(" (")[0] for x in options(ROW["select.demo_sky_effects_mask"][3]) if x.endswith("(%s)" % o.get("mask"))), "")
    t = tone(name) if name else None
    return t and Image.merge("RGB", [t] * 3)


def strip(name, fr):
    return save(F.strip_of(fr, W, H), "fx_%02d.png" % (NAMES.index(name) + 1))


def publish(group):
    url = save(SHEET[group], "tiles_%s.png" % group.lower())
    put("%s_fx:%s" % (SENSOR, group.lower()), F.text_of(url, ITEMS[group]))


def build_group(group):
    names = Z["recent"] if group == "Recent" else F.GROUPS[group]
    sheet = Image.new("RGB", (F.TILE_W * 3, F.TILE_H * max(1, (len(names) + 2) // 3)), F.CARD)
    items = []
    for i, name in enumerate(names):
        old = next(((g, j, it) for g, its in ITEMS.items() for j, it in enumerate(its) if it["name"] == name), None)
        if old and old[0] in SHEET:           # drawn before
            g, j, it = old
            x, y = (j % 3) * F.TILE_W, (j // 3) * F.TILE_H
            pic, item = SHEET[g].crop((x, y, x + F.TILE_W, y + F.TILE_H)), it
        else:
            fr = frames_of(name)
            pic, item = F.tile(M, L, fr, W, H), {"no": NAMES.index(name) + 1, "name": name, "strip": strip(name, fr)}
        sheet.paste(pic, ((i % 3) * F.TILE_W, (i // 3) * F.TILE_H))
        items.append(item)
    SHEET[group], ITEMS[group] = sheet, items
    publish(group)


def redraw(name):
    """Strip and tile of one template after a change."""
    fr = frames_of(name)
    url, pic = strip(name, fr), F.tile(M, L, fr, W, H)
    for g, its in ITEMS.items():
        for i, it in enumerate(its):
            if it["name"] == name:
                SHEET[g].paste(pic, ((i % 3) * F.TILE_W, (i // 3) * F.TILE_H))
                it["strip"] = url
                publish(g)
    put(SENSOR + "_fx:now", "%d`%s" % (NAMES.index(name) + 1, url.split("v=")[-1]))


# ================================================================ apps on the panels
CACHE = {}


def values(app):
    return {r[1]: Z["val"][r[0]] for r in APPS[app]["rows"]}


def colors_of(app, group=None):
    for g in dict.fromkeys(setting(r[1]) for r in APPS[app]["rows"] if r[0].startswith("light.")):
        if group in (None, g):
            c = F.rgb_list("`".join(Z["val"][r[0]] for r in lights(app, g)))
            if c:
                return c
    return []


def plain(name):
    return re.sub(r"^\d+ ", "", re.sub(r" \(\d+\)$", "", name))


def tone(style):
    if plain(style).lower() in ("none", "", "custom"):
        return None
    k = ("tone", style)
    if k not in CACHE:
        CACHE[k] = F.tone_of(M, L, P.panel(plain(style)), W, H)
    return CACHE[k]


FLAG = {"USA": "United States", "UK": "United Kingdom", "Holland": "Netherlands"}


def flag_pixels(name):
    for kind in ("country", "pride"):
        for f in PF._sources(kind):
            if plain(f) == FLAG.get(name, name) or f == name:
                return [[F.rgb(c) if c else (0, 0, 0) for c in row] for row in PF._pixels(kind, f)]
    return [[(40, 90, 200)] * 8] * 4 + [[(240, 200, 60)] * 8] * 4


def flag_frames(app):
    v = values(app)
    px = flag_pixels(v.get("Single flag", "Germany"))
    h, w = len(px), len(px[0])
    out, moves = [], v.get("Move") == "on"
    for j in range(24 if moves else 2):
        im = Image.new("RGB", (W, H))
        for x in range(W):
            q = 1.6 * math.sin(x / W * math.tau * 1.4 - math.tau * j / 24) if moves else 0
            g = .82 + .18 * math.sin(x / W * math.tau * 1.4 - math.tau * j / 24 + 1) if moves else 1
            for y in range(H):
                c = px[max(0, min(h - 1, int((y + q) / H * h)))][min(w - 1, x * w // W)]
                im.putpixel((x, y), tuple(int(a * g) for a in c))
        out.append(im)
    return out


def clock_background(app):
    v = values(app)
    kind = v.get("Background", "None")
    cs = colors_of(app, "Gradient" if kind == "Gradient" else "Colors") if kind != "None" else []
    return cs or [(6, 8, 20)]


def clock_frames(app, n=24):
    cs, out = clock_background(app), []
    col = (colors_of(app, "Time Color") or [(255, 255, 255)])[0]
    now = datetime.now()
    for j in range(n):
        im = Image.new("RGB", (W, H))
        for x in range(W):
            t = (x / W * .8 + j / n) % 1 * len(cs)
            c = F.mix(cs[int(t) % len(cs)], cs[(int(t) + 1) % len(cs)], t % 1)
            im.paste(tuple(int(a * .4) for a in c), (x, 0, x + 1, H))
        out.append(Image.frombytes("RGB", (W, H), LAY.render_clock(im.tobytes(), W, H, L, now, col)))
    return out


def chosen_picture(app):
    """Bytes of the picture of the GIFs app: a flag or one of the small pictures."""
    v = values(app)
    for label, x in v.items():
        if "flags" in label and x != "Custom":
            kind = "pride" if "pride" in label else "country"
            uri = PF.flag_image(kind, x)
            if uri:
                return base64.b64decode(uri.split(",", 1)[1])
    return P.gif(next((x for k, x in v.items() if "choice" in k), "Heart"))


def gif_frames(app, n=30):
    v = values(app)
    bg = colors_of(app) if v.get("Background", "None") != "None" else []
    return F.draw(M, L, {"effect": "gif", "gif_image": chosen_picture(app), "fit": "fill", **({"background": bg[0]} if bg and "background" in M.sky_gif.GifEffect.OPTIONS else {})}, W, H, n)


def patch_frames(app):
    v = values(app)
    im = P.patch(v["Patchwork"], 16, 16)
    cs = colors_of(app) or [(255, 90, 60), (60, 160, 255)]
    if len(cs) == 1:
        cs = cs + [tuple(255 - c for c in cs[0])]
    lit = im.rotate(-(float(v.get("Rotate", 45)) - 45), expand=False).resize((24, 24), Image.NEAREST)
    out = []
    for j in range(24):
        q = .5 - .5 * math.cos(math.tau * j / 24)
        lut = [F.mix(cs[0], cs[1], t / 255 * (1 - .35 * q) + (1 - t / 255) * .35 * q) for t in range(256)]
        o = Image.new("RGB", (W, H))
        o.putdata([lut[lit.getpixel((x % 24, y % 24))] for y in range(H) for x in range(W)])
        out.append(o)
    return out


def app_frames(app):
    pkg = APPS[app]["p"]
    key = ("app", app, json.dumps([Z["val"][r[0]] for r in APPS[app]["rows"]]), datetime.now().strftime("%H:%M") if "clock" in pkg else "")
    if key not in CACHE:
        for k in [k for k in CACHE if k[0] == "app"][:-6]:
            del CACHE[k]
        if "clock" in pkg:
            fr = clock_frames(app)
        elif pkg.endswith("icon.sky"):
            fr = gif_frames(app)
        elif pkg.endswith("effects.flags"):
            fr = flag_frames(app)
        elif pkg.endswith("patchworks"):
            fr = patch_frames(app)
        else:
            v = values(app)
            fr = F.move_frames(pkg, colors_of(app), tone(v.get("Style", "None")), W, H, float(v.get("Speed", v.get("Background speed", 50))), float(v.get("Width", 50)))
            if v.get("Reverse") == "on":
                fr = fr[::-1]
        CACHE[key] = fr
    return CACHE[key]


def appview():
    app = Z["view"]
    if app not in APPS or app == "Effects":
        return
    fr = app_frames(app)
    im = Image.new("RGB", (W, H * len(fr)))
    for j, f in enumerate(fr):
        im.paste(f, (0, j * H))
    cs, st = colors_of(app), values(app).get("Style", "None") != "None"
    what = "Your colors and style" if cs and st else "Your colors" if cs else "Preview"
    put(SENSOR + "_appview:d", "%s~%s · motion is approximate~p" % (app, what))
    put(SENSOR + "_appview", save(im, "appview.png"))


def atlas():
    """The icons of the apps: a moment of each one's motion."""
    names = [n for n in APPS if n != "Effects"]
    im = Image.new("RGB", (8 * 64, 64 * ((len(names) + 7) // 8)), F.BG)
    for i, n in enumerate(names):
        fr = app_frames(n)
        if APPS[n]["p"].endswith("icon.sky"):
            pic = P.frames("Smile")[0]
        elif "clock" in APPS[n]["p"]:
            pic = Image.new("RGB", (28, 28), (20, 40, 90))
            d = ImageDraw.Draw(pic)
            d.ellipse([3, 3, 24, 24], outline=(255, 255, 255), width=2)
            d.line([14, 8, 14, 14, 18, 17], fill=(255, 255, 255), width=2)
        else:
            f = fr[len(fr) // 3]
            pic = f.crop(((W - H) // 2, 0, (W + H) // 2, H))
        im.paste(pic.resize((56, 56), Image.NEAREST), ((i % 8) * 64 + 4, (i // 8) * 64 + 4))
    put("sensor.demo_display_sky_apps:names", "|".join(names))
    put("sensor.demo_display_sky_apps:meta", "8|64|%d" % len(names))
    put("sensor.demo_display_sky_apps", save(im, "apps.png"))


# ================================================================ lists with pictures
GRID_OPTS = []
ROWS = {"palette": 6, "gradient": 6, "country": 6, "library": 3}


def found():
    lb = Z["lib"]
    if lb["src"] == "Folder":
        names = lb["saved"]
    else:
        half = list(P.SET)
        names = half if lb["src"].startswith("Divoom") else half[::-1]
    words = lb["q"].lower().split()
    return [n for n in names if all(w in (n + " " + P.SET[n][0]).lower() for w in words)]


def value_of(ent):
    if ent.startswith("tpl."):
        no, e = ent[4:].split(".", 1)
        return next((f[3] for f in F.controls(Look(NAMES[int(no) - 1]).ui()) if f[2] == ent), "")
    if OF.get(ent) == "Effects":
        return next((f[3] for f in F.controls(fx_ui()) if f[2] == ent), Z["val"].get(ent, ""))
    return Z["val"].get(ent, "")


def grid(ent, kind, page, rq):
    per, base = 60, re.sub(r"^tpl\.\d+\.", "", ent)
    if kind == "library":
        items, per, cur = found(), 24, Z["lib"]["choice"]
    else:
        items, cur = [o for o in options(ROW[base][3]) if o not in ("", "Custom")], value_of(ent)
        items = [o for o in items if o.lower() == "none"] + [o for o in items if o.lower() != "none"]
        kind = kind if kind in F.GRIDS else "style"
    cols, cw, ch, gap, (px, py, pw, ph) = F.GRIDS[kind]
    pages = max(1, (len(items) + per - 1) // per)
    if page < 0:
        page = items.index(cur) // per if cur in items else 0
    page = min(page, pages - 1)
    sub = items[page * per:(page + 1) * per]
    rows = max(1, (len(sub) + cols - 1) // cols)
    im = Image.new("RGB", (cols * (cw + gap) - gap, rows * (ch + gap) - gap), F.BG2)
    d = ImageDraw.Draw(im)
    for i, o in enumerate(sub):
        x, y = (i % cols) * (cw + gap), (i // cols) * (ch + gap)
        d.rounded_rectangle([x, y, x + cw - 1, y + ch - 1], radius=14, fill=F.CARD)
        at = (x + px, y + py)
        if o.lower() == "none":
            mx, my = x + cw // 2, at[1] + ph // 2
            d.ellipse([mx - 14, my - 14, mx + 14, my + 14], outline=F.TX, width=3)
            d.line([mx - 9, my - 9, mx + 9, my + 9], fill=F.TX, width=3)
            continue
        if kind in ("library", "icons"):
            t = P.frames(o)[0].resize((ph // 16 * 16,) * 2, Image.NEAREST)
        elif kind == "patchwork":
            g = P.patch(o, pw, ph).resize((ph, ph), Image.BOX)
            t = Image.merge("RGB", [g.point([int(F.CARD[k] + (F.TX[k] - F.CARD[k]) * v / 255) for v in range(256)]) for k in range(3)])
        elif kind == "style":
            g = P.panel(plain(o)).resize((ph * 91 // 46, ph), Image.LANCZOS)
            tri = Image.new("L", g.size, 0)
            ImageDraw.Draw(tri).polygon([(g.width / 2, 0), (g.width - 1, ph - 1), (0, ph - 1)], fill=255)
            t = Image.new("RGB", g.size, F.CARD)
            t.paste(Image.merge("RGB", [g.point([int(70 + v * .725)for v in range(256)])] * 3), (0, 0), tri)
        else:
            F.draw_thumb(kind, o, (at[0], at[1], at[0] + pw, at[1] + ph), d, im, None, {}) if o not in TABLES else bar(im, d, at, pw, ph, TABLES[o], kind)
            continue
        im.paste(t, (at[0] + (pw - t.width) // 2, at[1] + (ph - t.height) // 2))
    names = [plain(F.label_of(o)) if kind != "patchwork" else o.split(": ")[-1].replace("Colors ", "· ") for o in sub]
    if kind == "library":
        names = [n + ("~1" if P.SET[n][1] > 1 else "") for n in names]
    part, step, sums = ROWS.get(kind, 4), ROWS.get(kind, 4) * (ch + gap), []
    for i, y in enumerate(range(0, im.height, step)):
        sums.append(save(im.crop((0, y, im.width, min(im.height, y + step - gap))), "grid_%s_%d.png" % (kind, i)).split("=")[-1][:3])
    GRID_OPTS[:] = sub
    g = SENSOR + "_grid"
    S.pop(g, None)                 # an answer to every request
    put(g + ":names", "|".join(names))
    put(g + ":meta", "|".join(str(x) for x in (kind, ent, sub.index(cur) if cur in sub else -1, page, pages, len(sub), rq, len(sums), part)))
    put(g, "/local/demo/grid_%s_@.png?v=%s&n=%s" % (kind, "".join(sums), rq))


def bar(im, d, at, w, h, cs, kind):
    if kind == "country":
        for i, c in enumerate(cs):
            d.rectangle([at[0], at[1] + i * h // len(cs), at[0] + w - 1, at[1] + (i + 1) * h // len(cs) - 1], fill=c)
        return
    for k in range(w):
        t = k / (w - 1) * (len(cs) - 1)
        i = min(int(t), max(0, len(cs) - 2))
        d.line([at[0] + k, at[1], at[0] + k, at[1] + h - 1], fill=F.mix(cs[i], cs[min(i + 1, len(cs) - 1)], t - i))


PICK = {"ent": "", "opts": []}


def picker(ent, kind, flt, page):
    """The large list: flags, countries, names."""
    row = ROW[ent] if ent in ROW else [ent, "", "", []]
    items, cur = [o for o in options(row[3]) if o not in ("Custom", "None", "")], value_of(ent)
    if ent.endswith("music_player"):
        cur = Z["val"].get(ent, "")
    if kind == "flag":
        items = [o for o in items if ("(animated)" in o) == ("anim:1" in flt)]
    if kind == "patchwork" and re.search(r"c(\d)", flt):
        items = [o for o in items if o.startswith(re.search(r"c(\d)", flt)[1] + "-Colored")]
    cols, rows = F.GRID.get(kind, F.GRID["generic"])
    per = cols * rows
    pages = max(1, (len(items) + per - 1) // per)
    az = re.search(r"az:([A-Z])", flt)
    if az:
        page = next((i // per for i, o in enumerate(items) if F.label_of(o)[:1].upper() >= az[1]), 0)
    elif page < 0:
        page = items.index(cur) // per if cur in items else 0
    page = min(page, pages - 1)
    sub = items[page * per:(page + 1) * per]
    cw, ch = 1000 // cols, 480 // rows
    im = Image.new("RGB", (1000, 480), F.BG2)
    d, f = ImageDraw.Draw(im), F.font(14)
    for i, o in enumerate(sub):
        x, y = (i % cols) * cw, (i // cols) * ch
        d.rounded_rectangle([x + 3, y + 3, x + cw - 3, y + ch - 3], radius=8, fill=F.BG)
        at, w, h, drawn = (x + 9, y + 8), cw - 18, ch - 32, True
        if kind == "flag":
            fl = PF.flag_image("pride" if "pride" in row[1] else "country", o, still=True)
            if fl:
                import io
                t = Image.open(io.BytesIO(base64.b64decode(fl.split(",", 1)[1]))).convert("RGB").resize((h // 8 * 8,) * 2, Image.NEAREST)
                im.paste(t, (at[0] + (w - t.width) // 2, at[1]))
        elif o in TABLES:
            bar(im, d, at, w, h, TABLES[o], kind)
        elif o in P.SET:
            t = P.frames(o)[0].resize((min(h, 48),) * 2, Image.NEAREST)
            im.paste(t, (at[0] + (w - t.width) // 2, at[1]))
        else:
            drawn = False
        d.text((x + 9, y + ch - 22 if drawn else y + ch // 2 - 8), F.fit(d, F.label_of(o), f, cw - 18), font=f, fill=F.TX)
    PICK.update(ent=ent, opts=sub)
    put(SENSOR + "_picker", save(im, "pick.png") + "&n=%d" % (time.time() * 1000))
    S.pop(SENSOR + "_picker:meta", None)
    put(SENSOR + "_picker:meta", "|".join(str(x) for x in (page, pages, cols, rows, sub.index(cur) if cur in sub else -1, len(sub), kind, flt, ent, row[1])))


# ================================================================ values for the display
def tell():
    lb = Z["lib"]
    put(SENSOR + ":main", "%s|%d|%s" % ("on" if Z["on"] else "off", Z["bri"], Z["mode"]))
    put(SENSOR, "Effects" if Z["fx"] else Z["app"])
    run = "Effects" if Z["fx"] else Z["app"]
    put(SENSOR + ":apps", "^".join("%s~%s~%d~%s" % (n, a["p"], n == run, n) for n, a in APPS.items()))
    n = len(found())
    put(SENSOR + "_lib:d", "~".join([lb["q"], lb["src"], lb["size"], str(n), "Ready · %d pictures" % n if n else "No pictures", lb["choice"], "`".join(lb["recent"])]))
    o = options_of(Z["tpl"])
    clock = o.get("clock_color")
    clock = "Auto" if clock is None else next((k for k, v in F.CLOCKS.items() if tuple(v) == tuple(clock)), "Custom")
    mask = o.get("mask") or "none"
    mask = next((x.split(" (")[0] for x in options(ROW["select.demo_sky_effects_mask"][3]) if x.endswith("(%s)" % mask)), "none")
    no = NAMES.index(Z["tpl"]) + 1 if Z["fx"] else 0
    put(SENSOR + "_now:d", "|".join([str(no), Z["tpl"], Z["val"]["select.demo_sky_effects_music_player"], Z["val"]["select.demo_sky_effects_output"], "%s" % float(o.get("fps") or 30), mask, clock, lb["last"], ""]))
    put(SENSOR + "_now", no)
    settings()


def settings():
    v = Z["view"]
    if v.startswith("#"):
        ui = Look(NAMES[int(v[1:]) - 1]).ui()
        put(SENSOR + "_tpl:ui", ui)
        put(SENSOR + "_tpl", v[1:])
        put(SENSOR + "_ui:package", "")
    else:
        ui = fx_ui() if v == "Effects" else app_ui(v) if v in APPS else ""
        put(SENSOR + "_ui:package", APPS[v]["p"] if v in APPS else "")
    put(SENSOR + "_ui:ui", ui)
    put(APP, v)
    put(SENSOR + "_ui", v)


# ================================================================ actions of the display
def change(ent, value):
    if ent.startswith("tpl.") or (OF.get(ent) == "Effects" and ent.split("_effects_")[-1] not in F.ALWAYS):
        name = NAMES[int(ent[4:].split(".")[0]) - 1] if ent.startswith("tpl.") else Z["tpl"]
        Look(name).change(re.sub(r"^tpl\.\d+\.", "", ent), value)
        redraw(name)
        return
    if ent not in ROW:
        return
    dom, label = ent.split(".")[0], ROW[ent][1]
    if dom == "light":
        value = "0," + Z["val"][ent][-6:] if value == "off" else "1," + value[-6:]
        for r in APPS[OF[ent]]["rows"]:
            if "preset" in r[1] and group_of(r[0]) == setting(label):
                Z["val"][r[0]] = "Custom"
    elif dom == "switch":
        value = "on" if value in ("1", "on") else "off"
    elif dom == "number":
        value = float(value)
    elif value in TABLES:
        spread(ent, value)
        for r in APPS[OF[ent]]["rows"]:
            if "preset" in r[1] and r[0] != ent and group_of(r[0]) == group_of(ent):
                Z["val"][r[0]] = "Custom"
    elif "icon" in label.lower():       # one picture at a time
        for r in APPS[OF[ent]]["rows"]:
            if "icon preset" in r[1].lower() and r[0] != ent:
                Z["val"][r[0]] = "Custom"
    Z["val"][ent] = value


def view(v):
    Z["view"] = v
    settings()
    appview()


def search(q):
    lb = Z["lib"]
    lb["q"] = q
    if q:
        lb["recent"] = ([q] + [x for x in lb["recent"] if x != q])[:5]
    tell()
    grid("select.demo_sky_effects_picture_library_choice", "library", 0, 0)


def play(name):
    Z.update(fx=True, tpl=name, view="Effects")
    if name not in F.PICTURES:
        Z["recent"] = ([name] + [n for n in Z["recent"] if n != name])[:9]
        build_group("Recent")


def sky(what, value, entity):
    lb = Z["lib"]
    if what == "view":
        view(value)
    elif what == "activate" and value == "Effects":
        Z["fx"] = not Z["fx"]
    elif what == "activate" and value in APPS:
        Z.update(fx=False, app=value)
    elif what == "power":
        Z["on"] = value == "1"
    elif what == "bri":
        Z["bri"] = max(1, min(100, int(float(value))))
    elif what == "mode":
        Z["mode"] = value
    elif what == "set":
        change(entity, value)
        if OF.get(entity) == Z["view"]:
            appview()
    elif what == "lib_search":
        search(value.strip()[:48])
    elif what in ("lib_src", "lib_size"):
        fx("lib_src" if what == "lib_src" else "lib_size", value)
    elif what == "lib_show" and (lb["choice"] or found()):
        Z["pic"] = lb["choice"] or found()[0]
        play("Pixel art")
        redraw("Pixel art")
    elif what == "lib_save" and lb["choice"]:
        if lb["choice"] not in lb["saved"]:
            lb["saved"].insert(0, lb["choice"])
        lb["last"] = lb["choice"]


def fx(what, value):
    lb, no = Z["lib"], int(value) if value.isdigit() else 0
    if what == "play" and Z["on"] and 0 < no <= len(NAMES):
        play(NAMES[no - 1])
    elif what == "stop":
        Z["fx"] = False
    elif what in ("tpl_now", "now", "reset"):
        name = NAMES[no - 1] if no else Z["tpl"]
        if what == "reset":
            Look(name).forget()
        redraw(name)
    elif what == "view":
        view(value)
    elif what == "app":
        appview()
    elif what == "lib_view" and value in P.SET:
        r = F.film_of(value)
        put(SENSOR + "_appview:d", "#lib:%s~~%s" % (value, r[1]))
        put(SENSOR + "_appview", save(r[0], "libview.png"))
    elif what == "lib_src":
        lb["src"] = value
        search("" if value == "Folder" else lb["q"])
    elif what == "lib_size":
        lb["size"] = value
        search(lb["q"])
    elif what == "lib_search":
        search(value.strip()[:48])


def film_of(name):
    """A small picture for the preview: (picture, kind)."""
    fr = P.frames(name)
    if len(fr) == 1:
        return fr[0].resize((192, 192), Image.NEAREST), ""
    im = Image.new("RGB", (80, 80 * len(fr)))
    for j, f in enumerate(fr):
        im.paste(f.resize((80, 80), Image.NEAREST), (0, 80 * j))
    return im, "f:80:80:%d:140" % len(fr)


F.film_of = film_of


def call(service, data):
    d = json.loads(data) if data else {}
    s, get = service.replace("script.demo_display_", ""), lambda k: str(d.get(k, ""))
    if s == "sky":
        sky(get("what"), get("value"), get("entity"))
    elif s == "sky_fx":
        fx(get("what"), get("value"))
    elif s == "sky_grid":
        grid(get("entity"), get("kind") or "style", int(get("page") or -1), get("rq") or "0")
    elif s in ("sky_grid_pick", "sky_pick"):
        i, opts, ent = int(get("index") or -1), GRID_OPTS if s == "sky_grid_pick" else PICK["opts"], ""
        if 0 <= i < len(opts):
            ent = S.get(SENSOR + "_grid:meta", "|").split("|")[1] if s == "sky_grid_pick" else PICK["ent"]
            if ent.endswith("picture_library_choice"):
                Z["lib"]["choice"] = opts[i]
            else:
                sky("set", opts[i], ent)
    elif s == "sky_picker":
        picker(get("entity"), get("kind"), get("filter"), int(get("page") or -1))
    tell()


# ================================================================ what the panels show now
class Light:
    """The running effect or app, moment by moment."""
    key = None

    def __init__(self):
        self.t0 = time.monotonic()

    def start(self, key):
        self.key, self.film, self.fx, self.mask = key, None, None, None
        if not Z["fx"]:
            self.film = app_frames(Z["app"])
            return
        o = {k: v for k, v in options_of(Z["tpl"]).items() if v is not None}
        if Z["tpl"] in F.PICTURES:
            o["gif_image"] = P.gif(Z["pic"])
        self.mask = mask_of(o)
        kinds = {"gradient": M.sky_gradient.GradientEffect, **M.sky_pixels.PIXEL_EFFECTS, **M.sky_animations.ANIMATIONS, "gif": M.sky_gif.GifEffect}
        self.clock, self.color = o.get("clock"), tuple(o.get("clock_color") or (255, 255, 255))
        eff = kinds[o["effect"]](W, H, {k: v for k, v in o.items() if k not in ("effect", "mask", "fps", "icon", "clock", "clock_color", "motion", "fading_pixels")})
        if getattr(eff, "NEEDS_LAYOUT", False):
            eff.grid = L.pixel
        mo = dict(o.get("motion") or {})
        self.move = {"waves": M.sky_motion.WavesMotion, "breathe": M.sky_motion.BreatheMotion}[mo.pop("effect")](W, H, mo) if mo else None
        self.fade = M.sky_render.FadingPixelsLayer(W, H, **o["fading_pixels"]) if o.get("fading_pixels") else None
        self.fx = eff

    def frame(self):
        key = json.dumps([Z["fx"], Z["tpl"], Z["pic"], F.read_json(F.CUSTOM, {}).get(Z["tpl"])] if Z["fx"] else
                         [Z["app"], [Z["val"][r[0]] for r in APPS[Z["app"]]["rows"]], datetime.now().minute if Z["app"] == "Clock" else 0])
        if key != self.key:
            self.start(key)
        now = time.monotonic()
        if self.film:
            return self.film[int((now - self.t0) * 10) % len(self.film)].tobytes("raw", "RGBX")
        f = self.fx.render(now)
        if self.move:
            f = self.move.apply(f, now)
        if self.fade:
            f = ImageChops.multiply(f, self.fade.level(now))
        f = f.convert("RGB")
        if self.clock:
            f = Image.frombytes("RGB", f.size, LAY.render_clock(f.tobytes(), W, H, L, datetime.now(), self.color))
        if self.mask:
            f = ImageChops.multiply(f, self.mask)
        return f.tobytes("raw", "RGBX")


light = Light()


# ================================================================ start
def keep():
    return json.dumps({"z": Z, "mem": F.MEM}, ensure_ascii=False)


def first():
    """Everything from the beginning (while the page is built)."""
    fresh()
    put("sensor.demo_display_sky_shape:s48", shape(48))
    put("sensor.demo_display_sky_shape:s96", shape(96))
    put(SENSOR + "_fx:panels", F.panels_text(L, W, H))
    for g in list(F.GROUPS) + ["Recent"]:
        build_group(g)
    atlas()
    tell()
    view(Z["view"])


def resume(start, kept):
    """Continue from the values and pictures that came with the page, then from what the browser kept."""
    d = json.loads(start)
    S.update(d["values"])
    fresh()
    for g, its in d["items"].items():
        ITEMS[g] = its
        SHEET[g] = Image.open(os.path.join(HERE, "start", "tiles_%s.png" % g.lower())).convert("RGB")
    if kept:
        k = json.loads(kept)
        own = set()
        if all(e in ROW for e in k["z"]["val"]) and k["z"]["tpl"] in T:
            k["z"]["val"] = {**Z["val"], **k["z"]["val"]}
            Z.update(k["z"])
            F.MEM.update(k["mem"])
            own = set(F.read_json(F.CUSTOM, {}))
        for n in own & set(T):
            redraw(n)
        if Z["recent"] != [i["name"] for i in ITEMS["Recent"]]:
            build_group("Recent")
        if Z["tpl"] in F.PICTURES:
            redraw(Z["tpl"])
    tell()
    appview()
