"""WebSocket consumers for the prototype."""

from channels.generic.websocket import AsyncJsonWebsocketConsumer


class HealthConsumer(AsyncJsonWebsocketConsumer):
    """Confirm that the browser can establish a WebSocket connection."""

    async def connect(self) -> None:
        await self.accept()
        await self.send_json({"type": "connected", "service": "agent-forge"})
