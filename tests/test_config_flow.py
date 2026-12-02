"""The setup flow."""

import logging
from unittest.mock import AsyncMock, patch

import pytest
from aiocasambi.errors import AiocasambiException
from homeassistant import config_entries
from homeassistant.const import CONF_API_KEY, CONF_EMAIL
from homeassistant.data_entry_flow import FlowResultType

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
        instance.test_user_password = AsyncMock()
        instance.test_network_password = AsyncMock()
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
