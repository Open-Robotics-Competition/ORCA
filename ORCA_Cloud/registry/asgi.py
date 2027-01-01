"""Serve the registry and all hosted displays on a single origin."""
import os
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "registry.settings")

from django.core.asgi import get_asgi_application
from django.contrib.staticfiles.handlers import ASGIStaticFilesHandler
from django.urls import re_path
from channels.routing import ProtocolTypeRouter, URLRouter
from channels.security.websocket import AllowedHostsOriginValidator
from channels.sessions import CookieMiddleware

http = get_asgi_application()
from .remote import RemoteDisplay

application = ProtocolTypeRouter({
    "http": ASGIStaticFilesHandler(http),
    "websocket": AllowedHostsOriginValidator(CookieMiddleware(URLRouter([
        re_path(r"^ws/(?P<public_id>ORC-[A-Za-z0-9-]+)/(?P<role>control|inspection|info)/$",
                RemoteDisplay.as_asgi()),
    ]))),
})
