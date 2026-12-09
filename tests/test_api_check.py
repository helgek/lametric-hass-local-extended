"""API check: proof that the private endpoints lametric-py lacks work."""

from __future__ import annotations

import contextlib
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

from homeassistant.core import HomeAssistant

from custom_components.lametric_local_extended import api_check
from custom_components.lametric_local_extended.effect_metadata import KIND_FLAG_LIST


class _Api:
    def __init__(self) -> None:
        self.order = ["a", "b"]
        self.apps = {"com.lametric.clock": ["w1"], "com.flags": ["f1"]}

    async def get_app_order(self) -> list[str]:
        return list(self.order)

    async def put_app_order(self, order: list[str]) -> None:
        self.order = list(order)

    async def get_app(self, package: str) -> dict[str, Any]:
        return {
            "title": package,
            "widget_install_limit": 5,
            "widgets": [{"uuid": u, "settings": {"x": 1}} for u in self.apps[package]],
        }

    async def clone_widget(self, package: str, widget: str) -> None:
        self.apps[package].append("copy")

    async def delete_widget(self, package: str, widget: str) -> None:
        self.apps[package].remove(widget)

    async def invoke_action(self, package: str, widget: str, action: str) -> Any:
        return {"flags": [{"name": "Germany"}, {"name": "France"}]}

    async def get_info(self) -> dict[str, Any]:
        return {"os_version": "3.2.7", "serial_number": "SECRET", "mac": "aa:bb"}


class _Device:
    mode = "auto"

    @property
    async def state(self) -> Any:
        return SimpleNamespace(
            mode=SimpleNamespace(value=self.mode), wifi={"ssid": "home"}
        )

    async def _handle_api_request(self, uri: str, method: str, data: Any) -> None:
        self.mode = data["mode"]


async def test_api_check_report(hass: HomeAssistant, tmp_path: Path) -> None:
    """All four endpoints work, every change is undone, nothing private leaks."""
    api = _Api()
    flags = SimpleNamespace(fields=[SimpleNamespace(key="flags", kind=KIND_FLAG_LIST)])
    app_settings = SimpleNamespace(
        api=api,
        selected=["com.lametric.clock|w1", "com.flags|f1"],
        metadata_for=lambda ref: (
            flags if ref.startswith("com.flags") else SimpleNamespace(fields=[])
        ),
        flag_action=lambda package, key: "settings.flags",
        titles={},
        display_kept=contextlib.nullcontext,
    )
    device = _Device()
    parent = SimpleNamespace(
        app_settings=app_settings,
        device=device,
        data=SimpleNamespace(model="sky", os_version="3.2.7"),
    )
    hass.config.config_dir = str(tmp_path)
    with patch.object(api_check, "_MODE_PAUSE", 0):
        target, checks = await api_check.async_check_api(hass, parent)  # type: ignore[arg-type]

    assert [c.verdict for c in checks] == ["works"] * 4
    assert api.order == ["a", "b"]
    assert api.apps["com.lametric.clock"] == ["w1"]
    assert device.mode == "auto"
    report = target.read_text()
    assert "after deleting it: 1" in report
    assert "2 flags (Germany, France" in report
    assert "Mode was auto, then read as manual, then back to auto" in report
    assert "SECRET" not in report and "aa:bb" not in report and "home" not in report
    assert "'x': 1" not in report  # app settings stay out


async def test_api_check_marks_failures(hass: HomeAssistant, tmp_path: Path) -> None:
    """A refused endpoint is reported as failing, the others still run."""
    api = _Api()

    async def refused(*args: Any) -> None:
        raise api_check.LaMetricPrivateApiError("refused", 404)

    api.clone_widget = refused  # type: ignore[method-assign]
    app_settings = SimpleNamespace(
        api=api,
        selected=["com.lametric.clock|w1"],
        metadata_for=lambda ref: SimpleNamespace(fields=[]),
        flag_action=lambda package, key: "settings.flags",
        titles={},
    )
    parent = SimpleNamespace(
        app_settings=app_settings,
        device=_Device(),
        data=SimpleNamespace(model="sky", os_version="3.2.7"),
    )
    hass.config.config_dir = str(tmp_path)
    with patch.object(api_check, "_MODE_PAUSE", 0):
        _, checks = await api_check.async_check_api(hass, parent)  # type: ignore[arg-type]
    assert [c.verdict for c in checks] == ["works", "fails", "not checked", "works"]
