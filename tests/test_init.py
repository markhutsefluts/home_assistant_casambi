"""Setting up, reconnecting and unloading."""

import asyncio
import logging
from datetime import timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import aiocasambi
import aiohttp
from aiocasambi.consts import (
    SIGNAL_CONNECTION_STATE,
    SIGNAL_DATA,
    STATE_DISCONNECTED,
    STATE_STOPPED,
)
from aiocasambi.websocket import WSClient
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.casambi.const import DOMAIN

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
    # The half-built controller is stopped, although the timeout cancelled it
    aio_controller.stop_websockets.assert_awaited_once()


async def test_communication_error_is_retried(hass, config_entry, aio_controller):
    """A Casambi error at start-up is retried instead of failing for good."""
    aio_controller.initialize.side_effect = aiocasambi.AiocasambiException("down")

    assert not await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.SETUP_RETRY
    aio_controller.stop_websockets.assert_awaited()


async def test_wrong_credentials_start_reauth(hass, config_entry, aio_controller):
    """A refused login fails the setup and asks the user for the passwords again."""
    aio_controller.create_session.side_effect = aiocasambi.Unauthorized("no")

    assert not await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]


async def test_reload_keeps_the_entities(hass, config_entry, aio_controller):
    """A reload stops the old websockets and sets the entities up again."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.LOADED
    aio_controller.stop_websockets.assert_awaited_once()
    assert hass.states.get("light.lamp").state == "on"


async def test_no_reconnect_after_unload(hass, config_entry, aio_controller):
    """Stopping the websockets on unload doesn't start a reconnect."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    controller = config_entry.runtime_data.controller

    assert await hass.config_entries.async_unload(config_entry.entry_id)
    controller.signalling_callback(SIGNAL_CONNECTION_STATE, STATE_STOPPED)
    await hass.async_block_till_done()

    aio_controller.stop_websockets.assert_awaited_once()
    aio_controller.reconnect.assert_not_awaited()


async def test_no_updates_after_unload(hass, config_entry, aio_controller):
    """Data from a websocket that is still open doesn't reach removed entities."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    controller = config_entry.runtime_data.controller
    entity = MagicMock()
    controller.entities.append(entity)

    assert await hass.config_entries.async_unload(config_entry.entry_id)
    controller.signalling_callback(SIGNAL_DATA, {"n1-1": {}})

    entity.process_update.assert_not_called()


async def test_unload_ends_the_websocket_task(hass, config_entry, aio_controller):
    """Unloading ends aiocasambi's websocket task and closes its connection."""
    waiting = asyncio.Event()

    class OpenWebSocket:
        """A connection on which no message arrives."""

        closed = False
        send_str = AsyncMock()
        close = AsyncMock()

        def __aiter__(self):
            return self

        async def __anext__(self):
            waiting.set()
            await asyncio.sleep(3600)

    web_sock = OpenWebSocket()
    session = MagicMock()
    session.ws_connect = AsyncMock(return_value=web_sock)

    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    before = asyncio.all_tasks()
    client = WSClient(
        session=session,
        ssl_context=None,
        api_key="key",
        network_id="n1",
        session_id="s1",
        callback=MagicMock(),
        controller=aio_controller,
    )
    aio_controller.websocket = {"n1": client}
    client.start()
    await asyncio.wait_for(waiting.wait(), 1)
    (task,) = asyncio.all_tasks() - before

    assert await hass.config_entries.async_unload(config_entry.entry_id)

    assert task.cancelled()
    web_sock.close.assert_awaited_once()


async def test_dropped_websocket_reconnects(hass, config_entry, aio_controller):
    """A dropped websocket starts a reconnect from the signalling callback."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    controller = config_entry.runtime_data.controller

    controller.signalling_callback(SIGNAL_CONNECTION_STATE, STATE_DISCONNECTED)
    await hass.async_block_till_done()

    aio_controller.reconnect.assert_awaited_once()


async def test_connection_error_in_reconnect_is_retried(
    hass, config_entry, aio_controller
):
    """An aiohttp error during a reconnect doesn't end the reconnecting."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    controller = config_entry.runtime_data.controller
    aio_controller._reconnecting = True
    aio_controller.reconnect.side_effect = [
        aiohttp.ClientOSError("connection reset"),
        None,
    ]

    controller.signalling_callback(SIGNAL_CONNECTION_STATE, STATE_DISCONNECTED)
    await hass.async_block_till_done()
    assert aio_controller._reconnecting is False

    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
    await hass.async_block_till_done()
    assert aio_controller.reconnect.await_count == 2


async def test_refused_credentials_while_running_start_reauth(
    hass, config_entry, aio_controller
):
    """A refused login in a reconnect asks for the passwords, it isn't repeated."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    controller = config_entry.runtime_data.controller
    aio_controller.reconnect.side_effect = aiocasambi.Unauthorized("no")

    controller.signalling_callback(SIGNAL_CONNECTION_STATE, STATE_DISCONNECTED)
    await hass.async_block_till_done()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
    await hass.async_block_till_done()
    controller.signalling_callback(SIGNAL_CONNECTION_STATE, STATE_DISCONNECTED)
    await controller.async_update_data()
    await hass.async_block_till_done()

    aio_controller.reconnect.assert_awaited_once()
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]


async def test_unload_ends_a_running_reconnect(hass, config_entry, aio_controller):
    """A reconnect that is under way doesn't go on after the unload."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    controller = config_entry.runtime_data.controller
    started = asyncio.Event()
    cancelled = asyncio.Event()

    async def slow_reconnect():
        started.set()
        try:
            await asyncio.sleep(3600)
        except asyncio.CancelledError:
            cancelled.set()
            raise

    aio_controller.reconnect.side_effect = slow_reconnect
    controller.signalling_callback(SIGNAL_CONNECTION_STATE, STATE_DISCONNECTED)
    await asyncio.wait_for(started.wait(), 1)

    assert await hass.config_entries.async_unload(config_entry.entry_id)

    assert cancelled.is_set()


async def test_reconnect_is_retried(hass, config_entry, aio_controller):
    """A failed reconnect is followed by another attempt."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    controller = config_entry.runtime_data.controller
    aio_controller._reconnecting = True
    aio_controller.reconnect.side_effect = [
        aiocasambi.AiocasambiException("first attempt fails"),
        None,
    ]

    await controller.async_reconnect()
    assert aio_controller._reconnecting is False
    assert aio_controller.reconnect.await_count == 1

    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
    await hass.async_block_till_done()

    assert aio_controller.reconnect.await_count == 2
