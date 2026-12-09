"""
Config flow for Casambi integration
"""

import logging
from collections.abc import Mapping
from typing import Any

import homeassistant.helpers.config_validation as cv
import voluptuous as vol
from aiocasambi.errors import AiocasambiException
from aiocasambi.helper import Helper
from homeassistant import config_entries, core
from homeassistant.const import (
    CONF_API_KEY,
    CONF_EMAIL,
    CONF_NAME,
)
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import (
    CONF_NETWORK_PASSWORD,
    CONF_USER_PASSWORD,
    DOMAIN,
)
from .redact import REDACT_FILTER

API_KEY_HELP_URL = "https://developer.casambi.com/#documentation"
SITE_HELP_URL = (
    "https://support.casambi.com/support/solutions/articles/"
    "12000041325-how-to-create-a-site"
)
GATEWAY_HELP_URL = (
    "https://support.casambi.com/support/solutions/articles/"
    "12000017046-how-to-enable-a-gateway-for-a-network"
)

_LOGGER = logging.getLogger(__name__)

# Secrets are typed into a password field, so they are not shown on screen
SECRET = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))

AUTH_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_EMAIL): cv.string,
        vol.Required(CONF_API_KEY): cv.string,
        vol.Required(CONF_USER_PASSWORD): cv.string,
        vol.Required(CONF_NETWORK_PASSWORD): cv.string,
    }
)
REPO_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_USER_PASSWORD): cv.string,
        vol.Optional(CONF_NAME): cv.string,
        vol.Optional("add_another"): cv.boolean,
    }
)

OPTIONS_SHCEMA = vol.Schema({vol.Optional(CONF_NAME, default="foo"): cv.string})


async def validate_user_password(
    email: str, api_key: str, user_password: str, hass: core.HomeAssistant
) -> None:
    """
    Checks the user password with Casambi.

    Raises a ValueError if Casambi does not accept it.
    """
    # Before aiocasambi logs the login: whatever characters are in it
    REDACT_FILTER.add_secrets(api_key, user_password)
    session = async_get_clientsession(hass)
    helper = Helper(email=email, api_key=api_key, websession=session)

    try:
        accepted = await helper.test_user_password(password=user_password)
    except AiocasambiException as err:
        raise ValueError from err
    # aiocasambi returns False for a refused login, it doesn't raise
    if not accepted:
        raise ValueError("Casambi did not accept the user password")


async def validate_network_password(
    email: str, api_key: str, network_password: str, hass: core.HomeAssistant
) -> None:
    """
    Checks the network password with Casambi.

    Raises a ValueError if Casambi does not accept it.
    """
    # Before aiocasambi logs the login: whatever characters are in it
    REDACT_FILTER.add_secrets(api_key, network_password)
    session = async_get_clientsession(hass)
    helper = Helper(email=email, api_key=api_key, websession=session)

    try:
        accepted = await helper.test_network_password(password=network_password)
    except AiocasambiException as err:
        raise ValueError from err
    # aiocasambi returns False for a refused login, it doesn't raise
    if not accepted:
        raise ValueError("Casambi did not accept the network password")


class CasambiConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """
    Github Custom config flow.
    """

    def __init__(self) -> None:
        # Per flow: a class attribute would be shared by every flow
        self.data: dict[str, Any] = {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        """Invoked when a user initiates a flow via the user interface."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self.data[CONF_API_KEY] = user_input[CONF_API_KEY]

            # Return the form of the next step.
            return await self.async_step_site_user()

        return self.async_show_form(
            step_id="user",
            description_placeholders={"api_key_url": API_KEY_HELP_URL},
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_API_KEY): SECRET,
                }
            ),
            errors=errors,
            last_step=False,
        )

    async def async_step_site_user(self, user_input: dict[str, Any] | None = None):
        """
        Invoked when a user has provided the API key via the user interface.
        """
        errors: dict[str, str] = {}

        if user_input is not None:
            try:
                await validate_user_password(
                    user_input[CONF_EMAIL],
                    self.data[CONF_API_KEY],
                    user_input[CONF_USER_PASSWORD],
                    self.hass,
                )
            except ValueError:
                errors["base"] = "auth_user_password"

            if not errors:
                self.data[CONF_EMAIL] = user_input[CONF_EMAIL]
                self.data[CONF_USER_PASSWORD] = user_input[CONF_USER_PASSWORD]
                # Return the form of the next step.
                return await self.async_step_network()

        return self.async_show_form(
            step_id="site_user",
            description_placeholders={"site_url": SITE_HELP_URL},
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_EMAIL): cv.string,
                    vol.Required(CONF_USER_PASSWORD): SECRET,
                }
            ),
            errors=errors,
            last_step=False,
        )

    async def async_step_network(self, user_input: dict[str, Any] | None = None):
        """
        Invoked when a user has provided the API key and site credentials via the user interface.
        """
        errors: dict[str, str] = {}

        if user_input is not None:
            try:
                await validate_network_password(
                    self.data[CONF_EMAIL],
                    self.data[CONF_API_KEY],
                    user_input[CONF_NETWORK_PASSWORD],
                    self.hass,
                )
            except ValueError:
                errors["base"] = "auth_network_password"

            if not errors:
                self.data[CONF_NETWORK_PASSWORD] = user_input[CONF_NETWORK_PASSWORD]
                # Return the form of the next step.
                return self.async_create_entry(title="Casambi", data=self.data)

        return self.async_show_form(
            step_id="network",
            description_placeholders={"gateway_url": GATEWAY_HELP_URL},
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_NETWORK_PASSWORD): SECRET,
                }
            ),
            errors=errors,
            last_step=True,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]):
        """
        Invoked when Casambi no longer accepts the stored credentials.
        """
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None):
        """
        Ask for both passwords again and check them before storing them.
        """
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()

        if user_input is not None:
            email = entry.data[CONF_EMAIL]
            api_key = entry.data[CONF_API_KEY]
            try:
                await validate_user_password(
                    email, api_key, user_input[CONF_USER_PASSWORD], self.hass
                )
            except ValueError:
                errors["base"] = "auth_user_password"

            if not errors:
                try:
                    await validate_network_password(
                        email, api_key, user_input[CONF_NETWORK_PASSWORD], self.hass
                    )
                except ValueError:
                    errors["base"] = "auth_network_password"

            if not errors:
                return self.async_update_reload_and_abort(
                    entry,
                    data_updates={
                        CONF_USER_PASSWORD: user_input[CONF_USER_PASSWORD],
                        CONF_NETWORK_PASSWORD: user_input[CONF_NETWORK_PASSWORD],
                    },
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            description_placeholders={"email": entry.data[CONF_EMAIL]},
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_USER_PASSWORD): SECRET,
                    vol.Required(CONF_NETWORK_PASSWORD): SECRET,
                }
            ),
            errors=errors,
        )
