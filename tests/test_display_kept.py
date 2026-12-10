"""Asking an app (Flags of the World) must not leave it on the screen."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from custom_components.lametric_local_extended.app_settings import (
    SkyAppSettingsCoordinator,
)


def test_the_effect_on_screen_comes_back() -> None:
    screen = {"ref": "com.lametric.clock|c1"}

    async def read() -> str:
        return screen["ref"]

    show = AsyncMock()
    owner = SimpleNamespace(read_visible=read, show_ref=show)

    async def run() -> None:
        with patch(
            "custom_components.lametric_local_extended.app_settings.asyncio.sleep",
            AsyncMock(),
        ):
            async with SkyAppSettingsCoordinator.display_kept(owner):  # type: ignore[arg-type]
                screen["ref"] = "com.lametric.effects.flags|f1"  # the app came up
            show.assert_awaited_once_with("com.lametric.clock|c1")
            show.reset_mock()
            async with SkyAppSettingsCoordinator.display_kept(owner):  # type: ignore[arg-type]
                pass  # nothing changed: nothing activated
            show.assert_not_awaited()

    asyncio.run(run())


def test_reading_errors_are_ignored() -> None:
    async def fail() -> str:
        raise TimeoutError

    owner = SimpleNamespace(read_visible=fail, show_ref=AsyncMock())

    async def run() -> None:
        async with SkyAppSettingsCoordinator.display_kept(owner):  # type: ignore[arg-type]
            pass

    asyncio.run(run())
    owner.show_ref.assert_not_awaited()


def test_an_app_is_asked_once() -> None:
    """Answers of app actions are kept: asking again would show the app."""
    api = SimpleNamespace(invoke_action=AsyncMock(return_value={"data": [1]}))
    owner = SimpleNamespace(
        api=api,
        action_answers={},
        read_visible=None,
        show_ref=None,
        _async_save_store=AsyncMock(),
    )
    owner.display_kept = lambda: SkyAppSettingsCoordinator.display_kept(owner)  # type: ignore[arg-type]

    async def run() -> None:
        for _ in range(3):
            answer = await SkyAppSettingsCoordinator._async_action(  # type: ignore[arg-type]
                owner, "com.lametric.effects.flags", "f1", "settings.flags"
            )
            assert answer == {"data": [1]}

    asyncio.run(run())
    api.invoke_action.assert_awaited_once()
    assert "com.lametric.effects.flags|settings.flags" in owner.action_answers
