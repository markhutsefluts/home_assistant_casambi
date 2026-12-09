"""The setup flow."""

import logging
from unittest.mock import AsyncMock, patch

import pytest
from aiocasambi.errors import AiocasambiException
from homeassistant import config_entries
from homeassistant.const import CONF_API_KEY, CONF_EMAIL
from homeassistant.data_entry_flow import FlowResultType

from custom_components.casambi.config_flow import validate_user_password
from custom_components.casambi.const import (
    CONF_NETWORK_PASSWORD,
    CONF_USER_PASSWORD,
    DOMAIN,
)

from .conftest import API_KEY, EMAIL, NETWORK_PASSWORD, SECRETS, USER_PASSWORD


@pytest.fixture
def helper():
    """Replace the aiocasambi helper that checks the passwords."""
    with patch("custom_components.casambi.config_flow.Helper") as helper_class:
        instance = helper_class.return_value
        instance.test_user_password = AsyncMock(return_value=True)
        instance.test_network_password = AsyncMock(return_value=True)
        yield instance


async def start_flow(hass):
    """Start a flow and return the first form."""
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )


async def test_full_flow(hass, enable_custom_integrations, helper, caplog):
    """Three steps make an entry, and nothing typed in reaches the log."""
    caplog.set_level(logging.DEBUG)
    result = await start_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: API_KEY}
    )
    assert result["step_id"] == "site_user"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_EMAIL: EMAIL, CONF_USER_PASSWORD: USER_PASSWORD}
    )
    assert result["step_id"] == "network"

    with patch("custom_components.casambi.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_NETWORK_PASSWORD: NETWORK_PASSWORD}
        )
        await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {
        CONF_API_KEY: API_KEY,
        CONF_EMAIL: EMAIL,
        CONF_USER_PASSWORD: USER_PASSWORD,
        CONF_NETWORK_PASSWORD: NETWORK_PASSWORD,
    }
    for secret in SECRETS:
        assert secret not in caplog.text


async def test_wrong_user_password(hass, enable_custom_integrations, helper):
    """A refused password shows the form again with an error."""
    helper.test_user_password.side_effect = AiocasambiException("refused")
    result = await start_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: API_KEY}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_EMAIL: EMAIL, CONF_USER_PASSWORD: "wrong"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "site_user"
    assert result["errors"] == {"base": "auth_user_password"}


async def test_flows_do_not_share_data(hass, enable_custom_integrations, helper):
    """What is typed into one flow doesn't turn up in another."""
    first = await start_flow(hass)
    await hass.config_entries.flow.async_configure(
        first["flow_id"], {CONF_API_KEY: API_KEY}
    )
    second = await start_flow(hass)

    flows = hass.config_entries.flow._progress
    assert flows[first["flow_id"]].data == {CONF_API_KEY: API_KEY}
    assert flows[second["flow_id"]].data == {}


async def test_only_one_entry(hass, config_entry, helper):
    """A second flow is aborted: one entry is supported."""
    result = await start_flow(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "single_instance_allowed"


async def test_reauth_updates_the_passwords(hass, config_entry, helper):
    """Reauthentication checks the new passwords and stores them."""
    result = await config_entry.start_reauth_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"

    # aiocasambi answers False when Casambi refuses the login
    helper.test_network_password.return_value = False
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_USER_PASSWORD: "new-user", CONF_NETWORK_PASSWORD: "wrong"},
    )
    assert result["errors"] == {"base": "auth_network_password"}
    assert config_entry.data[CONF_NETWORK_PASSWORD] == NETWORK_PASSWORD

    helper.test_user_password.return_value = False
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_USER_PASSWORD: "wrong", CONF_NETWORK_PASSWORD: "new-network"},
    )
    assert result["errors"] == {"base": "auth_user_password"}

    helper.test_user_password.return_value = True
    helper.test_network_password.return_value = True
    with patch("custom_components.casambi.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_USER_PASSWORD: "new-user", CONF_NETWORK_PASSWORD: "new-network"},
        )
        await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert config_entry.data[CONF_USER_PASSWORD] == "new-user"
    assert config_entry.data[CONF_NETWORK_PASSWORD] == "new-network"
    assert config_entry.data[CONF_API_KEY] == API_KEY


async def test_password_is_redacted_during_the_flow(
    hass, enable_custom_integrations, caplog
):
    """A password with spaces and commas is out of the log before the entry exists."""
    password = "correct horse, battery"

    class NoNetwork:
        def request(self, *args, **kwargs):
            raise RuntimeError("no network in tests")

    caplog.set_level(logging.DEBUG, logger="aiocasambi")
    with (
        patch(
            "custom_components.casambi.config_flow.async_get_clientsession",
            return_value=NoNetwork(),
        ),
        pytest.raises(RuntimeError),
    ):
        await validate_user_password(EMAIL, API_KEY, password, hass)

    assert "auth:" in caplog.text
    for part in ("correct", "horse", "battery"):
        assert part not in caplog.text


def test_secrets_are_password_fields():
    """The API key and both passwords are typed into password fields."""
    from homeassistant.helpers.selector import TextSelectorType

    from custom_components.casambi.config_flow import SECRET

    assert SECRET.config["type"] == TextSelectorType.PASSWORD
