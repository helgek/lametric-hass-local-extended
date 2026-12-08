"""Repair flows for the LaMetric integration.

No apps / effects chosen on a SKY: the choice of Configure, right here.

Each fixable issue only asks the user to confirm, then hands off to the
config or options flow that actually resolves it - there is no duplicated
pairing/reauth/reconfigure logic here.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import probatio as vol
from homeassistant.components.repairs import FlowType, RepairsFlow, RepairsFlowResult
from homeassistant.config_entries import SOURCE_REAUTH, SOURCE_RECONFIGURE
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .const import (
    CONF_ALL_EFFECTS,
    CONF_EFFECT_WIDGETS,
    DOMAIN,
    ISSUE_HOST_UNREACHABLE,
    ISSUE_INVALID_API_KEY,
)
from .options_flow import chosen_effects, effect_choices


class _HandoffRepairFlow(RepairsFlow):
    """Confirm a fix, then redirect into the config/options flow that applies it."""

    _abort_reason: str

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> RepairsFlowResult:
        """Start the fix."""
        return await self.async_step_confirm()

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> RepairsFlowResult:
        """Ask the user to confirm, then redirect to the flow that fixes it."""
        if user_input is None:
            return self.async_show_form(step_id="confirm", data_schema=vol.Schema({}))

        flow_type, target = await self._async_start_target_flow()

        # The target flow may finish immediately (e.g. the device is not
        # reachable, or does not support the fix). Handing off to a finished
        # flow would raise UnknownFlow, so surface its abort reason instead.
        if target.get("type") == FlowResultType.ABORT:
            return self.async_abort(
                reason=str(target.get("reason") or "cannot_connect")
            )

        # Aborting keeps the issue until the reload after the target flow
        # succeeds removes it (coordinator success, or the pairing step).
        return self.async_abort(
            reason=self._abort_reason, next_flow=(flow_type, target["flow_id"])
        )

    @property
    def _entry_id(self) -> str:
        """Return the config entry ID the issue was raised for."""
        return str((self.data or {})["entry_id"])

    def _async_get_config_flow_in_progress(
        self, source: str
    ) -> Mapping[str, Any] | None:
        """Return an in-progress config flow for this entry and source, if any."""
        for progress in self.hass.config_entries.flow.async_progress_by_handler(
            DOMAIN, match_context={"source": source, "entry_id": self._entry_id}
        ):
            return progress

        return None

    async def _async_start_target_flow(self) -> tuple[FlowType, Mapping[str, Any]]:
        """Start the flow that resolves this issue and return its init result."""
        raise NotImplementedError


class InvalidApiKeyRepairFlow(_HandoffRepairFlow):
    """Hand off to the standard reauthentication flow."""

    _abort_reason = "reauth_started"

    async def _async_start_target_flow(self) -> tuple[FlowType, Mapping[str, Any]]:
        """Start (or reuse) the config flow's reauth step for the affected entry.

        Home Assistant may already have started a reauth flow itself when the
        coordinator raised ConfigEntryAuthFailed; reuse it instead of opening
        a duplicate flow for the same entry.
        """
        if (
            progress := self._async_get_config_flow_in_progress(SOURCE_REAUTH)
        ) is not None:
            return FlowType.CONFIG_FLOW, progress

        result = await self.hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_REAUTH, "entry_id": self._entry_id}
        )
        return FlowType.CONFIG_FLOW, result


class HostUnreachableRepairFlow(_HandoffRepairFlow):
    """Hand off to the reconfigure flow so the user can update the host."""

    _abort_reason = "reconfigure_started"

    async def _async_start_target_flow(self) -> tuple[FlowType, Mapping[str, Any]]:
        """Start (or reuse) the config flow's reconfigure step for the entry."""
        if (
            progress := self._async_get_config_flow_in_progress(SOURCE_RECONFIGURE)
        ) is not None:
            return FlowType.CONFIG_FLOW, progress

        result = await self.hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": self._entry_id}
        )
        return FlowType.CONFIG_FLOW, result


class ChooseEffectsFlow(RepairsFlow):
    """The same choice as in Configure, from the repair."""

    def __init__(self, entry_id: str) -> None:
        """For the SKY of this config entry."""
        self._entry_id = entry_id

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> RepairsFlowResult:
        """Pick the effects; the integration reloads with them."""
        entry = self.hass.config_entries.async_get_entry(self._entry_id)
        result: RepairsFlowResult
        if entry is None:
            result = self.async_abort(reason="entry_gone")
            return result
        if user_input is not None:
            runtime = getattr(entry, "runtime_data", None)
            available = effect_choices(getattr(runtime, "apps", None) or {})
            self.hass.config_entries.async_update_entry(
                entry,
                options={
                    **entry.options,
                    CONF_EFFECT_WIDGETS: chosen_effects(user_input, list(available)),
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
                    vol.Optional(CONF_ALL_EFFECTS, default=False): bool,
                    vol.Optional(CONF_ALL_EFFECTS, default=False): bool,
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
                    ),
                }
            ),
            description_placeholders={"name": entry.title},
        )
        return result


async def async_create_fix_flow(
    hass: HomeAssistant,
    issue_id: str,
    data: dict[str, str | int | float | None] | None,
) -> RepairsFlow:
    """Return the fix flow matching one of this integration's repair issues."""

    if issue_id.startswith(f"{ISSUE_INVALID_API_KEY}_"):
        return InvalidApiKeyRepairFlow()
    if issue_id.startswith(f"{ISSUE_HOST_UNREACHABLE}_"):
        return HostUnreachableRepairFlow()

    if issue_id.startswith("no_effects_"):
        return ChooseEffectsFlow(str((data or {}).get("entry_id", "")))

    raise ValueError(f"No fix flow registered for issue '{issue_id}'")
