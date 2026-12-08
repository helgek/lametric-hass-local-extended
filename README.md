# LaMetric Local Extended

Home Assistant integration for LaMetric devices on the local network, with
full control of the **LaMetric SKY's apps / effects**.

Based on [LaMetric Local (`lametric_hass_local`)](https://github.com/ElectroAttacks/lametric-hass-local)
by ElectroAttacks and kept in step with it: everything it offers is here too
(device API, discovery, notifications, the SKY's stream renderer and layout /
mask previews, widget action services, repairs, reconfigure). On top:

- **Every chosen SKY app / effect as its own device** with all its settings,
  read from the SKY's own settings pages (no built-in list of apps): colours,
  gradients, styles, sliders, switches, Clock face, GIFs, flags, Patchwork
  Quilts and more, each shown only while it applies.
- **Colour presets** (palettes, 198 countries, themes) and **flag pictures**,
  marked **(extra)**, the LaMetric app's own **(LaMetric)**.
- **Icon library**: search the LaMetric icon gallery for the Clock face and
  the GIFs.
- **Show … switches** per app / effect for groups of entities that start
  disabled.
- **SKY settings** (text, sleep mode, time server, sharing, privacy, shape),
  **sACN**, activate / copy / delete / order apps / effects, **Device Mode**.
- Support dump and **Check API** button (proof for maintainers).

Domain: `lametric_local_extended` (services such as
`lametric_local_extended.find_icons`), so it never collides with LaMetric
Local.

## Requirements

- Home Assistant 2026.12.0 or later
- A LaMetric device on the local network (the SKY extras need a LaMetric SKY)

## Installation (HACS)

1. HACS → ⋮ → **Custom repositories** → add
   `https://github.com/helgek/lametric-hass-local-extended`, type
   **Integration**.
2. Install **LaMetric Local Extended** and restart Home Assistant.

## Setup

**Coming from LaMetric Local:** Settings → Devices & services → **Add
integration** → *LaMetric Local Extended* → **Take over a device from LaMetric
Local**. The device keeps its entity ids, names, areas, settings and history;
the LaMetric Local entry is disabled afterwards; delete it once everything
works.

**New device:** choose **Set up a device** and enter the host and the device
API key (LaMetric app → Device → Settings → Wi-Fi, or
https://developer.lametric.com/user/devices). A SKY then asks which apps /
effects get their own device (changeable under **Configure**).

## Relation to LaMetric Local

Changes of LaMetric Local are merged regularly. Features that suit it are
offered to its maintainer as issues / pull requests against its current
version. See [CHANGELOG.md](CHANGELOG.md).

## Development

`uv sync --all-groups`, then `uv run pytest`, `uv run ruff check .`,
`uv run mypy custom_components` (Python 3.14.2 or later).
