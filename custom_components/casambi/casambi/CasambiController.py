"""
Support for Casambi lights.
"""

import logging

import aiocasambi
from aiocasambi.consts import (
    SIGNAL_CONNECTION_STATE,
    SIGNAL_DATA,
    SIGNAL_UNIT_PULL_UPDATE,
    STATE_DISCONNECTED,
    STATE_RUNNING,
    STATE_STOPPED,
)
from homeassistant.core import callback
from homeassistant.helpers.event import async_call_later

from .CasambiLightEntity import CasambiLightEntity

_LOGGER = logging.getLogger(__name__)


class CasambiController:
    """Manages a single Casambi Controller."""

    def __init__(self, hass, network_retry_timer=30, entities=None):
        """Initialize the system."""
        self._hass = hass
        self._aiocasambi_controller = None
        self._network_retry_timer = network_retry_timer
        self.entities = entities if entities is not None else []
        # Set once the config entry is unloaded: no reconnects after that
        self._stopped = False
        self._cancel_retry = None

    @property
    def aiocasambi_controller(self):
        """
        Getter for controller
        """
        return self._aiocasambi_controller

    @aiocasambi_controller.setter
    def aiocasambi_controller(self, aiocasambi_controller):
        """
        Setter for controller
        """
        self._aiocasambi_controller = aiocasambi_controller

    async def async_update_data(self):
        """Function for polling network state (state of lights)"""
        _LOGGER.debug("async_update_data started")

        if not self._aiocasambi_controller:
            # Controller is not set yet
            _LOGGER.warning("aiocasambi controller is not set yet!")
            return

        try:
            await self._aiocasambi_controller.get_network_state()
        except aiocasambi.Unauthorized:
            # Need to reconnect, session is invalid
            await self.async_reconnect()

        self.update_all_lights()

    async def async_stop(self):
        """
        Stop the websockets and any pending reconnect, when the entry is unloaded.
        """
        self._stopped = True
        if self._cancel_retry:
            self._cancel_retry()
            self._cancel_retry = None
        if self._aiocasambi_controller:
            await self._aiocasambi_controller.stop_websockets()

    def _start_reconnect(self):
        """Start a reconnect, unless the entry has been unloaded."""
        if not self._stopped:
            self._hass.async_create_task(self.async_reconnect())

    async def async_reconnect(self):
        """
        Reconnect to the Internet API
        """
        if self._stopped:
            return
        _LOGGER.debug("async_reconnect: trying to connect to casambi")
        try:
            await self._aiocasambi_controller.reconnect()
        except (aiocasambi.AiocasambiException, TimeoutError) as err:
            _LOGGER.warning(f"Could not reconnect to Casambi: {err!r}")
            # aiocasambi leaves this set when reconnect() fails, and then
            # every later reconnect() returns at once
            self._aiocasambi_controller._reconnecting = False
            self._schedule_reconnect()
            return

        all_running = True
        states = self._aiocasambi_controller.get_websockets_states()
        for state in states:
            if state != STATE_RUNNING:
                all_running = False

        if not all_running:
            msg = "async_reconnect: could not connect to casambi. "
            msg += f"trying again in {self._network_retry_timer} seconds"
            msg += f" websockets: {self._aiocasambi_controller.get_websockets()}"
            _LOGGER.debug(msg)

            self._schedule_reconnect()

    def _schedule_reconnect(self):
        """Try again to reconnect after the retry time."""
        if self._stopped:
            return

        @callback
        def _retry(_now):
            self._cancel_retry = None
            self._start_reconnect()

        if self._cancel_retry:
            self._cancel_retry()
        self._cancel_retry = async_call_later(
            self._hass, self._network_retry_timer, _retry
        )

    def update_light_state(self, unit_unique_id):
        """
        Update unit state
        """
        _LOGGER.debug(
            f"update_light_state: unit: {unit_unique_id} lights: {self.entities}"
        )
        for entity in self.entities:
            if entity._unit_unique_id == unit_unique_id:
                entity.update_state()

    def update_all_lights(self):
        """
        Update all the lights state
        """
        _LOGGER.debug("update_all_lights: called!")
        for entity in self.entities:
            entity.update_state()

    def set_all_lights_offline(self):
        """
        Set all lights to offline
        """
        _LOGGER.debug("set_all_lights_offline: called!")
        for entity in self.entities:
            if isinstance(entity, CasambiLightEntity):
                # Only CasambiLightEntity supports set_online,
                # used when websocket goes down i.e. no Internet.
                entity.set_online(False)

        self.update_all_lights()

    def signalling_callback(self, signal, data):
        """
        Signalling callback
        """

        _LOGGER.debug(f"signalling_callback called signal: {signal} data: {data}")

        if signal == SIGNAL_DATA:
            for entity in self.entities:
                entity.process_update(data)
        elif signal == SIGNAL_CONNECTION_STATE and self._stopped:
            # The websockets were stopped because the entry is unloaded
            _LOGGER.debug("signalling_callback: stopped, not reconnecting")
        elif signal == SIGNAL_CONNECTION_STATE and (data == STATE_STOPPED):
            _LOGGER.debug("signalling_callback websocket STATE_STOPPED")

            # Set all units to offline
            self.set_all_lights_offline()

            _LOGGER.debug("signalling_callback: creating reconnection")
            self._start_reconnect()
        elif signal == SIGNAL_CONNECTION_STATE and (data == STATE_DISCONNECTED):
            _LOGGER.debug("signalling_callback websocket STATE_DISCONNECTED")

            # Set all units to offline
            self.set_all_lights_offline()

            _LOGGER.debug("signalling_callback: creating reconnection")
            self._start_reconnect()
        elif signal == SIGNAL_UNIT_PULL_UPDATE:
            # Update units that is specified
            for unit in data:
                self.update_light_state(unit)
