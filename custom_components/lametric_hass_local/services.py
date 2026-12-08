"""Service definitions for interacting with LaMetric devices."""

from __future__ import annotations

try:
    import probatio as vol
except ImportError:  # Home Assistant before 2026.11
    import voluptuous as vol
from homeassistant.const import CONF_DEVICE_ID, CONF_ICON
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.util.enum import try_parse_enum
from lametric import (
    AlarmSound,
    BuiltinSound,
    GoalFrame,
    IconType,
    Notification,
    NotificationData,
    NotificationPriority,
    NotificationSound,
    SimpleFrame,
    SpikeChartFrame,
)

from .const import (
    CONF_CYCLES,
    CONF_DATA,
    CONF_ICON_LIBRARY,
    CONF_ICON_TYPE,
    CONF_MESSAGE,
    CONF_PRIORITY,
    CONF_SOUND,
    DOMAIN,
    SERVICE_SHOW_CHART,
    SERVICE_SHOW_MESSAGE,
)
from .coordinator import LaMetricCoordinator
from .helpers import async_get_coordinator_by_device_id, async_handle_lametric_call
from .icon_library import icon_library

SERVICE_FIND_ICONS = "find_icons"


def icon_library_allowed(hass: HomeAssistant) -> bool:
    """Whether a LaMetric entry has the icon library switched on."""
    return any(
        entry.options.get(CONF_ICON_LIBRARY)
        for entry in hass.config_entries.async_entries(DOMAIN)
    )


SERVICE_BASE_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_DEVICE_ID): cv.string,
        vol.Optional(CONF_CYCLES, default=1): cv.positive_int,
        vol.Optional(CONF_ICON_TYPE, default=IconType.NONE): vol.Coerce(IconType),
        vol.Optional(CONF_PRIORITY, default=NotificationPriority.INFO): vol.Coerce(
            NotificationPriority
        ),
        vol.Optional(CONF_SOUND): vol.Any(
            vol.Coerce(AlarmSound), vol.Coerce(NotificationSound)
        ),
    }
)

SERVICE_SHOW_MESSAGE_SCHEMA = SERVICE_BASE_SCHEMA.extend(
    {
        vol.Required(CONF_MESSAGE): cv.string,
        vol.Optional(CONF_ICON): cv.string,
    }
)

SERVICE_SHOW_CHART_SCHEMA = SERVICE_BASE_SCHEMA.extend(
    {
        vol.Required(CONF_DATA): vol.All(cv.ensure_list, [vol.Coerce(int)]),
    }
)


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register all LaMetric services with Home Assistant."""

    async def _async_service_chart(call: ServiceCall) -> None:
        """Handle the show_chart service call."""
        coordinator = async_get_coordinator_by_device_id(
            hass, call.data[CONF_DEVICE_ID]
        )

        await async_send_notification(
            coordinator,
            call,
            [SpikeChartFrame(chart_data=call.data[CONF_DATA])],
        )

    async def _async_service_message(call: ServiceCall) -> None:
        """Handle the show_message service call."""
        coordinator = async_get_coordinator_by_device_id(
            hass, call.data[CONF_DEVICE_ID]
        )

        await async_send_notification(
            coordinator,
            call,
            [
                SimpleFrame(
                    icon=call.data.get(CONF_ICON),
                    text=call.data[CONF_MESSAGE],
                )
            ],
        )

    async def _async_service_find_icons(call: ServiceCall) -> ServiceResponse:
        """Search the LaMetric icon gallery (icon library switched on)."""
        if not icon_library_allowed(hass):
            raise ServiceValidationError(
                "Switch on 'Search the LaMetric icon gallery' under Configure first"
            )
        library = icon_library(hass)
        await library.async_ensure_loaded()
        if not library.ready:
            raise ServiceValidationError(
                f"The icon gallery is not available: {library.error or 'not loaded'}"
            )
        matches = await library.async_search(call.data["query"])
        return {
            "matches": len(matches),
            "icons": [
                {"id": i.id, "title": i.title, "label": i.label, "url": i.url}
                for i in matches[: call.data["limit"]]
            ],
        }

    hass.services.async_register(
        DOMAIN,
        SERVICE_FIND_ICONS,
        _async_service_find_icons,
        schema=vol.Schema(
            {
                vol.Required("query"): cv.string,
                vol.Optional("limit", default=24): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=200)
                ),
            }
        ),
        supports_response=SupportsResponse.ONLY,
    )

    hass.services.async_register(
        DOMAIN,
        SERVICE_SHOW_CHART,
        _async_service_chart,
        schema=SERVICE_SHOW_CHART_SCHEMA,
    )

    hass.services.async_register(
        DOMAIN,
        SERVICE_SHOW_MESSAGE,
        _async_service_message,
        schema=SERVICE_SHOW_MESSAGE_SCHEMA,
        description_placeholders={"icons_url": "https://developer.lametric.com/icons"},
    )


async def async_send_notification(
    coordinator: LaMetricCoordinator,
    call: ServiceCall,
    frames: list[SpikeChartFrame | GoalFrame | SimpleFrame],
) -> None:
    """Build and send a notification to a LaMetric device."""

    sound = None

    if CONF_SOUND in call.data:
        sound_id: AlarmSound | NotificationSound | None

        if (sound_id := try_parse_enum(AlarmSound, call.data[CONF_SOUND])) is None and (
            sound_id := try_parse_enum(NotificationSound, call.data[CONF_SOUND])
        ) is None:
            raise ServiceValidationError(
                f"Invalid sound '{call.data[CONF_SOUND]}'. "
                "Must be a valid AlarmSound or NotificationSound."
            )

        sound = BuiltinSound(category=None, id=sound_id)

    notification = Notification(
        icon_type=IconType(call.data[CONF_ICON_TYPE]),
        priority=NotificationPriority(
            call.data.get(CONF_PRIORITY, NotificationPriority.INFO)
        ),
        model=NotificationData(
            frames=frames,
            cycles=call.data[CONF_CYCLES],
            sound=sound,
        ),
    )

    host = getattr(getattr(coordinator, "device", None), "host", "unknown")
    await async_handle_lametric_call(
        coordinator.device.send_notification(notification=notification),
        host=host,
        connection_error_message=(
            "Failed to connect to LaMetric device at {host} while sending the "
            "notification service payload."
        ),
        api_error_message=(
            "API error while sending the notification service payload to "
            "LaMetric device at {host}."
        ),
    )
