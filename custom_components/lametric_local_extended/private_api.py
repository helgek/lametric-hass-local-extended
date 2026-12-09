"""Client for the private LaMetric SKY web-admin API (``/api/v1``).

The documented device API (``/api/v2``, handled by ``lametric-py``) has no
endpoints for app/effect settings or DMX. The LaMetric mobile app and the
device's own web admin use a private API on plain HTTP port 80 instead:

- ``GET/PUT /api/v1/apps/{package}/{widget}/settings`` - full settings object
  of one app instance (widget). The device expects the complete object on PUT.
- ``GET /api/v1/apps/{package}`` - app description incl. all widgets with
  their current settings.
- ``GET/PUT /api/v1/dmx`` - sACN/DMX input configuration.
- ``GET /api/v1/resources/panel-masks`` - available surface styles.

The private API accepts the device API key (the one used for ``/api/v2``),
sent as cookie ``authorization=<api key>:`` like the web admin does.
"""

from __future__ import annotations

import asyncio
import copy
import gzip
import json as jsonlib
import posixpath
import re
import time
from typing import Any

import aiohttp

DEFAULT_TIMEOUT = 20  # the SKY saves before it answers and can be slow

_NUMBER = re.compile(r"-?\d+(\.\d+)?")


class LaMetricPrivateApiError(Exception):
    """Generic error talking to the private API."""

    def __init__(self, message: str, status: int | None = None) -> None:
        """Keep the HTTP status (if any) for callers that need it."""
        super().__init__(message)
        self.status = status


class LaMetricPrivateApiAuthError(LaMetricPrivateApiError):
    """The device rejected the credentials (HTTP 401/403)."""


class LaMetricPrivateApiConnectionError(LaMetricPrivateApiError):
    """The device could not be reached or did not answer in time."""


def coerce_like(current: Any, new: Any) -> Any:
    """Convert ``new`` to the JSON type the device currently stores.

    The SKY stores slider values as strings ("71"), choices as integers and
    switches as booleans. Writing a different type can be misread, so every
    value is written back in the type it already has.
    """
    if isinstance(current, bool):
        if isinstance(new, str):
            return new.strip().lower() in ("1", "true", "on", "yes")
        return bool(new)
    if isinstance(current, str) and _NUMBER.fullmatch(current):
        if isinstance(new, bool):
            return str(int(new))
        if isinstance(new, float) and new.is_integer():
            return str(int(new))
        return str(new)
    if isinstance(current, int):
        return int(float(new))
    if isinstance(current, float):
        return float(new)
    return new


def merge_settings(current: dict[str, Any], changes: dict[str, Any]) -> dict[str, Any]:
    """Return the complete settings object with ``changes`` applied.

    Keys may be dotted paths into nested objects ("color.scheme"); missing
    intermediate objects are created. Unknown keys are added as given; known
    keys keep their type.
    """
    merged = copy.deepcopy(current)
    for key, value in changes.items():
        *parents, leaf = key.split(".")
        target = merged
        for part in parents:
            child = target.get(part)
            if not isinstance(child, dict):
                child = {}
                target[part] = child
            target = child
        target[leaf] = coerce_like(target[leaf], value) if leaf in target else value
    return merged


_SCRIPT = re.compile(r"""<script[^>]+src=["']([^"']+\.js)["']""")


def settings_script(index_html: str) -> str | None:
    """``src`` of the main script of a settings page, as written in the page."""
    scripts: list[str] = _SCRIPT.findall(index_html)
    main = [s for s in scripts if "main" in s.rsplit("/", 1)[-1]]
    candidates = main or scripts
    return candidates[-1] if candidates else None


def resolve_script(page_dir: str, src: str) -> str:
    """Device path of a script: pages use "./static/js/x.js" or absolute paths."""
    path = src.split("?")[0]
    if path.startswith("/"):
        return posixpath.normpath(path)
    return posixpath.normpath(f"{page_dir.rstrip('/')}/{path}")


class LaMetricPrivateApi:
    """Minimal async client for the private ``/api/v1`` interface."""

    def __init__(
        self,
        host: str,
        session: aiohttp.ClientSession,
        key: str | None = None,
        password: str = "",
        timeout: float = DEFAULT_TIMEOUT,
        fallback: tuple[str, str] | None = None,
    ) -> None:
        """Create a client for the device at ``host`` (port 80).

        ``fallback``: other credentials (key, password), tried once when the
        SKY rejects the key (401/403); the ones that work are kept.
        """
        self.host = host
        self._session = session
        self._key = key
        self._password = password
        self._fallback = fallback
        self._timeout = aiohttp.ClientTimeout(total=timeout)
        self.lab: Any = None  # polling values (polling.py)

    @property
    def has_credentials(self) -> bool:
        """Return whether a key is configured."""
        return bool(self._key)

    def _headers(self, authorised: bool) -> dict[str, str]:
        headers = {"X-Requested-With": "XMLHttpRequest", "Accept": "application/json"}
        if authorised:
            if not self._key:
                raise LaMetricPrivateApiAuthError("No private API key configured")
            headers["Cookie"] = (
                f"no-auth-challenge=1; authorization={self._key}:{self._password}"
            )
        return headers

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,
        authorised: bool = True,
    ) -> Any:
        lab = self.lab
        if lab is not None and (gap := float(lab.get("request_gap") or 0)) > 0:
            await asyncio.sleep(gap)
        started = time.monotonic()
        try:
            try:
                result = await self._do_request(method, path, json, authorised)
            except LaMetricPrivateApiAuthError:
                if not authorised or self._fallback is None:
                    raise
                (self._key, self._password), self._fallback = (
                    self._fallback,
                    (self._key or "", self._password),
                )
                result = await self._do_request(method, path, json, authorised)
        except LaMetricPrivateApiError as error:
            if lab is not None:
                lab.record_v1(method, path, time.monotonic() - started, str(error))
            raise
        if lab is not None:
            lab.record_v1(method, path, time.monotonic() - started, None)
        return result

    async def _do_request(
        self, method: str, path: str, json: Any, authorised: bool
    ) -> Any:
        url = f"http://{self.host}{path}"
        try:
            async with self._session.request(
                method,
                url,
                json=json,
                headers=self._headers(authorised),
                timeout=self._timeout,
            ) as response:
                if response.status in (401, 403):
                    raise LaMetricPrivateApiAuthError(
                        f"Device rejected the private API key ({response.status})",
                        response.status,
                    )
                if response.status >= 400:
                    body = await response.text()
                    raise LaMetricPrivateApiError(
                        f"{method} {path} failed with {response.status}: {body[:200]}",
                        response.status,
                    )
                text = await response.text()
        except TimeoutError as error:
            raise LaMetricPrivateApiConnectionError(
                f"Timeout talking to {self.host}"
            ) from error
        except aiohttp.ClientError as error:
            raise LaMetricPrivateApiConnectionError(
                f"Error talking to {self.host}: {error}"
            ) from error

        if not text.strip():
            return None
        try:
            return jsonlib.loads(text)
        except ValueError:
            return text

    # Login as the web portal ----------------------------------------------

    async def request_login(self, group: str = "web_admin") -> dict[str, Any]:
        """Start the web portal's login: the SKY asks for a button press.

        Returns the challenge: ``uuid``, ``type`` ("button" or "password"),
        ``duration`` (seconds) and its state.
        """
        data = await self._request(
            "POST", f"/api/v1/user/request?group={group}", authorised=False
        )
        challenge = data.get("challenge") if isinstance(data, dict) else None
        if not isinstance(challenge, dict) or not challenge.get("uuid"):
            raise LaMetricPrivateApiError(f"Unexpected login answer: {data}")
        return challenge

    async def login_state(self, uuid: str) -> str:
        """State of a login: "in-progress", "resolved", "canceled", "expired"."""
        data = await self._request(
            "GET", f"/api/v1/user/challenge/{uuid}", authorised=False
        )
        return str((data or {}).get("state") or (data or {}).get("status") or "")

    async def answer_login(self, uuid: str, answer: dict[str, Any]) -> None:
        """Answer a login that asks for the device password."""
        await self._request(
            "PUT", f"/api/v1/user/challenge/{uuid}", json=answer, authorised=False
        )

    async def finish_login(self, uuid: str) -> tuple[str, str]:
        """Key and password of the new login (after the button press)."""
        data = await self._request(
            "POST",
            "/api/v1/user/request/exchange",
            json={"challenge_id": uuid},
            authorised=False,
        )
        user = (data or {}).get("user") if isinstance(data, dict) else None
        if not isinstance(user, dict) or not user.get("key"):
            raise LaMetricPrivateApiError("The SKY sent no login")
        return str(user["key"]), str(user.get("password") or "")

    # Apps ----------------------------------------------------------------

    async def get_app(self, package: str) -> dict[str, Any]:
        """Return the app description including all widgets and settings."""
        data = await self._request("GET", f"/api/v1/apps/{package}")
        return data if isinstance(data, dict) else {}

    async def get_apps_status(self) -> list[dict[str, Any]]:
        """Return all installed packages with their install state."""
        data = await self._request("GET", "/api/v1/apps/status")
        return data if isinstance(data, list) else []

    async def get_widget_settings(self, package: str, widget: str) -> dict[str, Any]:
        """Return the settings object of one widget."""
        data = await self._request("GET", f"/api/v1/apps/{package}/{widget}/settings")
        return data if isinstance(data, dict) else {}

    async def put_widget_settings(
        self, package: str, widget: str, settings: dict[str, Any]
    ) -> None:
        """Write the complete settings object of one widget."""
        if not settings:
            raise LaMetricPrivateApiError("Refusing to write empty settings")
        await self._request(
            "PUT", f"/api/v1/apps/{package}/{widget}/settings", json=settings
        )

    async def update_widget_settings(
        self, package: str, widget: str, changes: dict[str, Any]
    ) -> dict[str, Any]:
        """Re-read the widget settings, apply ``changes`` and write them back.

        Re-reading right before writing keeps changes made in the LaMetric app
        in the meantime. Returns the object that was written.
        """
        current = await self.get_widget_settings(package, widget)
        if not current:
            raise LaMetricPrivateApiError(
                f"No settings found for {package}/{widget}; nothing written"
            )
        merged = merge_settings(current, changes)
        await self.put_widget_settings(package, widget, merged)
        return merged

    async def clone_widget(self, package: str, widget: str) -> None:
        """Create a copy of an app instance (as the web admin does)."""
        await self._request("GET", f"/api/v1/apps/{package}/{widget}/clone")

    async def delete_widget(self, package: str, widget: str) -> None:
        """Delete an app instance."""
        await self._request("DELETE", f"/api/v1/apps/{package}/{widget}")

    async def get_app_order(self) -> list[str]:
        """Return all widget ids in display order (Auto mode cycles in it)."""
        data = await self._request("GET", "/api/v1/apps/order")
        return [str(w) for w in data] if isinstance(data, list) else []

    async def put_app_order(self, order: list[str]) -> None:
        """Write the complete display order (the web admin POSTs the list)."""
        if not order:
            raise LaMetricPrivateApiError("Refusing to write an empty app order")
        await self._request("POST", "/api/v1/apps/order", json=order)

    # Device --------------------------------------------------------------

    async def get_dmx(self) -> dict[str, Any]:
        """Return the sACN/DMX configuration (empty if never configured)."""
        data = await self._request("GET", "/api/v1/dmx")
        return data if isinstance(data, dict) else {}

    async def put_dmx(self, config: dict[str, Any]) -> None:
        """Write the complete sACN/DMX configuration."""
        await self._request("PUT", "/api/v1/dmx", json=config)

    async def highlight_panel(self, panel: str, color: str = "#FFFF00") -> None:
        """Light one panel up (sACN panel setup: "Locate")."""
        await self._request(
            "POST", "/api/v1/dmx/highlight", json={"uuid": panel, "color": color}
        )

    async def get_app_resource(self, package: str, path: str) -> Any:
        """Return a JSON resource bundled with an app (e.g. a pattern list)."""
        return await self._request("GET", f"/api/v1/apps/{package}/res/{path}")

    async def get_raw(self, path: str, max_bytes: int = 8 * 1024 * 1024) -> bytes:
        """A file the device serves, as bytes (scripts may come gzip-compressed)."""
        body = await self.download(f"http://{self.host}{path}", max_bytes)
        if body[:2] == b"\x1f\x8b":  # gzip without Content-Encoding header
            body = gzip.decompress(body)
        return body

    async def get_settings_page(self, package: str) -> tuple[str, str] | None:
        """Main script of an app's settings page: ``(script name, source)``.

        ``None`` if the app has no settings page.
        """
        base = f"/api/v1/apps/{package}/res/assets/web_settings"
        try:
            index = (await self.get_raw(f"{base}/index.html")).decode(
                "utf-8", "replace"
            )
        except LaMetricPrivateApiError as error:
            if error.status == 404:
                return None
            raise
        src = settings_script(index)
        if src is None or src.startswith(("http:", "https:", "//")):
            return None
        script = resolve_script(base, src)
        source = await self.get_raw(script)
        return posixpath.basename(script), source.decode("utf-8", "replace")

    async def invoke_action(
        self, package: str, widget: str, action: str, params: Any = None
    ) -> Any:
        """Run an action of an app instance (used by settings pages)."""
        return await self._request(
            "PUT",
            f"/api/v1/apps/{package}/{widget}/invoke_action?timeout=5000",
            json={"action_id": action, "params": params},
        )

    async def get_device_icons(self) -> list[dict[str, Any]]:
        """Return the icons stored on the device (id, name, url)."""
        data = await self._request("GET", "/api/v1/resources/icons")
        return (
            [i for i in data if isinstance(i, dict)] if isinstance(data, list) else []
        )

    async def download(self, url: str, max_bytes: int = 512 * 1024) -> bytes:
        """Download a file the device serves (e.g. an icon image)."""
        try:
            async with self._session.get(
                url, headers=self._headers(True), timeout=self._timeout
            ) as response:
                if response.status >= 400:
                    raise LaMetricPrivateApiError(
                        f"GET {url} failed with {response.status}", response.status
                    )
                # read to the end: a single read() only returns what has
                # arrived so far (large settings-page scripts were cut off)
                body = bytearray()
                async for chunk in response.content.iter_chunked(64 * 1024):
                    body.extend(chunk)
                    if len(body) > max_bytes:
                        raise LaMetricPrivateApiError(
                            f"GET {url}: larger than {max_bytes} bytes"
                        )
                return bytes(body)
        except TimeoutError as error:
            raise LaMetricPrivateApiConnectionError(f"Timeout loading {url}") from error
        except aiohttp.ClientError as error:
            raise LaMetricPrivateApiConnectionError(
                f"Error loading {url}: {error}"
            ) from error

    async def get_info(self) -> dict[str, Any]:
        """Device information (model, features, versions)."""
        data = await self._request("GET", "/api/v1/info")
        return data if isinstance(data, dict) else {}

    async def get_display(self) -> dict[str, Any]:
        """Display settings, including the text animation ("text")."""
        data = await self._request("GET", "/api/v1/display")
        return data if isinstance(data, dict) else {}

    async def get_text_animations(self) -> list[dict[str, Any]]:
        """Text animations the SKY offers ("Scroll", "Typewriter", ...)."""
        data = await self._request("GET", "/api/v1/display/text/list")
        return (
            [t for t in data if isinstance(t, dict)] if isinstance(data, list) else []
        )

    async def set_text_animation(
        self, scroll_type: str, scroll_speed: float | None = None
    ) -> None:
        """Choose the text animation (and its speed, 0-1, where supported)."""
        body: dict[str, Any] = {"scroll_type": scroll_type}
        if scroll_speed is not None:
            body["scroll_speed"] = scroll_speed
        await self._request("PUT", "/api/v1/display/text", json=body)

    async def get_screensaver(self) -> dict[str, Any]:
        """Sleep mode (screensaver): enabled, modes, times."""
        data = await self._request("GET", "/api/v1/screensaver")
        return data if isinstance(data, dict) else {}

    async def set_screensaver(self, config: dict[str, Any]) -> None:
        """Write the whole sleep mode object (as the SKY's page does)."""
        await self._request("PUT", "/api/v1/screensaver", json=config)

    async def get_status(self) -> dict[str, Any]:
        """Device status: sharing, shape recognition, mode, name."""
        data = await self._request("GET", "/api/v1/status")
        return data if isinstance(data, dict) else {}

    async def set_device_shared(self, shared: bool) -> None:
        """Device sharing as in the LaMetric app: shared (public) or private."""
        await self._request(
            "PUT",
            "/api/v1/security",
            json={"access": "public" if shared else "private"},
        )

    async def get_device_settings(self) -> list[dict[str, Any]]:
        """The device's settings page: what it offers, in sections.

        ``GET /api/v1/device/settings`` describes the page the LaMetric app
        and the web portal show; each option names the control ("class")
        and its title. Returned flat: ``{"class", "title", "id", "section"}``.
        """
        data = await self._request("GET", "/api/v1/device/settings")
        sections = data.get("settings_descriptor") if isinstance(data, dict) else None
        pages: list[dict[str, Any]] = []
        for section in sections if isinstance(sections, list) else []:
            if not isinstance(section, dict):
                continue
            for option in section.get("options") or []:
                if isinstance(option, dict) and option.get("class"):
                    pages.append(
                        {
                            "class": str(option["class"]),
                            "title": str(option.get("title") or option["class"]),
                            "id": option.get("id"),
                            "section": section.get("title"),
                        }
                    )
        return pages

    async def _get_dict(self, path: str) -> dict[str, Any]:
        data = await self._request("GET", path)
        return data if isinstance(data, dict) else {}

    async def get_privacy(self) -> dict[str, Any]:
        """Analytics and crash report sharing."""
        return await self._get_dict("/api/v1/privacy")

    async def set_privacy(self, values: dict[str, Any]) -> None:
        """Change analytics / crash report sharing."""
        await self._request("PUT", "/api/v1/privacy", json=values)

    async def get_autoupdate(self) -> dict[str, Any]:
        """Automatic software updates (``auto_update``: enabled, time)."""
        return await self._get_dict("/api/v1/autoupdate")

    async def set_autoupdate(self, enabled: bool) -> None:
        """Switch automatic software updates on or off."""
        await self._request("PUT", "/api/v1/autoupdate", json={"enabled": enabled})

    async def get_clock(self) -> dict[str, Any]:
        """Time settings: timezone and time servers."""
        return await self._get_dict("/api/v1/clock")

    async def set_clock(self, values: dict[str, Any]) -> None:
        """Change the timezone or the time servers."""
        await self._request("PUT", "/api/v1/clock", json=values)

    async def get_locale(self) -> dict[str, Any]:
        """Language and region (``locale``, e.g. "en_DE")."""
        return await self._get_dict("/api/v1/i18n/locale")

    async def set_locale(self, locale: str) -> None:
        """Change language and region."""
        await self._request("PUT", "/api/v1/i18n/locale", json={"locale": locale})

    async def get_supported_locales(self, kind: str) -> list[str]:
        """Languages or regions the device supports (``kind``)."""
        data = await self._get_dict(f"/api/v1/i18n/locales/{kind}")
        supported = data.get("supported")
        return [str(c) for c in supported] if isinstance(supported, list) else []

    async def get_layout(self) -> dict[str, Any]:
        """Return the panel layout (shape, areas, sizes)."""
        data = await self._request("GET", "/api/v1/layout")
        return data if isinstance(data, dict) else {}

    async def get_layout_panels(self) -> list[dict[str, Any]]:
        """Return the panels (uuid, address, type)."""
        data = await self._request("GET", "/api/v1/layout/panels")
        return data if isinstance(data, list) else []

    async def get_panel_masks(self) -> list[dict[str, Any]]:
        """Return the available surface styles (masks)."""
        data = await self._request("GET", "/api/v1/resources/panel-masks")
        return data if isinstance(data, list) else []
