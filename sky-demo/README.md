# SKY display demo

A simulation of the touch display pages for the LaMetric SKY, for the browser:
<https://helgek.github.io/lametric-hass-local-extended/>

Nothing in it reaches a real device. It is unofficial and not made or approved
by LaMetric or Divoom.

- `site/`: the website. `ui.wasm` holds the display pages (LVGL), `py/sim.py`
  plays Home Assistant and the light in Pyodide, `py/pictures.py` draws the
  sample pictures, patterns and gradients.
- `source/`: C++ of the display pages. `source/build.sh <emsdk> <lvgl> <out>`
  translates them to `site/ui.js` and `site/ui.wasm` (LVGL 9.6.0).
  `source/pages/` is generated from the configuration of the display.
- `assemble.sh <out>`: adds the effects code of the integration and Pyodide and
  draws the start pictures. Try it with
  `sky-demo/assemble.sh /tmp/demo && python3 -m http.server -d /tmp/demo`.

`.github/workflows/sky-demo.yml` runs `assemble.sh` and brings the result to
GitHub Pages after each change on `main`. In the settings of the repository,
Pages → Source has to be **GitHub Actions**.

Licenses of the parts: [site/licenses.txt](site/licenses.txt)
