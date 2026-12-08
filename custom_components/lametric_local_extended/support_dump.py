"""Support dump: everything needed to check the app detection of a SKY.

Collects, for every app installed on the SKY, the app description, the
settings of each instance and the app's settings page (the page the LaMetric
app and the web UI show, with its scripts), plus what the integration made of
it (analysed or basic support). The result is a zip file in the
Home Assistant configuration folder, ready to attach to an issue.

Also included, per app: what its settings page asks for when it opens (the
answers of the app actions it calls and the app files it loads), so the
dump shows everything the integration can see.

Not included: the API key, Wi-Fi and network details. Included: the effect
settings themselves (colours, names, GIFs stored in the GIFs app).
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import posixpath
import re
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import quote, urlsplit

from homeassistant.const import __version__ as ha_version
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.loader import async_get_integration
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .private_api import LaMetricPrivateApiError, resolve_script
from .settings_analysis import page_sources

if TYPE_CHECKING:
    from .coordinator import LaMetricCoordinator

DUMP_FOLDER = "lametric_dumps"
# Device files that help to understand the apps (no network details)
DEVICE_ENDPOINTS = (
    "/api/v1/apps/status",
    "/api/v1/apps/order",
    "/api/v1/layout",
    "/api/v1/layout/panels",
    "/api/v1/resources/panel-masks",
    "/api/v1/dmx",
    "/api/v1/display",
    "/api/v1/display/text/list",
    "/api/v1/screensaver",
    # the device's settings page and the settings Home Assistant shows from it
    "/api/v1/device/settings",
    "/api/v1/privacy",
    "/api/v1/autoupdate",
    "/api/v1/clock",
    "/api/v1/i18n/locale",
    "/api/v1/i18n/locales/languages",
    "/api/v1/i18n/locales/regions",
)
_SCRIPT_SRC = re.compile(r"""<script[^>]+src=["']([^"']+)["']""")
_SAFE = re.compile(r"[^A-Za-z0-9._-]")
PAUSE = 0.05  # seconds between requests, to go easy on the SKY


def _safe(name: str) -> str:
    return _SAFE.sub("_", name)


class _Collector:
    """Downloads files from the SKY and keeps a log of every request."""

    def __init__(self, parent: LaMetricCoordinator) -> None:
        assert parent.app_settings is not None
        self.api = parent.app_settings.api
        self.files: dict[str, bytes] = {}
        self.log: list[dict[str, Any]] = []
        self._bundles: dict[str, str] = {}

    async def get(self, path: str) -> bytes | None:
        try:
            body = await self.api.get_raw(path)
        except LaMetricPrivateApiError as error:
            self.log.append({"path": path, "status": error.status, "error": str(error)})
            return None
        finally:
            await asyncio.sleep(PAUSE)
        self.log.append({"path": path, "status": 200, "bytes": len(body)})
        return body

    async def action(self, package: str, widget: str, name: str) -> Any:
        """Answer of an app action a settings page calls (it only reads)."""
        path = f"/api/v1/apps/{package}/{widget}/invoke_action ({name})"
        try:
            answer = await self.api.invoke_action(package, widget, name)
        except LaMetricPrivateApiError as error:
            self.log.append({"path": path, "status": error.status, "error": str(error)})
            return None
        finally:
            await asyncio.sleep(PAUSE)
        self.log.append({"path": path, "status": 200})
        return answer

    def add_json(self, name: str, data: Any) -> None:
        self.files[name] = json.dumps(data, indent=1, ensure_ascii=False).encode()

    async def settings_page(self, package: str, folder: str) -> str | None:
        """index.html and its scripts; identical scripts are stored once.

        Returns the main script's text.
        """
        base = f"/api/v1/apps/{package}/res/assets/web_settings/"
        index = await self.get(base + "index.html")
        if index is None:
            return None
        main: str | None = None
        self.files[f"{folder}/web_settings/index.html"] = index
        for src in _SCRIPT_SRC.findall(index.decode("utf-8", "replace")):
            if src.startswith(("http:", "https:", "//")):
                continue  # only the SKY's own scripts
            path = resolve_script(base, src)
            script = await self.get(path)
            if script is None:
                continue
            digest = hashlib.sha256(script).hexdigest()[:16]
            known = digest in self._bundles
            name = self._bundles.setdefault(
                digest, f"bundles/{digest}_{posixpath.basename(path)}"
            )
            if not known:
                self.files[name] = script
            if "main" in posixpath.basename(path):
                # points to the page's main script (stored once for all apps)
                marker = "SAME_AS.txt" if known else "BUNDLE.txt"
                self.files[f"{folder}/web_settings/{marker}"] = name.encode()
                main = script.decode("utf-8", "replace")
        return main

    async def page_data(
        self, package: str, widgets: list[str], folder: str, script: str
    ) -> None:
        """What the page loads when it opens: app files and action answers."""
        actions, resources = page_sources(script)
        data: dict[str, Any] = {}
        for path in resources:
            body = await self.get(f"/api/v1/apps/{quote(package)}{path}")
            if body is not None:
                try:
                    data[f"resource:{path}"] = json.loads(body)
                except ValueError:
                    data[f"resource:{path}"] = body.decode("utf-8", "replace")
        if widgets:
            for name in actions:
                answer = await self.action(package, widgets[0], name)
                if answer is not None:
                    data[f"action:{name}"] = answer
        if data:
            self.add_json(f"{folder}/page_data.json", data)

    @property
    def page_count(self) -> int:
        return len(self._bundles)


async def async_create_dump(
    hass: HomeAssistant, parent: LaMetricCoordinator
) -> tuple[Path, int]:
    """Collect the dump and write it as a zip; returns the file and its size."""
    app_settings = parent.app_settings
    if app_settings is None:
        raise HomeAssistantError(
            "The support dump needs the SKY's app / effect settings"
        )
    collector = _Collector(parent)

    for endpoint in DEVICE_ENDPOINTS:
        if (body := await collector.get(endpoint)) is not None:
            collector.files[f"device/{_safe(endpoint.strip('/'))}.json"] = body

    # the style pictures (what the style previews show)
    for mask in app_settings.masks:
        image = str(mask.get("image") or "")
        path = urlsplit(image).path if "://" in image else image
        if path.startswith("/") and (body := await collector.get(path)) is not None:
            collector.files[f"device/panel-masks/{_safe(path.rsplit('/', 1)[-1])}"] = (
                body
            )

    # installed apps with their names as the LaMetric app shows them
    apps: dict[str, Any] = {}
    for package, app in sorted(parent.apps.items()):
        apps[package] = {
            "title": getattr(app, "title", None),
            "widgets": {
                widget_id: {
                    "index": getattr(widget, "index", None),
                    "visible": getattr(widget, "visible", None),
                }
                for widget_id, widget in (getattr(app, "widgets", None) or {}).items()
            },
        }
    collector.add_json("device/apps.json", apps)

    for package, info in apps.items():
        folder = f"apps/{_safe(package)}"
        body = await collector.get(f"/api/v1/apps/{quote(package)}")
        widgets = set(info["widgets"])
        if body is not None:
            collector.files[f"{folder}/app.json"] = body
            try:
                description = json.loads(body)
            except ValueError:
                description = {}
            for widget in description.get("widgets") or []:
                if isinstance(widget, dict) and widget.get("uuid"):
                    widgets.add(str(widget["uuid"]))
        for widget_id in sorted(widgets):
            settings = await collector.get(
                f"/api/v1/apps/{quote(package)}/{quote(widget_id)}/settings"
            )
            if settings is not None:
                collector.files[f"{folder}/settings_{_safe(widget_id)}.json"] = settings
        script = await collector.settings_page(package, folder)
        if script is not None:
            await collector.page_data(package, sorted(widgets), folder, script)

    integration = await async_get_integration(hass, DOMAIN)
    state = parent.data
    collector.add_json(
        "summary.json",
        {
            "created": dt_util.utcnow().isoformat(),
            "integration_version": str(integration.version),
            "home_assistant_version": ha_version,
            "device": {
                "model": str(getattr(state, "model", "")),
                "os_version": str(getattr(state, "os_version", "")),
            },
            "apps": len(apps),
            "settings_pages": collector.page_count,
            "selected_effects": {
                ref: app_settings.support_of(ref.partition("|")[0])
                for ref in app_settings.selected
            },
            "support": {package: app_settings.support_of(package) for package in apps},
        },
    )
    collector.add_json(
        "integration/settings_analysis.json", app_settings.stored_analyses()
    )
    collector.add_json("requests_log.json", collector.log)

    stamp = dt_util.now().strftime("%Y%m%d_%H%M%S")
    target = Path(hass.config.path(DUMP_FOLDER)) / f"lametric_sky_dump_{stamp}.zip"
    size = await hass.async_add_executor_job(_write_zip, target, collector.files)
    return target, size


def _write_zip(target: Path, files: dict[str, bytes]) -> int:
    target.parent.mkdir(parents=True, exist_ok=True)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(files.items()):
            archive.writestr(name, data)
    target.write_bytes(buffer.getvalue())
    return len(buffer.getvalue())
