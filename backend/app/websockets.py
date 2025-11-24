from __future__ import annotations
from fastapi import WebSocket, WebSocketDisconnect
from typing import Dict
from .state import manager
import logging

logger = logging.getLogger("memorylane.ws")

class ConnectionGroup:
    def __init__(self):
        self.host_connections: Dict[int, WebSocket] = {}
        self.player_connections: Dict[str, WebSocket] = {}
        self._host_counter = 0

    async def connect_host(self, websocket: WebSocket):
        await websocket.accept()
        self._host_counter += 1
        hid = self._host_counter
        self.host_connections[hid] = websocket
        # suppress noisy connect log
        try:
            await self.send_host_state()
        except Exception as e:
            logger.warning("Error sending initial host state: %s", e)
        return hid

    async def disconnect_host(self, host_id: int):
        # suppress noisy disconnect log
        self.host_connections.pop(host_id, None)

    async def connect_player(self, player_id: str, websocket: WebSocket):
        await websocket.accept()
        self.player_connections[player_id] = websocket
        # suppress noisy connect log
        try:
            await self.send_player_state(player_id)
        except Exception as e:
            logger.warning("Error sending initial player state to %s: %s", player_id, e)

    async def disconnect_player(self, player_id: str):
        # suppress noisy disconnect log
        self.player_connections.pop(player_id, None)

    async def send_host_state(self):
        payload = manager.get_host_state()
        dead_connections = []
        for host_id, ws in list(self.host_connections.items()):
            try:
                await ws.send_json({"type": "host_update", "data": payload})
            except Exception:
                logger.exception("Failed to send host state to %s; removing", host_id)
                try:
                    await ws.close()
                except Exception:
                    pass
                dead_connections.append(host_id)
        # Clean up dead connections
        for host_id in dead_connections:
            self.host_connections.pop(host_id, None)

    async def send_player_state(self, player_id: str):
        payload = manager.get_player_state(player_id)
        ws = self.player_connections.get(player_id)
        if ws:
            try:
                await ws.send_json({"type": "player_update", "data": payload})
            except Exception:
                logger.exception("Failed to send player state to %s; removing", player_id)
                try:
                    await ws.close()
                except Exception:
                    pass
                self.player_connections.pop(player_id, None)

    async def broadcast_players(self):
        # send individual views
        for pid in list(self.player_connections.keys()):
            await self.send_player_state(pid)
        # also update host
        await self.send_host_state()

connections = ConnectionGroup()
