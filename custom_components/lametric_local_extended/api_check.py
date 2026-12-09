"""Check the SKY's private API endpoints that are not in lametric-py yet.

Runs each endpoint once on the user's SKY and writes a Markdown report for an
issue: request, outcome and the proof that the SKY really did it. Every
change is undone right away:

- app / effect order: read, written back unchanged, read again;
- copy of an app / effect instance: copied, the new instance found, deleted;
- app action: the flag list of an app that offers flags, as its settings page
  asks for it;
- Device Mode (device API v2): switched to another mode and back.

The report holds no API key, Wi-Fi or network details.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from time import monotonic
from typing import TYPE_CHECKING, Any

from homeassistant.const import __version__ as ha_version
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.loader import async_get_integration
from homeassistant.util import dt as dt_util

from .app_settings import split_ref
from .effect_metadata import KIND_FLAG_LIST
from .private_api import LaMetricPrivateApiError
from .support_dump import DUMP_FOLDER

if TYPE_CHECKING:
    from .coordinator import LaMetricCoordinator

# device facts that may identify the network or the device: left out
_PRIVATE = re.compile(r"mac|ip|ssid|wifi|serial|address|host|token|key|id$", re.I)
_MODE_PAUSE = 3.0  # seconds the other Device Mode stays on


@dataclass
class Step:
    """One request and what came back."""

    request: str
    ok: bool
    took: float
    result: str


@dataclass
class Check:
    """One endpoint, checked with one or more requests."""

    title: str
    steps: list[Step] = field(default_factory=list)
    proof: str = ""
    skipped: str = ""

    @property
    def verdict(self) -> str:
        """Works / fails / not checked."""
        if self.skipped:
            return "not checked"
        return "works" if self.steps and all(s.ok for s in self.steps) else "fails"


async def _step(
    check: Check,
    request: str,
    call: Any,
    show: Callable[[Any], Any] | None = None,
) -> Any:
    """Run one request and note it; returns its answer (None on failure).

    ``show`` picks what the report shows of the answer (e.g. only the mode of
    the device state, which also holds Wi-Fi details).
    """
    started = monotonic()
    try:
        answer = await call
    except (LaMetricPrivateApiError, HomeAssistantError, OSError) as error:
        check.steps.append(Step(request, False, monotonic() - started, str(error)))
        return None
    except Exception as error:  # noqa: BLE001 - lametric-py errors vary
        check.steps.append(Step(request, False, monotonic() - started, repr(error)))
        return None
    shown = show(answer) if show is not None else answer
    check.steps.append(Step(request, True, monotonic() - started, _short(shown)))
    return answer


def _short(answer: Any, limit: int = 300) -> str:
    """The answer, shortened for the report."""
    if answer is None or answer == "":
        return "(empty answer, success)"
    text = repr(answer) if not isinstance(answer, str) else answer
    return text if len(text) <= limit else f"{text[:limit]}… ({len(text)} characters)"


def _mode_only(state: Any) -> dict[str, Any]:
    return {"mode": getattr(getattr(state, "mode", None), "value", None)}


def _instances_only(app: Any) -> dict[str, Any]:
    """Instance uuids of an app description (its settings stay out)."""
    return {"widgets": sorted(_uuids(app if isinstance(app, dict) else {}))}


def _uuids(app: dict[str, Any]) -> set[str]:
    return {
        str(w["uuid"])
        for w in app.get("widgets") or []
        if isinstance(w, dict) and w.get("uuid")
    }


async def _check_order(parent: LaMetricCoordinator) -> Check:
    check = Check("App / effect order: GET and POST /api/v1/apps/order")
    api = parent.app_settings.api  # type: ignore[union-attr]
    order = await _step(check, "GET /api/v1/apps/order", api.get_app_order())
    if not isinstance(order, list) or not order:
        check.proof = "No order to write back."
        return check
    await _step(
        check,
        f"POST /api/v1/apps/order (the same {len(order)} uuids)",
        api.put_app_order(order),
    )
    again = await _step(check, "GET /api/v1/apps/order", api.get_app_order())
    if again == order:
        check.proof = (
            f"Written back unchanged; read again: the same {len(order)} uuids."
        )
    else:
        check.steps.append(Step("compare", False, 0, "the order read again differs"))
    return check


async def _check_clone(parent: LaMetricCoordinator) -> Check:
    check = Check(
        "Copy an instance: GET /api/v1/apps/{package}/{widget}/clone "
        "(and DELETE the copy)"
    )
    app_settings = parent.app_settings
    assert app_settings is not None
    api = app_settings.api
    for ref in app_settings.selected:
        package, widget = split_ref(ref)
        try:
            app = await api.get_app(package)
        except LaMetricPrivateApiError:
            continue
        limit = app.get("widget_install_limit")
        if isinstance(limit, int) and len(_uuids(app)) >= limit:
            continue
        break
    else:
        check.skipped = "No chosen app / effect allows another copy."
        return check
    title = app.get("title") or package
    check.title += f" - {title} ({package})"
    before = _uuids(app)
    check.steps.append(
        Step(f"GET /api/v1/apps/{package}", True, 0, _short(_instances_only(app)))
    )
    await _step(
        check,
        f"GET /api/v1/apps/{package}/<widget>/clone",
        api.clone_widget(package, widget),
    )
    after_app = await _step(
        check, f"GET /api/v1/apps/{package}", api.get_app(package), _instances_only
    )
    new = sorted(_uuids(after_app or {}) - before)
    if not new:
        check.steps.append(Step("compare", False, 0, "no new instance found"))
        return check
    await _step(
        check,
        f"DELETE /api/v1/apps/{package}/<new widget>",
        api.delete_widget(package, new[0]),
    )
    final = await _step(
        check, f"GET /api/v1/apps/{package}", api.get_app(package), _instances_only
    )
    gone = new[0] not in _uuids(final or {})
    check.proof = (
        f"Instances before: {len(before)}, after the copy: {len(before) + 1} "
        f"(new uuid seen), after deleting it: {len(_uuids(final or {}))}"
        + ("" if gone else " - the copy is still there!")
    )
    if not gone:
        check.steps.append(Step("compare", False, 0, "the copy was not deleted"))
    return check


async def _check_action(parent: LaMetricCoordinator) -> Check:
    check = Check(
        "App action: PUT /api/v1/apps/{package}/{widget}/invoke_action?timeout=5000"
    )
    app_settings = parent.app_settings
    assert app_settings is not None
    for ref in app_settings.selected:
        meta = app_settings.metadata_for(ref)
        key = next(
            (f.key for f in (meta.fields if meta else []) if f.kind == KIND_FLAG_LIST),
            None,
        )
        if key is None:
            continue
        package, widget = split_ref(ref)
        action = app_settings.flag_action(package, key)
        check.title += f" - {app_settings.titles.get(package, package)} ({package})"
        async with app_settings.display_kept():
            answer = await _step(
                check,
                f'PUT …/invoke_action {{"action_id": "{action}", "params": null}}',
                app_settings.api.invoke_action(package, widget, action),
            )
        # the flags come under "data" ({"action_response": 0, "data": {...}})
        body = answer.get("data", answer) if isinstance(answer, dict) else None
        flags = body.get("flags") if isinstance(body, dict) else None
        if isinstance(flags, list):
            names = ", ".join(
                str(f.get("name")) for f in flags[:3] if isinstance(f, dict)
            )
            check.proof = f"The app answered with {len(flags)} flags ({names}, …)."
        elif answer is not None:
            check.proof = "The app answered (see the result above)."
        return check
    check.skipped = (
        "No chosen app / effect offers a flag list (choose Flags of the World "
        "under Configure to check this endpoint)."
    )
    return check


async def _check_mode(parent: LaMetricCoordinator) -> Check:
    check = Check('Device Mode (device API v2): PUT /api/v2/device {"mode": …}')
    device = parent.device
    state = await _step(check, "GET /api/v2/device", device.state, _mode_only)
    if state is None:
        return check
    mode = getattr(getattr(state, "mode", None), "value", None)
    if not mode:
        check.skipped = "The SKY reports no Device Mode."
        check.steps.clear()
        return check
    other = "manual" if mode != "manual" else "auto"

    def put(value: str) -> Any:
        return device._handle_api_request(  # noqa: SLF001 - no setter in lametric-py
            "/api/v2/device", "PUT", {"mode": value}
        )

    await _step(check, f'PUT /api/v2/device {{"mode": "{other}"}}', put(other))
    changed = await _step(check, "GET /api/v2/device", device.state, _mode_only)
    await asyncio.sleep(_MODE_PAUSE)
    await _step(check, f'PUT /api/v2/device {{"mode": "{mode}"}}', put(mode))
    back = await _step(check, "GET /api/v2/device", device.state, _mode_only)
    seen = getattr(getattr(changed, "mode", None), "value", None)
    restored = getattr(getattr(back, "mode", None), "value", None)
    check.proof = f"Mode was {mode}, then read as {seen}, then back to {restored}."
    if seen != other or restored != mode:
        check.steps.append(Step("compare", False, 0, "the mode did not follow"))
    return check


async def _facts(hass: HomeAssistant, parent: LaMetricCoordinator) -> list[str]:
    """Device, firmware and software versions (nothing that identifies it)."""
    state = parent.data
    lines = [
        f"- Model: {getattr(state, 'model', '?')}",
        f"- Firmware (device API): {getattr(state, 'os_version', '?')}",
    ]
    try:
        info = await parent.app_settings.api.get_info()  # type: ignore[union-attr]
    except LaMetricPrivateApiError as error:
        lines.append(f"- /api/v1/info: {error}")
    else:
        for key, value in sorted(info.items()):
            if isinstance(value, str | int | float | bool) and not _PRIVATE.search(key):
                lines.append(f"- /api/v1/info `{key}`: {value}")
    integration = await async_get_integration(hass, "lametric_local_extended")
    lines += [
        f"- Integration: {integration.version}",
        f"- Home Assistant: {ha_version}",
        f"- lametric-py: {_package_version('lametric-py')}",
    ]
    return lines


def _package_version(name: str) -> str:
    from importlib.metadata import PackageNotFoundError, version  # noqa: PLC0415

    try:
        return version(name)
    except PackageNotFoundError:
        return "?"


def _report(facts: list[str], checks: list[Check]) -> str:
    when = dt_util.now().strftime("%Y-%m-%d %H:%M %Z")
    out = [
        "# LaMetric SKY: private API check",
        "",
        f"Run on a real SKY on {when} with the device API key "
        "(cookie `authorization=<api key>:`). Every change was undone.",
        "",
        "## Device and software",
        "",
        *facts,
        "",
        "## Summary",
        "",
        "| Endpoint | Result |",
        "| --- | --- |",
        *(f"| {c.title} | {c.verdict} |" for c in checks),
    ]
    for check in checks:
        out += ["", f"## {check.title}", ""]
        if check.skipped:
            out.append(f"Not checked: {check.skipped}")
            continue
        out += ["| Request | OK | Time | Answer |", "| --- | --- | --- | --- |"]
        for step in check.steps:
            answer = step.result.replace("|", "\\|").replace("\n", " ")
            out.append(
                f"| `{step.request}` | {'yes' if step.ok else 'no'} | "
                f"{step.took:.2f} s | {answer} |"
            )
        if check.proof:
            out += ["", f"**Proof:** {check.proof}"]
    return "\n".join(out) + "\n"


async def async_check_api(
    hass: HomeAssistant, parent: LaMetricCoordinator
) -> tuple[Path, list[Check]]:
    """Run the checks and write the report; returns the file and the checks."""
    target, checks, _text = await async_check_api_report(hass, parent)
    return target, checks


async def async_check_api_report(
    hass: HomeAssistant, parent: LaMetricCoordinator
) -> tuple[Path, list[Check], str]:
    """Run the checks and write the report; returns file, checks and report."""
    if parent.app_settings is None:
        raise HomeAssistantError("The API check needs the SKY's app / effect settings")
    checks = [
        await _check_order(parent),
        await _check_clone(parent),
        await _check_action(parent),
        await _check_mode(parent),
    ]
    text = _report(await _facts(hass, parent), checks)
    stamp = dt_util.now().strftime("%Y%m%d_%H%M%S")
    target = Path(hass.config.path(DUMP_FOLDER)) / f"lametric_api_check_{stamp}.md"

    def write() -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    await hass.async_add_executor_job(write)
    return target, checks, text
