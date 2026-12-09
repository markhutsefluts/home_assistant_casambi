"""The casambi integration."""

import asyncio
import logging
import sys
from dataclasses import dataclass

import aiocasambi
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_API_KEY, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from . import redact
from .casambi.CasambiController import CasambiController
from .const import (
    CONF_NETWORK_PASSWORD,
    CONF_USER_PASSWORD,
    DOMAIN,
    MAX_START_UP_TIME,
)
from .utils import async_create_controller, async_create_coordinator

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
_LOGGER = logging.getLogger(__name__)
PLATFORMS: list[Platform] = [Platform.LIGHT, Platform.BINARY_SENSOR]

redact.install(aiocasambi, sys.modules[__name__])


@dataclass
class CasambiData:
    """What one config entry keeps while it is loaded."""

    controller: CasambiController
    coordinator: DataUpdateCoordinator


type CasambiConfigEntry = ConfigEntry[CasambiData]


async def async_setup_entry(
    hass: HomeAssistant, config_entry: CasambiConfigEntry
) -> bool:
    """Set up platform from a ConfigEntry."""
    config = dict(config_entry.data)
    redact.REDACT_FILTER.add_secrets(
        config.get(CONF_API_KEY),
        config.get(CONF_USER_PASSWORD),
        config.get(CONF_NETWORK_PASSWORD),
    )

    try:
        async with asyncio.timeout(MAX_START_UP_TIME):
            controller = await async_create_controller(hass, config)
    except TimeoutError as err:
        raise ConfigEntryNotReady("Timed out connecting to Casambi") from err

    # Stop the websockets when the entry is unloaded, also if a later step fails
    config_entry.async_on_unload(controller.async_stop)

    @callback
    def _start_reauth() -> None:
        """Ask for the passwords again when Casambi refuses them later on."""
        config_entry.async_start_reauth(hass)

    controller.on_auth_failed = _start_reauth

    coordinator = await async_create_coordinator(hass, config_entry, config, controller)
    config_entry.runtime_data = CasambiData(controller, coordinator)

    # Reload the entry when its options change. Home Assistant removes the
    # listener when the entry is unloaded or its setup fails.
    config_entry.async_on_unload(
        config_entry.add_update_listener(options_update_listener)
    )

    await hass.config_entries.async_forward_entry_setups(config_entry, PLATFORMS)

    return True


async def options_update_listener(hass: HomeAssistant, config_entry: ConfigEntry):
    """
    Handle options update.
    """
    await hass.config_entries.async_reload(config_entry.entry_id)


async def async_unload_entry(
    hass: HomeAssistant, config_entry: CasambiConfigEntry
) -> bool:
    """
    Unload a config entry. The controller is stopped by the unload callback.
    """
    return await hass.config_entries.async_unload_platforms(config_entry, PLATFORMS)
