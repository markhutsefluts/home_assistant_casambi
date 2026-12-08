"""
Utils for Casambi
"""

import logging
import ssl
from datetime import timedelta

import aiocasambi
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    CONF_API_KEY,
    CONF_EMAIL,
    CONF_SCAN_INTERVAL,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import aiohttp_client
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .casambi.CasambiController import CasambiController
from .const import (
    CONF_NETWORK_PASSWORD,
    CONF_NETWORK_TIMEOUT,
    CONF_USER_PASSWORD,
    DEFAULT_NETWORK_TIMEOUT,
    DEFAULT_POLLING_TIME,
)
from .errors import ConfigurationError

_LOGGER = logging.getLogger(__name__)


async def async_create_ssl_context(hass: HomeAssistant):
    """
    Create SSL context in an executor to avoid blocking the event loop.
    """
    return await hass.async_add_executor_job(ssl.create_default_context)


async def async_create_controller(
    hass: HomeAssistant, config: dict
) -> CasambiController:
    """
    Creates a Controller for the Casambi API.
    """
    api_key = config[CONF_API_KEY]

    email = config[CONF_EMAIL]

    ssl_context = await async_create_ssl_context(hass)

    user_password = None
    if CONF_USER_PASSWORD in config:
        user_password = config[CONF_USER_PASSWORD]
    if user_password == "":
        user_password = None

    network_password = None
    if CONF_NETWORK_PASSWORD in config:
        network_password = config[CONF_NETWORK_PASSWORD]
    if network_password == "":
        network_password = None

    network_timeout = DEFAULT_NETWORK_TIMEOUT
    if CONF_NETWORK_TIMEOUT in config:
        network_timeout = config[CONF_NETWORK_TIMEOUT]

    if not user_password and not network_password:
        err_msg = f"{CONF_USER_PASSWORD} or {CONF_NETWORK_PASSWORD} "
        err_msg += "must be set in config!"
        raise ConfigurationError(err_msg)

    controller = CasambiController(hass)

    aiocasambi_controller = controller.aiocasambi_controller = aiocasambi.Controller(
        email=email,
        user_password=user_password,
        network_password=network_password,
        api_key=api_key,
        websession=aiohttp_client.async_get_clientsession(hass),
        sslcontext=ssl_context,
        callback=controller.signalling_callback,
        network_timeout=network_timeout,
    )

    try:
        await aiocasambi_controller.create_session()
        await aiocasambi_controller.initialize()
        await aiocasambi_controller.start_websockets()

    except BaseException as err:
        # Also when the start-up timeout cancels this: a websocket that was
        # already started must not outlive the failed setup
        await controller.async_stop()
        if isinstance(err, aiocasambi.Unauthorized):
            # Home Assistant starts a reauthentication flow
            raise ConfigEntryAuthFailed(
                "Casambi did not accept the credentials"
            ) from err
        if isinstance(err, TimeoutError):
            # Home Assistant tries the setup again later
            raise ConfigEntryNotReady("Timed out connecting to Casambi") from err
        if isinstance(err, aiocasambi.AiocasambiException):
            raise ConfigEntryNotReady(f"Could not connect to Casambi: {err}") from err
        raise

    # Sleep so we get some websocket messages,
    # oem and other settings needs to be set
    # await asyncio.sleep(2)

    return controller


async def async_create_coordinator(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    config: dict,
    controller: CasambiController,
) -> DataUpdateCoordinator:
    """Creates an Update Coordinator."""
    scan_interval = DEFAULT_POLLING_TIME
    if CONF_SCAN_INTERVAL in config:
        scan_interval = config[CONF_SCAN_INTERVAL]

    _LOGGER.debug(f"Creating coordinator with scan_interval: {scan_interval}")

    coordinator = DataUpdateCoordinator(
        hass,
        _LOGGER,
        config_entry=config_entry,
        # Name of the data. For logging purposes.
        name="light",
        update_method=controller.async_update_data,
        # Polling interval. Will only be polled if there are subscribers.
        update_interval=timedelta(seconds=scan_interval),
    )

    await coordinator.async_refresh()

    return coordinator
