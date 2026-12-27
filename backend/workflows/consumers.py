"""WebSocket consumer for live office state notifications."""

from channels.generic.websocket import AsyncJsonWebsocketConsumer


class OfficeConsumer(AsyncJsonWebsocketConsumer):
    """Broadcast a lightweight invalidation when workflow data changes."""

    async def connect(self) -> None:
        await self.channel_layer.group_add("office", self.channel_name)
        await self.accept()
        await self.send_json({"type": "connected", "service": "agent-forge-office"})

    async def disconnect(self, close_code: int) -> None:
        await self.channel_layer.group_discard("office", self.channel_name)

    async def office_changed(self, event: dict) -> None:
        await self.send_json({"type": "office.changed", "event": event["event"]})
