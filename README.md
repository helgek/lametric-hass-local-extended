# LaMetric Local Extended

Home Assistant integration for LaMetric devices on the local network, with
full control of the **LaMetric SKY's apps / effects**.

Based on [LaMetric Local (`lametric_hass_local`)](https://github.com/ElectroAttacks/lametric-hass-local)
by ElectroAttacks. Changes are listed in [CHANGELOG.md](CHANGELOG.md).

If you like this integration, I am happy about a small donation:

<a href="https://buymeacoffee.com/helgek"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me a Coffee" height="45"></a>

Domain: `lametric_local_extended` (services such as
`lametric_local_extended.find_icons`), so it never collides with LaMetric
Local.

## Try it in the browser

[![Touch display pages with a simulated SKY above them](https://raw.githubusercontent.com/helgek/lametric-hass-local-extended/main/sky-demo/preview.png)](https://helgek.github.io/lametric-hass-local-extended/)

The [SKY display demo](https://helgek.github.io/lametric-hass-local-extended/)
simulates touch display pages for the SKY: effects, apps, pictures, colors and
patterns. Nothing in it reaches a real device.

## Requirements

- Home Assistant 2026.12.2 or later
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

## Development

`uv sync --all-groups`, then `uv run pytest`, `uv run ruff check .`,
`uv run mypy custom_components` (Python 3.14.2 or later).
