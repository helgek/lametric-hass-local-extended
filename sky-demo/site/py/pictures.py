"""Small pixel pictures, SKY patterns and color gradients, all drawn for this demo."""
import hashlib
import io
import math
import random
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

R, O, Y, G, B, V, W, K = (235, 40, 50), (255, 140, 30), (255, 210, 50), (50, 190, 80), (50, 120, 255), (160, 80, 240), (245, 245, 245), (0, 0, 0)
P, C, N, D, S = (255, 110, 170), (60, 210, 230), (130, 80, 40), (20, 90, 45), (150, 160, 175)


def sprite(rows, colors, size=16):
    im = Image.new("RGB", (size, size))
    for y, row in enumerate(rows):
        for x, c in enumerate(row):
            if c in colors:
                im.putpixel((x + (size - len(row)) // 2, y + (size - len(rows)) // 2), colors[c])
    return im


HEART = ["..rr..rr..", ".rrrrrrrr.", "rpprrrrrrr", "rprrrrrrrr", "rrrrrrrrrr", ".rrrrrrrr.", "..rrrrrr..", "...rrrr...", "....rr...."]
CAT = ["o........o", "oo......oo", "ooooooooo.", "oooooooooo", "okkoooookko"[:10], "okgoookgoo", "ooooppoooo", "owwwwwwwwo", ".oowwwwoo.", "..oooooo..", ".oooooooo.", ".owoooowo."]
GHOST = ["...wwww...", "..wwwwww..", ".wwwwwwww.", ".wkkwwkkw.", ".wkbwwkbw.", ".wwwwwwww.", ".wwwkkwww.", ".wwwwwwww.", ".wwwwwwww.", ".wwwwwwww.", ".w.ww.ww.w"[:10]]
PUMPKIN = [".....g......", "....gg......", "..oooooooo..", ".oooooooooo.", "ooyyooooyyoo", "ooyyooooyyoo", "oooooyyooooo", "oooooooooooo", "ooyoyyoyyyoo", ".ooyyyyyyoo.", "..oooooooo.."]
MUSHROOM = ["....rrrr....", "..rrwwrrrr..", ".rrrwwrrrwr.", ".rwrrrrrrrr.", "rrrrrwwrrrrr", "rrwrrwwrrwrr", ".wwwwwwwwww.", "...wkwwkw...", "...wwwwww...", "...wwwwww...", "....wwww...."]
APPLE = ["......n...", ".....ngg..", "..rrrnrr..", ".rrrrrrrr.", "rrwrrrrrrr", "rwwrrrrrrr", "rrrrrrrrrr", "rrrrrrrrrr", ".rrrrrrrr.", "..rrrrrr..", "...rr.rr.."]
TREE = [".....y.....", "....ggg....", "....grg....", "...ggggg...", "..gyggggg..", "...ggggg...", "..ggggrgg..", ".gggyggggg.", "ggggggggggg", "....nnn....", "....nnn...."]
HOUSE = ["....rrrr....", "...rrrrrr...", "..rrrrrrrr..", ".rrrrrrrrrr.", "rrrrrrrrrrrr", ".wwwwwwwwww.", ".wyywwwwyyw.", ".wyywnnwyyw.", ".wwwwnnwwww.", ".wwwwnnwwww."]
FISH = ["............", "....ooo.....", "..ooooooo..o", ".owwooooo.oo", "ookwoowooooo", "oooooowooooo", ".oooooooo.oo", "..ooooooo..o", "....ooo....."]
FLOWER = ["....pp.pp...", "...ppppppp..", "...pppyppp..", "....pyyyp...", "...pppyppp..", "...ppppppp..", "....ppgpp...", "......g.gg..", "...gg.ggg...", "....ggg.....", "......g.....", "......g....."]
CAKE = ["....y..y....", "....o..o....", "....w..w....", "..pppppppp..", ".pwpwppwpwp.", ".nnnnnnnnnn.", ".wwwwwwwwww.", ".nnnnnnnnnn.", ".nnnnnnnnnn.", "ssssssssssss"]
CUP = ["..s..s..s...", "...s..s..s..", "............", ".wwwwwwwww..", ".wnnnnnnnwww", ".wwwwwwwww.w", ".wwwwwwwww.w", ".wwwwwwwwww.", "..wwwwwww...", "...wwwww...."]
NOTE = ["....cccccc", "....cccccc", "....c....c", "....c....c", "....c....c", "....c....c", ".ccccccccc"[:9] + "c", "cccc.cccc.", "cccc.cccc.", ".cc...cc.."]
ROCKET = [".....w.....", "....www....", "....wbw....", "...wbbbw...", "...wwbww...", "...wwwww...", "..rwwwwwr..", ".rrwwwwwrr.", ".r..ooo..r.", "....yoy....", ".....y....."]
BUTTERFLY = ["vv.......vv", "vvvv.k.vvvv", "vpvvvkvvvpv", "vppvvkvvppv", ".vvvvkvvvv.", "..vvvkvvv..", ".vcvvkvvcv.", ".vvv.k.vvv.", "..v.....v.."]
MOON = ["....yyyy..", "..yyyy....", ".yyyy.....", ".yyy......", "yyyy......", "yyyy......", ".yyy......", ".yyyy....y", "..yyyyyyy.", "....yyyy.."]
PAL = {"r": R, "p": P, "o": O, "k": (25, 25, 30), "g": G, "w": W, "y": Y, "n": N, "b": B, "c": C, "v": V, "s": S}


def disc(d, x, y, r, c):
    d.ellipse([x - r, y - r, x + r, y + r], fill=c)


def beat(t):
    im = Image.new("RGB", (16, 16))
    h = sprite(HEART, {**PAL, "r": (255, 40, 70)})
    k = [16, 18, 16, 15][t % 4]
    h = h.resize((k, k), Image.NEAREST)
    im.paste(h, ((16 - k) // 2, (16 - k) // 2))
    return im


def smile(t):
    im = Image.new("RGB", (16, 16)); d = ImageDraw.Draw(im)
    d.ellipse([1, 1, 14, 14], fill=Y)
    for x in (5, 10):
        d.line([x, 5, x, 6 if t % 8 else 5], fill=(60, 40, 10))
    d.line([4, 9, 5, 11, 10, 11, 11, 9], fill=(60, 40, 10))
    return im


def sun(t):
    im = Image.new("RGB", (16, 16), (10, 40, 90)); d = ImageDraw.Draw(im)
    for i in range(8):
        a = math.tau * i / 8 + t * math.tau / 64
        d.line([8 + 5 * math.cos(a), 8 + 5 * math.sin(a), 8 + 7.4 * math.cos(a), 8 + 7.4 * math.sin(a)], fill=O)
    disc(d, 8, 8, 3.6, Y)
    return im


def rain(t):
    im = Image.new("RGB", (16, 16)); d = ImageDraw.Draw(im)
    for x, o in ((3, 0), (6, 3), (9, 1), (12, 4)):
        y = 8 + (t + o) % 6 * 1.4
        d.line([x, y, x, y + 1], fill=B)
    disc(d, 5, 5, 2.6, S); disc(d, 9, 4, 3.2, (190, 200, 215)); d.rectangle([3, 5, 13, 7], fill=(190, 200, 215))
    return im


def snowman(t):
    im = Image.new("RGB", (16, 16), (12, 28, 64)); d = ImageDraw.Draw(im); r = random.Random(3)
    for _ in range(9):
        d.point((r.randrange(16), (r.randrange(16) + t) % 16), fill=W)
    disc(d, 8, 11, 4, W); disc(d, 8, 5, 2.6, W)
    d.rectangle([6, 1, 10, 2], fill=(40, 40, 50)); d.point([(7, 4), (9, 4), (8, 9), (8, 11)], fill=(20, 20, 20)); d.point((8, 5), fill=O)
    return im


def fire(t):
    im = Image.new("RGB", (16, 16)); r = random.Random(t % 8)
    for x in range(2, 14):
        h = 11 - abs(x - 7.5) * 1.3 + r.random() * 3.5
        for y in range(int(h)):
            f = y / max(1, h)
            im.putpixel((x, 14 - y), Y if f < .35 else O if f < .7 else R)
    return im


def star(t):
    im = Image.new("RGB", (16, 16)); d = ImageDraw.Draw(im); k = 7.4 - (t % 6 in (2, 3)) * 1.2
    pts = [(8 + (k if i % 2 == 0 else k * .45) * math.sin(math.pi * i / 5), 8 - (k if i % 2 == 0 else k * .45) * math.cos(math.pi * i / 5)) for i in range(10)]
    d.polygon(pts, fill=Y)
    return im


def boat(t):
    im = Image.new("RGB", (16, 16), (90, 180, 240)); d = ImageDraw.Draw(im); y = [0, 1, 1, 0][t // 2 % 4]
    d.polygon([(8, 1 + y), (8, 9 + y), (2, 9 + y)], fill=W); d.polygon([(9, 3 + y), (9, 9 + y), (13, 9 + y)], fill=R)
    d.polygon([(2, 10 + y), (14, 10 + y), (12, 13 + y), (4, 13 + y)], fill=N)
    for x in range(16):
        d.line([x, 13 + (x + t) % 4 // 2, x, 15], fill=B)
    return im


def fireworks(t):
    im = Image.new("RGB", (16, 16)); q = t % 8
    for cx, cy, c, o in ((5, 6, P, 0), (11, 5, C, 3), (8, 10, Y, 5)):
        k = (q + o) % 8
        for i in range(8):
            a = math.tau * i / 8
            x, y = round(cx + math.cos(a) * k * .8), round(cy + math.sin(a) * k * .8)
            if 0 <= x < 16 and 0 <= y < 16 and k < 7:
                im.putpixel((x, y), tuple(int(v * (1 - k / 8)) for v in c))
    return im


def rainbow(t):
    im = Image.new("RGB", (16, 16), (20, 60, 120)); d = ImageDraw.Draw(im)
    for i, c in enumerate((R, O, Y, G, B, V)):
        d.arc([1 + i, 3 + i, 14 - i, 25 - i], 180, 360, fill=c)
    disc(d, 3, 13, 2, W); disc(d, 12, 13, 2, W); disc(d, 14, 14, 2, W)
    return im


def wave(t):
    im = Image.new("RGB", (16, 16), (5, 20, 60)); px = im.load()
    for x in range(16):
        for y in range(16):
            v = y - 7 - 2.4 * math.sin(math.tau * (x + t * 2) / 16)
            if v > 0:
                px[x, y] = W if v < 1 else (30, 150 - int(v * 9), 255 - int(v * 14))
    return im


def still(rows):
    return lambda t: sprite(rows, PAL)


def move(rows, dx=0, dy=1, n=4):
    def f(t):
        im = Image.new("RGB", (16, 16)); k = [0, 1, 1, 0][t % 4]
        im.paste(sprite(rows, PAL), (dx * k, dy * k))
        return im
    return f


# name -> words to find it, number of pictures, drawing
SET = {
    "Heart": ("love valentine", 4, beat), "Smile": ("face emoji happy", 8, smile), "Cat": ("animal pet", 1, still(CAT)), "Sun": ("weather summer", 8, sun),
    "Rain": ("weather cloud", 6, rain), "Snowman": ("winter snow christmas", 16, snowman), "Fire": ("flame hot", 8, fire), "Star": ("night christmas", 6, star),
    "Ghost": ("halloween", 4, move(GHOST)), "Pumpkin": ("halloween autumn", 1, still(PUMPKIN)), "Mushroom": ("autumn nature", 1, still(MUSHROOM)), "Apple": ("fruit food", 1, still(APPLE)),
    "Christmas tree": ("winter", 1, still(TREE)), "House": ("home", 1, still(HOUSE)), "Fish": ("animal sea water", 4, move(FISH, 1, 0)), "Flower": ("spring nature", 1, still(FLOWER)),
    "Cake": ("birthday food party", 1, still(CAKE)), "Coffee": ("cup drink food", 1, still(CUP)), "Music": ("note song party", 4, move(NOTE)), "Rocket": ("space", 4, move(ROCKET)),
    "Butterfly": ("animal spring nature", 1, still(BUTTERFLY)), "Moon": ("night space", 1, still(MOON)), "Boat": ("sea water summer", 8, boat), "Fireworks": ("party new year", 8, fireworks),
    "Rainbow": ("weather colors", 1, rainbow), "Wave": ("sea water", 8, wave),
}


@lru_cache(None)
def frames(name, size=16):
    _, n, f = SET[name]
    out = [f(t) for t in range(n)]
    return [i if size == 16 else i.resize((size, size), Image.NEAREST) for i in out]


def gif(name, size=16):
    fr, b = frames(name, size), io.BytesIO()
    if len(fr) == 1:
        fr[0].save(b, "PNG")
    else:
        fr[0].save(b, "GIF", save_all=True, append_images=list(fr[1:]), duration=140, loop=0, disposal=1)
    return b.getvalue()


# ---------------------------------------------------------------- color gradients
NAMES = ("Morning glow", "Peach field", "Coral reef", "Sunset road", "Candle light", "Autumn forest", "Desert dunes", "Ripe berries", "Rose garden", "Cherry soda",
         "Violet hour", "Lavender hills", "Plum night", "Deep space", "Midnight lake", "Winter sky", "Glacier", "Ocean floor", "Lagoon", "Mint leaves", "Spring meadow",
         "Rain forest", "Lime garden", "Lemon grove", "Golden hour", "Honey", "Copper", "Volcano", "Northern sky", "Neon city", "Bubble gum", "Rainbow", "Pastel rainbow",
         "Silver mist", "Stone", "Coffee and cream")
STOPS = ("ff9a62 ffd9a0", "ffd1b0 ff9f8a", "ff6f61 ffb199 40c9c0", "ff5e3a ff9f43 6a3093", "4a1c00 ff9a3c ffe0a8", "5c2a0e c4501b f0a030", "c79a5b ecd3a2 a86a3d", "5a0f3c c2185b f06292", "ff5c8a ffc1d5 7fbf7f", "b3002d ff4d6d",
         "3a1c71 9b4dca ffaf7b", "7e6bc4 c9b6f2", "2b0a3d 7b2d8b", "05051e 2a1a6e 8a2be2", "02142f 0b4f8a", "8ec5fc e0f0ff", "d8f6ff 7fd8e8 2a8fbd", "01203a 015f7a 02a6a6", "0fd3c0 a8f5e0", "2fbf8f c9f7dd", "7bd152 f4f06a",
         "0b3d20 2e8b57 9fd356", "5fae00 d6ff5c", "fff176 cddc39", "ffb300 ff6f3c", "ffc94d b36b00", "6b3312 d98c4a", "2b0000 d32f2f ffb300", "00c896 3d5afe a13dff", "ff00c8 00e5ff", "ff7ac8 b388ff", "ff0000 ffb000 fff000 00d060 00a0ff 8030ff", "ffb3ba ffdfba ffffba baffc9 bae1ff",
         "9aa5b1 dfe6ec", "4b5563 9ca3af", "4b2e1e f3e0c7")
GRADIENTS = {"%03d %s" % (i + 1, n): [tuple(int(c[k:k + 2], 16) for k in (0, 2, 4)) for c in s.split()] for i, (n, s) in enumerate(zip(NAMES, STOPS))}


# ---------------------------------------------------------------- patterns of one panel (right angle at the top)
TW, TH = 182, 92


def digit(n):
    im = Image.new("L", (TW, TH)); d = ImageDraw.Draw(im)
    d.text((TW / 2, TH * .64), str(n), font=ImageFont.load_default(size=56), fill=255, anchor="mm")
    return lambda x, y: im.getpixel((min(TW - 1, int(x)), min(TH - 1, int(y)))) / 255


def tri(v):
    return abs(v % 2 - 1)


def pattern(name):
    """Brightness (0 to 1) at a point of the panel."""
    n = name.lower()
    words = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine")
    if n in words:
        return digit(words.index(n))
    cx, cy = TW / 2, TH * .62
    sharp = lambda v, k=3: max(0.0, min(1.0, v * k))
    rh = lambda x, y, k=1: abs(x - cx) / k + abs(y - cy)

    def heart(x, y, k):
        a, b = x / k, -y / k + .15
        return (a * a + b * b - .5) ** 3 - 1.4 * a * a * b ** 3 < 0
    F = {
        "glare": lambda x, y: .15 + .85 * max(0, 1 - abs(x - y * .7 - 50) / 34), "lines": lambda x, y: float(y % 22 < 10),
        "squares": lambda x, y: float((x // 15 + y // 15) % 2), "air": lambda x, y: .2 + .8 * (.5 + .5 * math.sin(x / 13 + 2.2 * math.sin(y / 15))),
        "vertical arrows": lambda x, y: float((y + abs((x % 36) - 18)) % 26 < 12), "rhombuses": lambda x, y: float(abs(x % 30 - 15) + abs(y % 30 - 15) < 11),
        "starfish": lambda x, y: sharp(.62 + .38 * math.cos(5 * math.atan2(x - cx, cy - y)) - math.hypot(x - cx, y - cy) / 40, 6),
        "ikat": lambda x, y: float((abs(x % 44 - 22) + (y % 30)) % 18 < 8), "kaleidoscope": lambda x, y: .5 + .5 * math.cos(6 * math.atan2(y - cy, x - cx) + math.hypot(x - cx, y - cy) / 6),
        "cross stitch": lambda x, y: float(min(abs((x % 18) - (y % 18)), abs((x % 18) + (y % 18) - 17)) < 3), "shoal of fish": lambda x, y: float(abs(y % 24 - 12) < 8 * (1 - abs(x % 32 - 12) / 12) or (x % 32 > 24 and abs(y % 24 - 12) < x % 32 - 24)),
        "spades": lambda x, y: float(heart(x % 40 - 20, 18 - y % 40, 13) or (abs(x % 40 - 20) < 2.5 and y % 40 > 22)), "city": lambda x, y: float(y > TH - 14 - [40, 22, 56, 30, 64, 36, 18, 50, 28][int(x // 21) % 9]) * (1 if x % 7 < 5 or y % 9 < 5 else .3),
        "clover": lambda x, y: float(min(math.hypot(x % 40 - 13, y % 40 - 13), math.hypot(x % 40 - 27, y % 40 - 13), math.hypot(x % 40 - 13, y % 40 - 27), math.hypot(x % 40 - 27, y % 40 - 27)) < 8),
        "haddon": lambda x, y: float(min(x % 24, y % 24) < 5 or abs(x % 24 - y % 24) < 3), "seashell": lambda x, y: float((math.hypot(x - cx, y - TH) + 9 * abs(math.sin(8 * math.atan2(x - cx, TH - y)))) % 24 < 12),
        "merry merry": lambda x, y: sharp(.5 + .5 * math.sin(x / 8) * math.cos(y / 8), 1.4), "aztec": lambda x, y: float((abs((x // 8) * 8 % 64 - 28) + (y // 8) * 8) % 40 < 18), "chevron": lambda x, y: float((y + abs(x % 40 - 20)) % 20 < 10),
        "moroccan": lambda x, y: float(abs(math.sin(x / 11) + math.sin(y / 11)) < .75), "boats": lambda x, y: float((y % 34 > 24 and abs(x % 44 - 22) < 40 - y % 34) or (y % 34 < 22 and 0 < x % 44 - 22 < (y % 34) * .7)),
        "hearts": lambda x, y: float(heart(x % 38 - 19, y % 34 - 17, 15)), "little heart": lambda x, y: float(heart(x - cx, y - cy, 26)), "sea island": lambda x, y: .1 + .9 * float((y + 6 * math.sin(x / 16)) % 18 < 7),
        "honeycomb": lambda x, y: float(max(abs((x + (int(y // 21) % 2) * 12) % 24 - 12) * 1.1, abs(y % 21 - 10.5)) < 9), "dollar": lambda x, y: float(math.hypot(x % 34 - 17, y % 34 - 17) < 13) * (.35 if abs(x % 34 - 17) < 3 else 1),
        "cross": lambda x, y: float(abs(x - cx) < 11 or abs(y - cy) < 11), "arrow bold": lambda x, y: float(18 < y + 0 - abs(x - cx) * .8 < 48), "window": lambda x, y: float(abs(x % 46 - 23) < 19 and abs(y % 46 - 23) < 19 and abs(x % 46 - 23) > 2 and abs(y % 46 - 23) > 2),
        "rhombus": lambda x, y: float(rh(x, y) < 28), "double rhombus": lambda x, y: float(rh(x, y) < 14 or 24 < rh(x, y) < 36), "triple rhombus": lambda x, y: float(rh(x, y) % 20 < 11), "countour rhombus": lambda x, y: float(22 < rh(x, y) < 32),
        "mountain": lambda x, y: float(y > 40 + 24 * tri(x / 34) + 10 * tri(x / 13)), "dawn": lambda x, y: max(0, 1 - math.hypot(x - cx, (y - TH) * 1.3) / 95), "triangle": lambda x, y: float(y - abs(x - cx) > 26 and y < TH - 16),
        "glitter": lambda x, y: (int(hashlib.md5(b"%d,%d" % (x // 9, y // 9)).hexdigest()[:2], 16) / 255) ** 2, "rounding edges": lambda x, y: sharp(1.1 - math.hypot(x - cx, y - cy - 4) / 40, 5), "stairs": lambda x, y: float((x // 14 * 14 + y) % 40 < 20),
        "vertical triangles": lambda x, y: float(abs(x % 30 - 15) < (y % 30) / 2), "horizontal triangles": lambda x, y: float(abs(y % 30 - 15) < (x % 30) / 2), "countour line": lambda x, y: float(not (y - abs(x - cx) > 16 and y < TH - 9)),
        "triangle pattern": lambda x, y: float(abs((x + (int(y // 22) % 2) * 13) % 26 - 13) < (y % 22) * .6), "gingham": lambda x, y: .2 + .4 * (x % 28 < 14) + .4 * (y % 28 < 14), "fish scales": lambda x, y: float((math.hypot((x + (int(y // 14) % 2) * 14) % 28 - 14, y % 14) % 14) < 8),
        "snake": lambda x, y: float(abs(y - cy + 6 - 16 * math.sin(x / 15)) < 9), "flower": lambda x, y: sharp(.7 + .3 * math.cos(6 * math.atan2(y - cy, x - cx)) - math.hypot(x - cx, y - cy) / 38, 6) * (0.25 if math.hypot(x - cx, y - cy) < 8 else 1),
    }
    return F.get(n, F["rhombuses"])


@lru_cache(8)
def panel(name):
    """The pattern on one panel, white on black."""
    f = pattern(name)
    im = Image.new("L", (TW, TH))
    im.putdata([int(255 * max(0, min(1, f(x, y)))) if y >= abs(x - TW / 2) - .5 else 0 for y in range(TH) for x in range(TW)])
    return im


def patch(name, w, h):
    """A patchwork with as many fields and tones as its name says."""
    r = random.Random(name)
    n = {"1x1": 2, "2x2": 4, "4x4": 4, "6x6": 6, "8x8": 8}.get(next((k for k in ("1x1", "2x2", "4x4", "6x6", "8x8") if k in name), ""), 4)
    while True:
        one = [[r.randrange(4) for _ in range((n + 1) // 2)] for _ in range((n + 1) // 2)]
        if n == 2 or len({v % 2 for row in one for v in row}) == 2:
            break
    tone = [30, 110, 180, 255] if "Colors 4" in name or "Colors 3" in name else [30, 255, 30, 255]
    im = Image.new("L", (h * 3, h * 3)); d = ImageDraw.Draw(im); s = h * 3 / n
    for y in range(n):
        for x in range(n):
            a, b = min(x, n - 1 - x), min(y, n - 1 - y)
            v = one[b][a]
            box = [x * s, y * s, (x + 1) * s, (y + 1) * s]
            d.rectangle(box, fill=tone[v])
            if (a + b + v) % 2:
                left, top = x < n / 2, y < n / 2
                c = [(box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3])]
                del c[{(True, True): 2, (False, True): 3, (False, False): 0, (True, False): 1}[(left, top)]]
                d.polygon(c, fill=tone[(v + 1) % 4])
    return im
