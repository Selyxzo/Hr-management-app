from urllib.parse import parse_qs

from channels.generic.websocket import AsyncJsonWebsocketConsumer
from django.contrib.auth import get_user_model
from rest_framework_simplejwt.tokens import AccessToken


class HRUpdatesConsumer(AsyncJsonWebsocketConsumer):
    group_name = "hr-live-updates"

    async def connect(self):
        query = parse_qs(self.scope.get("query_string", b"").decode())
        token = (query.get("token") or [None])[0]
        if not token:
            await self.close(code=4401)
            return

        try:
            payload = AccessToken(token)
            user_id = payload.get("user_id")
        except Exception:
            await self.close(code=4401)
            return

        user = await self.get_user(user_id)
        if not user or not user.is_active:
            await self.close(code=4401)
            return

        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

    async def disconnect(self, code):
        await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def live_update(self, event):
        await self.send_json({
            "section": event["section"],
            "action": event["action"],
            "object_id": event.get("object_id"),
        })

    @staticmethod
    async def get_user(user_id):
        from asgiref.sync import sync_to_async

        @sync_to_async
        def find_user():
            if not user_id:
                return None
            return get_user_model().objects.filter(pk=user_id, is_active=True).first()

        return await find_user()
