from django.urls import path

from common.consumers import HRUpdatesConsumer


websocket_urlpatterns = [
    path("ws/hr/", HRUpdatesConsumer.as_asgi()),
]
