"""Repairs: choose the SKY's effects (none chosen yet)."""

from __future__ import annotations

from typing import Any

try:
    import probatio as vol
except ImportError:  # Home Assistant before 2026.11
    import voluptuous as vol
from homeassistant.components.repairs import RepairsFlow
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .const import CONF_EFFECT_WIDGETS
from .options_flow import effect_choices


class ChooseEffectsFlow(RepairsFlow):
    """The same choice as in Configure, from the repair."""

    def __init__(self, entry_id: str) -> None:
        """For the SKY of this config entry."""
        self._entry_id = entry_id

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Pick the effects; the integration reloads with them."""
        entry = self.hass.config_entries.async_get_entry(self._entry_id)
        result: FlowResult
        if entry is None:
            result = self.async_abort(reason="entry_gone")
            return result
        if user_input is not None:
            self.hass.config_entries.async_update_entry(
                entry,
                options={
                    **entry.options,
                    CONF_EFFECT_WIDGETS: list(
                        user_input.get(CONF_EFFECT_WIDGETS) or []
                    ),
                },
            )
            result = self.async_create_entry(data={})
            return result
        coordinator = getattr(entry, "runtime_data", None)
        choices = effect_choices(getattr(coordinator, "apps", None) or {})
        result = self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_EFFECT_WIDGETS, default=[]): SelectSelector(
                        SelectSelectorConfig(
                            options=[
                                SelectOptionDict(value=key, label=label)
                                for key, label in sorted(
                                    choices.items(), key=lambda item: item[1].lower()
                                )
                            ],
                            multiple=True,
                            mode=SelectSelectorMode.LIST,
                        )
                    )
                }
            ),
            description_placeholders={"name": entry.title},
        )
        return result


async def async_create_fix_flow(
    hass: HomeAssistant, issue_id: str, data: dict[str, Any] | None
) -> RepairsFlow:
    """The fix for "no effects chosen"."""
    return ChooseEffectsFlow(str((data or {}).get("entry_id", "")))
