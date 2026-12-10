"""Options flow: the SKY effects that get their own settings device."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Mapping
from typing import Any

import probatio as vol
from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigFlowResult, OptionsFlow
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
from lametric import App, DeviceModels

from .const import (
    CONF_ALL_EFFECTS,
    CONF_DIVOOM_GALLERY,
    CONF_EFFECT_WIDGETS,
    CONF_ICON_LIBRARY,
    CONF_PORTAL_KEY,
    CONF_PORTAL_PASSWORD,
    CONF_SETTINGS_SOURCE,
    LOGGER,
)
from .private_api import LaMetricPrivateApi, LaMetricPrivateApiError

PORTAL_LOGIN = "portal_login"
PORTAL_LOGOUT = "portal_logout"
LOGIN_NOTIFICATION = "lametric_local_extended_portal_login"
LOGIN_POLL = 2  # seconds between checks, as the web portal does

# Apps that never get a settings device (no usable settings on the SKY).
EXCLUDED_PACKAGES = frozenset({"com.lametric.custommessage"})


def effect_choices(apps: Mapping[str, App]) -> dict[str, str]:
    """Return ``{"package|widget": label}`` for every installed app widget.

    Clones of the same app are numbered "My Season", "My Season 2", ... The
    numbering must not depend on the display order (which can be changed),
    so the preinstalled instance ("<n>_<package>") comes first and clones
    follow by widget id.
    """
    entries: list[tuple[bool, str, str, str]] = []
    for app in apps.values():
        if app.id in EXCLUDED_PACKAGES:
            continue
        for widget_id in app.widgets:
            preinstalled = widget_id.endswith(f"_{app.id}")
            entries.append((not preinstalled, app.title or app.id, app.id, widget_id))

    entries.sort(key=lambda e: (e[1].lower(), e[0], e[3]))
    seen: dict[str, int] = {}
    choices: dict[str, str] = {}
    for _clone, title, package, widget_id in entries:
        seen[title] = seen.get(title, 0) + 1
        label = title if seen[title] == 1 else f"{title} {seen[title]}"
        choices[f"{package}|{widget_id}"] = label
    return choices


def chosen_effects(user_input: Mapping[str, Any], choices: list[str]) -> list[str]:
    """The chosen apps / effects: all of them with "Choose all"."""
    if user_input.get(CONF_ALL_EFFECTS):
        return list(choices)
    return list(user_input.get(CONF_EFFECT_WIDGETS) or [])


class LaMetricOptionsFlowHandler(OptionsFlow):
    """Choose the SKY effects; log in like the SKY's web portal."""

    def __init__(self) -> None:
        """Nothing chosen yet."""
        self._options: dict[str, Any] = {}
        self._api: LaMetricPrivateApi | None = None
        self._challenge: dict[str, Any] = {}
        self._login_task: asyncio.Task[tuple[str, str]] | None = None
        self._login_error = ""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick the effects (SKY only)."""
        coordinator = self.config_entry.runtime_data
        if coordinator.data.model != DeviceModels.SKY:
            return self.async_abort(reason="not_sky")

        if user_input is not None:
            options = {
                key: value
                for key, value in self.config_entry.options.items()
                if key != CONF_SETTINGS_SOURCE  # option of earlier test builds
            }
            self._options = {
                **options,
                CONF_EFFECT_WIDGETS: chosen_effects(
                    user_input, list(effect_choices(coordinator.apps))
                ),
                CONF_ICON_LIBRARY: bool(user_input.get(CONF_ICON_LIBRARY)),
                CONF_DIVOOM_GALLERY: bool(user_input.get(CONF_DIVOOM_GALLERY)),
            }
            if user_input.get(PORTAL_LOGOUT):
                self.hass.config_entries.async_update_entry(
                    self.config_entry,
                    data={
                        key: value
                        for key, value in self.config_entry.data.items()
                        if key not in (CONF_PORTAL_KEY, CONF_PORTAL_PASSWORD)
                    },
                )
                return self.async_create_entry(data=self._options)
            if user_input.get(PORTAL_LOGIN):
                return await self.async_step_login()
            return self.async_create_entry(data=self._options)

        choices = effect_choices(coordinator.apps)
        current = [
            v
            for v in self.config_entry.options.get(CONF_EFFECT_WIDGETS, [])
            if v in choices
        ]
        logged_in = bool(self.config_entry.data.get(CONF_PORTAL_KEY))
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_ALL_EFFECTS, default=False): bool,
                    vol.Optional(CONF_EFFECT_WIDGETS, default=current): SelectSelector(
                        SelectSelectorConfig(
                            options=[
                                SelectOptionDict(value=k, label=v)
                                for k, v in sorted(
                                    choices.items(), key=lambda kv: kv[1].lower()
                                )
                            ],
                            multiple=True,
                            mode=SelectSelectorMode.LIST,
                        )
                    ),
                    vol.Optional(
                        CONF_ICON_LIBRARY,
                        default=bool(self.config_entry.options.get(CONF_ICON_LIBRARY)),
                    ): bool,
                    vol.Optional(
                        CONF_DIVOOM_GALLERY,
                        default=bool(
                            self.config_entry.options.get(CONF_DIVOOM_GALLERY)
                        ),
                    ): bool,
                    # logged in: log out (back to the device API key);
                    # otherwise: log in like the web portal
                    vol.Optional(
                        PORTAL_LOGOUT if logged_in else PORTAL_LOGIN, default=False
                    ): bool,
                }
            ),
            description_placeholders={
                "login": "web portal login" if logged_in else "device API key"
            },
        )

    # Login like the SKY's web portal ------------------------------------------

    async def async_step_login(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask the SKY for a login; it asks for a button press (or password)."""
        if self._login_task is None:
            coordinator = self.config_entry.runtime_data
            self._api = LaMetricPrivateApi(
                coordinator.device.host, async_get_clientsession(self.hass)
            )
            try:
                self._challenge = await self._api.request_login()
            except LaMetricPrivateApiError as error:
                LOGGER.warning("The SKY did not start a login: %s", error)
                return self.async_abort(
                    reason="login_failed",
                    description_placeholders={"error": str(error)},
                )
            if self._challenge.get("type") == "password":
                return await self.async_step_login_password()
            self._login_task = self.hass.async_create_task(self._async_wait())
        if not self._login_task.done():
            return self.async_show_progress(
                step_id="login",
                progress_action="press_button",
                progress_task=self._login_task,
                description_placeholders={
                    "seconds": str(int(self._challenge.get("duration") or 60))
                },
            )
        if self._login_task.exception() is not None:
            self._login_error = str(self._login_task.exception())
            return self.async_show_progress_done(next_step_id="login_failed")
        return self.async_show_progress_done(next_step_id="login_done")

    async def async_step_login_password(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """The SKY has a device password: it replaces the button press."""
        assert self._api is not None
        if user_input is not None:
            try:
                await self._api.answer_login(
                    str(self._challenge["uuid"]), {"password": user_input["password"]}
                )
            except LaMetricPrivateApiError as error:
                LOGGER.warning("The SKY refused the password: %s", error)
                return self.async_abort(
                    reason="login_failed",
                    description_placeholders={"error": str(error)},
                )
            self._login_task = self.hass.async_create_task(self._async_wait())
            return await self.async_step_login()
        return self.async_show_form(
            step_id="login_password",
            data_schema=vol.Schema({vol.Required("password"): str}),
        )

    async def _async_wait(self) -> tuple[str, str]:
        """Wait for the button press, then take the login."""
        assert self._api is not None
        uuid = str(self._challenge["uuid"])
        deadline = time.monotonic() + float(self._challenge.get("duration") or 60) + 5
        while time.monotonic() < deadline:
            await asyncio.sleep(LOGIN_POLL)
            state = await self._api.login_state(uuid)
            if state == "resolved":
                return await self._api.finish_login(uuid)
            if state in ("canceled", "expired"):
                raise LaMetricPrivateApiError(f"login {state}")
        raise LaMetricPrivateApiError("no button was pressed in time")

    async def async_step_login_done(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Keep the login; the integration restarts with it."""
        assert self._login_task is not None
        key, password = self._login_task.result()
        persistent_notification.async_dismiss(self.hass, LOGIN_NOTIFICATION)
        self.hass.config_entries.async_update_entry(
            self.config_entry,
            data={
                **self.config_entry.data,
                CONF_PORTAL_KEY: key,
                CONF_PORTAL_PASSWORD: password,
            },
        )
        return self.async_create_entry(data=self._options)

    async def async_step_login_failed(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """No login (no button pressed, cancelled on the SKY, ...)."""
        LOGGER.warning("Login like the web portal failed: %s", self._login_error)
        return self.async_abort(
            reason="login_failed",
            description_placeholders={"error": self._login_error},
        )
