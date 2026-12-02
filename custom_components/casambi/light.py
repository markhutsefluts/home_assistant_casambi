"""
Support for Casambi lights.
For more details about this component, please refer to the documentation at
https://home-assistant.io/components/@todo
"""

import logging

import voluptuous as vol
from homeassistant.components.light import ATTR_BRIGHTNESS

try:
    from homeassistant.components.light import ATTR_DISTRIBUTION
except ImportError:
    ATTR_DISTRIBUTION = "distribution"

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_platform

from .casambi.CasambiLightEntity import CasambiLightEntity
from .const import (
    CONF_CONTROLLER,
    CONF_COORDINATOR,
    DOMAIN,
    SERVICE_CASAMBI_LIGHT_TURN_ON,
)

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities,
):
    """
    Setup sensors from a config entry created in the integrations UI.
    """
    controller = hass.data[DOMAIN][CONF_CONTROLLER]
    coordinator = hass.data[DOMAIN][CONF_COORDINATOR]

    units = controller.aiocasambi_controller.get_units()
    for unit in units:
        if not unit.is_light():
            continue

        casambi_light = CasambiLightEntity(coordinator, unit, controller, hass)
        async_add_entities([casambi_light], True)

    # add entity service to turn on Casambi light
    platform = entity_platform.async_get_current_platform()
    platform.async_register_entity_service(
        SERVICE_CASAMBI_LIGHT_TURN_ON,
        {
            vol.Required(ATTR_BRIGHTNESS): vol.All(
                vol.Coerce(int), vol.Range(min=0, max=255)
            ),
            vol.Optional(ATTR_DISTRIBUTION): vol.All(
                vol.Coerce(int), vol.Range(min=0, max=255)
            ),
        },
        "async_handle_entity_service_light_turn_on",
    )

    return True
