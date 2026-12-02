"""Setting up, reconnecting and unloading."""

import asyncio
import logging
from unittest.mock import patch

import aiocasambi
from homeassistant.config_entries import ConfigEntryState

from custom_components.casambi.const import CONF_CONTROLLER, DOMAIN

from .conftest import SECRETS, make_unit


async def test_setup_and_unload(hass, config_entry, aio_controller, caplog):
    """The entry loads, makes its entities and logs no credentials."""
    caplog.set_level(logging.DEBUG)

    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.LOADED
    light = hass.states.get("light.lamp")
    assert light is not None
    assert light.state == "on"
    assert light.attributes["brightness"] == 128
    assert hass.states.get("binary_sensor.lamp_status").state == "on"
    for secret in SECRETS:
        assert secret not in caplog.text

    assert await hass.config_entries.async_unload(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.NOT_LOADED


async def test_turn_on_and_off(hass, config_entry, aio_controller, units):
    """Service calls reach the unit."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    await hass.services.async_call(
        "light", "turn_on", {"entity_id": "light.lamp", "brightness": 51}, blocking=True
    )
    units[0].set_unit_value.assert_awaited_once_with(value=0.2)

    await hass.services.async_call(
        "light", "turn_off", {"entity_id": "light.lamp"}, blocking=True
    )
    units[0].turn_unit_off.assert_awaited_once()


async def test_unit_without_dimming(hass, config_entry, aio_controller, units):
    """A unit that only switches gets the ONOFF colour mode."""
    units[:] = [make_unit("n1-2", "Relay", brightness=False)]

    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get("light.relay")
    assert state is not None
    assert state.attributes["supported_color_modes"] == ["onoff"]
    assert state.attributes["color_mode"] == "onoff"


async def test_start_up_timeout_is_retried(hass, config_entry, aio_controller):
    """When Casambi doesn't answer in time, Home Assistant tries again later."""

    async def never_answers():
        await asyncio.sleep(3600)

    aio_controller.create_session.side_effect = never_answers
    with patch("custom_components.casambi.MAX_START_UP_TIME", 0.01):
        assert not await hass.config_entries.async_setup(config_entry.entry_id)
        await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.SETUP_RETRY
    assert CONF_CONTROLLER not in hass.data[DOMAIN]


async def test_wrong_credentials_fail_setup(hass, config_entry, aio_controller):
    """A refused login fails the setup and leaves no controller behind."""
    aio_controller.create_session.side_effect = aiocasambi.Unauthorized("no")

    assert not await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.SETUP_ERROR
    assert CONF_CONTROLLER not in hass.data[DOMAIN]


async def test_reconnect_is_retried(hass, config_entry, aio_controller):
    """A failed reconnect is followed by another attempt."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    controller = hass.data[DOMAIN][CONF_CONTROLLER]
    controller._network_retry_timer = 0.01
    aio_controller._reconnecting = True
    aio_controller.reconnect.side_effect = [
        aiocasambi.AiocasambiException("first attempt fails"),
        None,
    ]

    await controller.async_reconnect()
    assert aio_controller._reconnecting is False
    await asyncio.sleep(0.1)
    await hass.async_block_till_done()

    assert aio_controller.reconnect.await_count == 2
