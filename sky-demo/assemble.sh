#!/bin/bash
# assemble.sh <out>: puts the finished website together (needs npm and Python with Pillow)
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$1"
out=$(cd "$1" && pwd)
pyodide=314.0.8

cp -r "$here/site/." "$out/"
# the effects are painted by the code of the integration
mkdir -p "$out/py/lametric"
for name in color_presets pixel_flags sacn sky_animations sky_dynamics sky_gif sky_gradient sky_layout sky_mask sky_motion sky_pixels sky_render stream_templates; do
  cp "$here/../custom_components/lametric_local_extended/$name.py" "$out/py/lametric/"
done
# Python for the browser
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
(cd "$tmp" && npm pack --silent "pyodide@$pyodide" >/dev/null && tar xzf "pyodide-$pyodide.tgz")
cp "$tmp"/package/{pyodide.mjs,pyodide.asm.mjs,pyodide.asm.wasm,python_stdlib.zip,pyodide-lock.json} "$out/pyodide/"
python3 - "$out/pyodide" <<'PY'
import hashlib, json, pathlib, sys
folder = pathlib.Path(sys.argv[1])
want = json.loads((folder / "pyodide-lock.json").read_text())["packages"]["pillow"]
if hashlib.sha256((folder / want["file_name"]).read_bytes()).hexdigest() != want["sha256"]:
    sys.exit("Pillow does not fit this Pyodide")
PY
# what the page shows before Python has loaded
python3 "$here/start.py" "$out"
