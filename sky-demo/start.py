#!/usr/bin/env python3
"""start.py <web>: draws what the page shows before Python has loaded in the browser (start/*.png, start/start.json)."""
import json
import os
import shutil
import sys
from datetime import datetime

web = os.path.abspath(sys.argv[1])
sys.path.insert(0, web + "/py")
import sim  # noqa: E402


class Noon(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 1, 1, 10, 8)


sim.datetime = Noon
import datetime as dt  # noqa: E402
dt.datetime = Noon
sim.first()
out = web + "/start"
shutil.rmtree(out, True)
os.makedirs(out)
films = sim.Image.new("RGB", (sim.W * len(sim.NAMES), sim.PICS["fx_01.png"].height))      # the previews side by side
for name, im in sim.PICS.items():
    if name.startswith("fx_"):
        films.paste(im, (sim.W * (int(name[3:5]) - 1), 0))
    else:
        im.save(out + "/" + name, optimize=True)
films.save(out + "/films.png", optimize=True)
json.dump({"values": sim.S, "items": sim.ITEMS, "size": [sim.W, sim.H], "panels": sim.TRIANGLES}, open(out + "/start.json", "w"), ensure_ascii=False)
files = sorted(os.path.relpath(os.path.join(d, f), web) for d, _, fs in os.walk(web + "/py") for f in fs if f.endswith((".py", ".json")))
files += sorted("start/" + f for f in os.listdir(out) if f.startswith("tiles_"))
json.dump(files, open(web + "/start/files.json", "w"))
shutil.rmtree(web + "/py/__pycache__", True)
shutil.rmtree(web + "/py/lametric/__pycache__", True)
print(len(sim.PICS), "pictures")
