"""Live event fan-out to WebSocket clients.

Implements the `EventPublisher` port. Events may come from any thread (the
MQTT client has its own network thread), so they are handed to the event
loop with `call_soon_threadsafe`.
"""

from __future__ import annotations

import asyncio
import json
import logging

from starlette.websockets import WebSocket, WebSocketDisconnect

from sensorvigil.adapters.metrics import Metrics
from sensorvigil.domain.events import DomainEvent

log = logging.getLogger(__name__)


class LiveBroadcaster:
    def __init__(self, metrics: Metrics, queue_size: int = 256) -> None:
        self._metrics = metrics
        self._queue_size = queue_size
        self._clients: set[asyncio.Queue[str]] = set()
        self._loop: asyncio.AbstractEventLoop | None = None

    def bind(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def publish(self, event: DomainEvent) -> None:
        loop = self._loop
        if loop is None or not self._clients:
            return
        message = json.dumps(event.to_dict())
        try:
            on_loop = asyncio.get_running_loop() is loop
        except RuntimeError:
            on_loop = False
        if on_loop:
            self._fan_out(message)
        else:
            loop.call_soon_threadsafe(self._fan_out, message)

    def _fan_out(self, message: str) -> None:
        for queue in tuple(self._clients):
            if queue.full():
                # A slow client loses its oldest event instead of stalling everyone.
                queue.get_nowait()
            queue.put_nowait(message)

    async def serve(self, websocket: WebSocket) -> None:
        await websocket.accept()
        queue: asyncio.Queue[str] = asyncio.Queue(maxsize=self._queue_size)
        self._clients.add(queue)
        self._metrics.live_clients.inc()
        try:
            while True:
                await websocket.send_text(await queue.get())
        except (WebSocketDisconnect, RuntimeError):
            log.debug("live client disconnected")
        finally:
            self._clients.discard(queue)
            self._metrics.live_clients.dec()
