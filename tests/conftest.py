"""Fixtures for the Casambi tests."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiocasambi.consts import STATE_RUNNING
from homeassistant.const import CONF_API_KEY, CONF_EMAIL
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.casambi.const import (
    CONF_NETWORK_PASSWORD,
    CONF_USER_PASSWORD,
    DOMAIN,
)

API_KEY = "api-key-0123456789"
EMAIL = "someone@example.com"
USER_PASSWORD = "user-pass-word"
NETWORK_PASSWORD = "network-pass-word"
SECRETS = (API_KEY, EMAIL, USER_PASSWORD, NETWORK_PASSWORD)


def make_unit(unique_id="n1-1", name="Lamp", *, brightness=True):
    """Return a stand-in for an aiocasambi unit."""
    unit = MagicMock()
    unit.unique_id = unique_id
    unit.name = name
    unit.oem = "Vendor"
    unit.fixture_model = "Model"
    unit.firmware_version = "1.0"
    unit.online = True
    unit.value = 0.5
    unit.distribution = 0
    unit.is_light.return_value = True
    unit.supports_rgbw.return_value = False
    unit.supports_rgb.return_value = False
    unit.supports_color_temperature.return_value = False
    unit.supports_brightness.return_value = brightness
    unit.turn_unit_on = AsyncMock()
    unit.turn_unit_off = AsyncMock()
    unit.set_unit_value = AsyncMock()
    return unit


@pytest.fixture
def units():
    """The units the fake Casambi network has."""
    return [make_unit()]


@pytest.fixture
def aio_controller(units):
    """Replace aiocasambi.Controller with a stand-in."""
    controller = MagicMock()
    controller.create_session = AsyncMock()
    controller.initialize = AsyncMock()
    controller.start_websockets = AsyncMock()
    controller.get_network_state = AsyncMock()
    controller.reconnect = AsyncMock()
    controller.stop_websockets = AsyncMock()
    controller.websocket = {}
    controller.get_units.return_value = units
    controller.get_websockets_states.return_value = [STATE_RUNNING]
    with patch(
        "custom_components.casambi.utils.aiocasambi.Controller",
        return_value=controller,
    ):
        yield controller


@pytest.fixture
def config_entry(hass, enable_custom_integrations):
    """A config entry as the setup flow makes it."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Casambi",
        data={
            CONF_API_KEY: API_KEY,
            CONF_EMAIL: EMAIL,
            CONF_USER_PASSWORD: USER_PASSWORD,
            CONF_NETWORK_PASSWORD: NETWORK_PASSWORD,
        },
    )
    entry.add_to_hass(hass)
    return entry
