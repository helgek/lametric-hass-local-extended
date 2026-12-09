"""Service definitions for interacting with LaMetric devices."""

from __future__ import annotations

import json
from collections.abc import Callable, Coroutine, Mapping
from hashlib import sha256
from typing import TYPE_CHECKING, Any

import probatio as vol
from homeassistant.auth.permissions.const import POLICY_CONTROL
from homeassistant.const import CONF_DEVICE_ID, CONF_ICON
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import (
    ServiceValidationError,
    Unauthorized,
    UnknownUser,
)
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service import async_set_service_schema
from homeassistant.util import slugify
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
from lametric.device_apps import Parameter

from .const import (
    CONF_APP_PACKAGE,
    CONF_APP_WIDGET,
    CONF_CYCLES,
    CONF_DATA,
    CONF_ICON_LIBRARY,
    CONF_ICON_TYPE,
    CONF_MESSAGE,
    CONF_PRIORITY,
    CONF_SETTINGS_CHANGES,
    CONF_SOUND,
    DOMAIN,
    LOGGER,
    SERVICE_SHOW_CHART,
    SERVICE_SHOW_MESSAGE,
    SERVICE_UPDATE_WIDGET_SETTINGS,
)
from .coordinator import LaMetricCoordinator
from .divoom import CATEGORIES as DIVOOM_CATEGORIES
from .divoom import divoom_gallery
from .helpers import async_get_coordinator_by_device_id, async_handle_lametric_call
from .icon_library import icon_library

SERVICE_FIND_ICONS = "find_icons"
SERVICE_FIND_DIVOOM_ART = "find_divoom_art"


def icon_library_allowed(hass: HomeAssistant) -> bool:
    """Whether a LaMetric entry has the icon library switched on."""
    return any(
        entry.options.get(CONF_ICON_LIBRARY)
        for entry in hass.config_entries.async_entries(DOMAIN)
    )


if TYPE_CHECKING:
    from .scene import LaMetricSceneEntity

ATTR_ACTION_PARAMETERS = "action_parameters"
ATTR_ACTION_VISIBLE = "visible"

_PARAMETER_VALIDATORS: dict[str, Any] = {
    "bool": vol.Boolean(),
    "int": vol.Coerce(int),
    "string": vol.Coerce(str),
}
_PARAMETER_SELECTORS: dict[str, dict[str, Any]] = {
    "bool": {"boolean": {}},
    "int": {"number": {"mode": "box", "step": 1}},
    "string": {"text": {}},
}


def _build_action_schema(parameters: dict[str, Parameter]) -> vol.Schema:
    """Validate parameters against the current published action definition."""
    schema: dict[Any, Any] = {}
    for name, parameter in parameters.items():
        if parameter.data_type not in _PARAMETER_VALIDATORS:
            raise ValueError(
                f"Unsupported type '{parameter.data_type}' for parameter '{name}'"
            )
        marker = vol.Required(name) if parameter.required else vol.Optional(name)
        schema[marker] = _PARAMETER_VALIDATORS[parameter.data_type]
    return vol.Schema(schema)


def widget_action_service_id(
    serial_number: str, app_id: str, widget_id: str, action_id: str
) -> str:
    """Identify an action independently of entity IDs and display names."""
    identity = json.dumps([serial_number, app_id, widget_id, action_id])
    digest = sha256(identity.encode()).hexdigest()[:16]
    return f"widget_action_{slugify(action_id)}_{digest}"


class WidgetActionServices:
    """Own the dynamic services of one loaded widget scene."""

    def __init__(
        self,
        entity: LaMetricSceneEntity,
        translations: Mapping[str, str],
    ) -> None:
        """Bind services to one scene and localized shared field labels."""
        self.entity = entity
        self.translations = translations
        self._snapshot: tuple[object, ...] | None = None
        self._registered: set[str] = set()

    def _text(self, key: str) -> str:
        """Read a shared service translation loaded at entity setup."""
        return self.translations[f"component.{DOMAIN}.services.widget_action.{key}"]

    @callback
    def async_sync(self) -> None:
        """Update services only when widget metadata changes."""
        entity = self.entity
        app = entity._app
        actions = (app.actions or {}) if app and entity._widget is not None else {}
        snapshot = (
            entity.coordinator.data.name,
            entity.name,
            tuple(
                (
                    action_id,
                    tuple(
                        (name, p.data_type, p.name, p.required, p.format)
                        for name, p in parameters.items()
                    ),
                )
                for action_id, parameters in actions.items()
            ),
        )
        if snapshot == self._snapshot:
            return
        self._snapshot = snapshot
        self.async_remove()
        if app is None:
            return

        for action_id, parameters in actions.items():
            try:
                parameter_schema = _build_action_schema(parameters)
            except ValueError as error:
                LOGGER.warning(
                    "Not registering widget action %s for %s: %s",
                    action_id,
                    entity.entity_id,
                    error,
                )
                continue

            service_id = widget_action_service_id(
                entity.coordinator.data.serial_number,
                app.id,
                entity._widget_id,
                action_id,
            )
            fields: dict[str, Any] = {
                ATTR_ACTION_VISIBLE: {
                    "name": self._text("fields.visible.name"),
                    "description": self._text("fields.visible.description"),
                    "default": True,
                    "selector": {"boolean": {}},
                }
            }
            schema: dict[Any, Any] = {
                vol.Optional(ATTR_ACTION_VISIBLE, default=True): bool,
            }
            if parameters:
                required = any(p.required for p in parameters.values())
                marker = (
                    vol.Required(ATTR_ACTION_PARAMETERS)
                    if required
                    else vol.Optional(ATTR_ACTION_PARAMETERS)
                )
                schema[marker] = parameter_schema
                fields[ATTR_ACTION_PARAMETERS] = {
                    "name": self._text("fields.action_parameters.name"),
                    "description": self._text("fields.action_parameters.description"),
                    "required": required,
                    "selector": {
                        "object": {
                            "fields": {
                                name: {
                                    "label": parameter.name,
                                    "required": parameter.required,
                                    "selector": _PARAMETER_SELECTORS[
                                        parameter.data_type
                                    ],
                                }
                                for name, parameter in parameters.items()
                            }
                        }
                    },
                }

            description = {
                "name": (
                    f"{entity.coordinator.data.name} / {entity.name} "
                    f"({entity._widget_id}) / {action_id}"
                ),
                "description": self._text("description"),
                "fields": fields,
            }
            entity.hass.services.async_register(
                DOMAIN,
                service_id,
                self._handler(action_id),
                schema=vol.Schema(schema),
            )
            self._registered.add(service_id)
            async_set_service_schema(
                entity.hass,
                DOMAIN,
                service_id,
                description,
            )

    def _handler(
        self, action_id: str
    ) -> Callable[[ServiceCall], Coroutine[Any, Any, None]]:
        """Create a handler with a fixed action, preserving HA permissions."""

        async def handle(call: ServiceCall) -> None:
            entity = self.entity
            if call.context.user_id:
                user = await entity.hass.auth.async_get_user(call.context.user_id)
                if user is None:
                    raise UnknownUser(context=call.context)
                if not user.is_admin and not user.permissions.check_entity(
                    entity.entity_id, POLICY_CONTROL
                ):
                    raise Unauthorized(
                        context=call.context,
                        entity_id=entity.entity_id,
                        permission=POLICY_CONTROL,
                    )
            if not entity.available:
                raise ServiceValidationError(
                    f"LaMetric scene '{entity.entity_id}' is unavailable."
                )
            entity.async_set_context(call.context)
            await entity._async_activate_action(
                action_id=action_id,
                action_parameters=call.data.get(ATTR_ACTION_PARAMETERS),
                visible=call.data[ATTR_ACTION_VISIBLE],
            )

        return handle

    @callback
    def async_remove(self) -> None:
        """Remove only services owned by this scene."""
        for service_id in self._registered:
            self.entity.hass.services.async_remove(DOMAIN, service_id)
        self._registered.clear()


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

SERVICE_UPDATE_WIDGET_SETTINGS_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_DEVICE_ID): cv.string,
        vol.Required(CONF_APP_PACKAGE): cv.string,
        vol.Required(CONF_APP_WIDGET): cv.string,
        vol.Required(CONF_SETTINGS_CHANGES): dict,
    }
)


SERVICE_CHECK_API = "check_api"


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

    async def _async_service_update_widget_settings(call: ServiceCall) -> None:
        """Handle the update_widget_settings service call.

        Reaches the undocumented Private API (/api/v1) that exposes
        app/widget settings not covered by the documented device API, such as
        a custom indicator app's color scheme.
        """
        coordinator = async_get_coordinator_by_device_id(
            hass, call.data[CONF_DEVICE_ID]
        )
        app_settings = coordinator.app_settings
        ref = f"{call.data[CONF_APP_PACKAGE]}|{call.data[CONF_APP_WIDGET]}"
        if app_settings is not None and ref in app_settings.selected:
            # one of the chosen apps / effects: in order with its entities'
            # writes, written again when shown, entities updated at once
            await app_settings.async_set(ref, dict(call.data[CONF_SETTINGS_CHANGES]))
            return

        await async_handle_lametric_call(
            coordinator.private_device.update_widget_settings(
                package=call.data[CONF_APP_PACKAGE],
                widget=call.data[CONF_APP_WIDGET],
                changes=call.data[CONF_SETTINGS_CHANGES],
            ),
            host=coordinator.device.host,
            connection_error_message=(
                "Failed to connect to LaMetric device at {host} while updating "
                "widget settings."
            ),
            api_error_message=(
                "API error while updating widget settings on LaMetric device at {host}."
            ),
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

    hass.services.async_register(
        DOMAIN,
        SERVICE_UPDATE_WIDGET_SETTINGS,
        _async_service_update_widget_settings,
        schema=SERVICE_UPDATE_WIDGET_SETTINGS_SCHEMA,
    )

    async def _async_service_check_api(call: ServiceCall) -> ServiceResponse:
        """Run the API check of a SKY; the report also comes back as response."""
        from .api_check import async_check_api_report  # noqa: PLC0415

        coordinator = async_get_coordinator_by_device_id(
            hass, call.data[CONF_DEVICE_ID]
        )
        target, checks, text = await async_check_api_report(hass, coordinator)
        return {
            "file": str(target),
            "summary": {check.title: check.verdict for check in checks},
            "report": text,
        }

    hass.services.async_register(
        DOMAIN,
        SERVICE_CHECK_API,
        _async_service_check_api,
        schema=vol.Schema({vol.Required(CONF_DEVICE_ID): cv.string}),
        supports_response=SupportsResponse.OPTIONAL,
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

    async def _async_service_find_divoom_art(call: ServiceCall) -> ServiceResponse:
        """Search the Divoom gallery (no account needed)."""
        sizes = tuple(int(size) for size in call.data["sizes"])
        arts = await divoom_gallery(hass).async_find(
            query=call.data.get("query"),
            category=call.data.get("category"),
            sizes=sizes,
            animated=call.data.get("animated"),
            popular=call.data["popular"],
            limit=call.data["limit"],
        )
        return {"matches": len(arts), "artworks": [art.as_dict() for art in arts]}

    hass.services.async_register(
        DOMAIN,
        SERVICE_FIND_DIVOOM_ART,
        _async_service_find_divoom_art,
        schema=vol.Schema(
            {
                vol.Exclusive("query", "what"): cv.string,
                vol.Exclusive("category", "what"): vol.In(list(DIVOOM_CATEGORIES)),
                vol.Optional("sizes", default=["16", "32"]): vol.All(
                    cv.ensure_list, [vol.In(["16", "32"])], vol.Length(min=1)
                ),
                vol.Optional("animated"): cv.boolean,
                vol.Optional("popular", default=True): cv.boolean,
                vol.Optional("limit", default=30): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=100)
                ),
            }
        ),
        supports_response=SupportsResponse.ONLY,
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
