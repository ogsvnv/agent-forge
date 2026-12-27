"""ASGI application with HTTP and WebSocket routing."""

import os

from channels.auth import AuthMiddlewareStack
from channels.routing import ProtocolTypeRouter, URLRouter
from django.core.asgi import get_asgi_application
from django.urls import path
from health.consumers import HealthConsumer
from workflows.consumers import OfficeConsumer

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

django_asgi_app = get_asgi_application()

application = ProtocolTypeRouter(
    {
        "http": django_asgi_app,
        "websocket": AuthMiddlewareStack(
            URLRouter(
                [
                    path("ws/health/", HealthConsumer.as_asgi()),
                    path("ws/office/", OfficeConsumer.as_asgi()),
                ]
            )
        ),
    }
)
