"""The casambi integration."""

import asyncio
import logging
import sys

import aiocasambi
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_API_KEY, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.issue_registry import IssueSeverity, async_create_issue

from . import redact
from .const import (
    CONF_CONTROLLER,
    CONF_COORDINATOR,
    CONF_NETWORK_PASSWORD,
    CONF_USER_PASSWORD,
    DOMAIN,
    MAX_START_UP_TIME,
)
from .utils import async_create_controller, async_create_coordinator

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
_LOGGER = logging.getLogger(__name__)
_PLATFORM_LIGHT: list[Platform] = [Platform.LIGHT]
_PLATFORM_BINARY_SENSOR: list[Platform] = [Platform.BINARY_SENSOR]

redact.install(aiocasambi, sys.modules[__name__])


async def async_setup_entry(hass: HomeAssistant, config_entry: ConfigEntry) -> bool:
    """Set up platform from a ConfigEntry."""
    hass.data.setdefault(DOMAIN, {})
    config = hass.data[DOMAIN][config_entry.entry_id] = dict(config_entry.data)
    redact.REDACT_FILTER.add_secrets(
        config.get(CONF_API_KEY),
        config.get(CONF_USER_PASSWORD),
        config.get(CONF_NETWORK_PASSWORD),
    )
    # Reload the entry when its options change. Home Assistant removes the
    # listener when the entry is unloaded or its setup fails.
    config_entry.async_on_unload(
        config_entry.add_update_listener(options_update_listener)
    )

    if CONF_CONTROLLER in hass.data[DOMAIN]:
        dbg_msg = "async_setup_platform CasambiController already created!"
        _LOGGER.debug(dbg_msg)

        async_create_issue(
            hass=hass,
            domain=DOMAIN,
            issue_id="restart_required_casambi",
            is_fixable=True,
            issue_domain=DOMAIN,
            severity=IssueSeverity.WARNING,
            translation_key="restart_required",
            translation_placeholders={},
        )
        return True

    controller = hass.data[DOMAIN][CONF_CONTROLLER] = None

    # controller = hass.data[DOMAIN][CONF_CONTROLLER] = await hass.async_add_executor_job(
    #    async_create_controller, hass, config
    # )
    try:
        async with asyncio.timeout(MAX_START_UP_TIME):
            controller = hass.data[DOMAIN][CONF_CONTROLLER] = (
                await async_create_controller(hass, config)
            )

    except TimeoutError as err:
        # Without this a later attempt would find the key and ask for a restart
        hass.data[DOMAIN].pop(CONF_CONTROLLER, None)
        raise ConfigEntryNotReady("Timed out connecting to Casambi") from err

    if not controller:
        hass.data[DOMAIN].pop(CONF_CONTROLLER, None)
        return False

    hass.data[DOMAIN][CONF_COORDINATOR] = await async_create_coordinator(
        hass, config, controller
    )

    # Forward the setup to the sensor platform.
    # hass.async_create_task(
    #    hass.config_entries.async_forward_entry_setups(config_entry, Platform.LIGHT)
    # )
    # await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await hass.config_entries.async_forward_entry_setups(config_entry, _PLATFORM_LIGHT)

    # hass.async_create_task(
    #    hass.config_entries.async_forward_entry_setups(
    #        config_entry, Platform.BINARY_SENSOR
    #    )
    # )

    await hass.config_entries.async_forward_entry_setups(
        config_entry, _PLATFORM_BINARY_SENSOR
    )

    return True


async def options_update_listener(hass: HomeAssistant, config_entry: ConfigEntry):
    """
    Handle options update.
    """
    await hass.config_entries.async_reload(config_entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, config_entry: ConfigEntry) -> bool:
    """
    Unload a config entry.
    """
    unload_ok = all(
        await asyncio.gather(
            *[
                hass.config_entries.async_forward_entry_unload(
                    config_entry, Platform.LIGHT
                ),
                hass.config_entries.async_forward_entry_unload(
                    config_entry, Platform.BINARY_SENSOR
                ),
            ]
        )
    )
    # Remove config entry from domain.
    if unload_ok:
        hass.data[DOMAIN].pop(config_entry.entry_id)

    return unload_ok


async def async_setup(hass: HomeAssistant, config_entry: ConfigEntry) -> bool:
    """Set up the GitHub Custom component from yaml configuration."""

    hass.data.setdefault(DOMAIN, {})

    return True
