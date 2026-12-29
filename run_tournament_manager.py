"""Single-process local server. Each browser receives the latest session snapshot."""
import argparse
import asyncio
import json
import secrets
import socket
import time
from contextlib import suppress
from pathlib import Path

import uvicorn
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.routing import ProtocolTypeRouter, URLRouter
from django.conf import settings
from django.core.asgi import get_asgi_application
from django.urls import path, re_path
from django.http import Http404, HttpResponse

from match import Practice

DIST = Path(__file__).resolve().parent / "dist"
LAN_CODE = secrets.token_hex(4)
settings.configure(
    SECRET_KEY=secrets.token_urlsafe(), ROOT_URLCONF=__name__, ALLOWED_HOSTS=["*"],
    INSTALLED_APPS=[], MIDDLEWARE=["django.middleware.security.SecurityMiddleware"],
)


# Only the small, bundled assets matched by urlpatterns are served here.
TYPES = {".js": "text/javascript", ".css": "text/css", ".png": "image/png",
         ".ttf": "font/ttf", ".mp3": "audio/mpeg", ".html": "text/html"}


def asset(request, path):
    file = DIST / path
    if not file.is_file() or file.suffix not in TYPES:
        raise Http404
    return HttpResponse(file.read_bytes(), content_type=TYPES[file.suffix])


def page(request):
    response = asset(request, "index.html")
    response["Cache-Control"] = "no-store"
    response["X-Frame-Options"] = "DENY"
    return response


urlpatterns = [
    re_path(r"^(?:control|field)?/?$", page),
    re_path(r"^(?P<path>assets/[\w.-]+|[\w-]+\.(?:png|ttf|mp3))$", asset),
]


class Room:
    """All mutations happen synchronously on the ASGI event loop."""
    def __init__(self):
        self.practice = Practice()
        self.clients = set()

    def notify(self):
        for client in self.clients:
            client.updated.set()

    async def clock(self):
        last_sync = 0
        while True:
            now = time.monotonic()
            if self.practice.advance(now) or now - last_sync >= 3:
                self.notify()
                last_sync = now
            await asyncio.sleep(0.025)


room = Room()


class Display(AsyncWebsocketConsumer):
    async def connect(self):
        headers = dict(self.scope["headers"])
        host = headers.get(b"host", b"")
        if headers.get(b"origin") != b"http://" + host:
            await self.close()
            return
        await self.accept()
        self.control = self.scope["path"] == "/ws/control"
        self.last_seq = 0
        self.updated = asyncio.Event()
        self.writer = None
        local = self.scope["client"][0] == "127.0.0.1" and host.split(b":")[0] in (
            b"localhost", b"127.0.0.1"
        )
        if self.control and not local:
            await self.send(text_data='{"pair":true}')
        else:
            self.join()

    def join(self):
        room.clients.add(self)
        self.writer = asyncio.create_task(self.publish())
        room.notify()

    async def publish(self):
        # Coalesce updates for slow clients without holding up the clock.
        while True:
            await self.updated.wait()
            self.updated.clear()
            state = room.practice.snapshot(time.monotonic(), self.control)
            if self.control:
                state["controls"] = sum(c.control for c in room.clients)
            await self.send(text_data=json.dumps(state))

    async def disconnect(self, code):
        room.clients.discard(self)
        if getattr(self, "writer", None):
            self.writer.cancel()
            with suppress(asyncio.CancelledError, OSError):
                await self.writer
            room.notify()

    async def receive(self, text_data=None, bytes_data=None):
        try:
            cmd = json.loads(text_data or "")
            if not isinstance(cmd, dict):
                raise ValueError("Invalid command")
            if self.writer is None:
                if not secrets.compare_digest(str(cmd.get("code")), LAN_CODE):
                    await asyncio.sleep(1)
                    raise ValueError("Incorrect pairing code")
                self.join()
                return
            if cmd.get("action") == "sync":
                self.updated.set()
                return
            if not self.control:
                raise ValueError("Read-only display")
            seq = cmd.get("seq")
            if type(seq) is not int or seq <= self.last_seq:
                raise ValueError("Duplicate or missing sequence number")
            self.last_seq = seq
            room.practice.apply(cmd, time.monotonic())
            room.notify()
        except (TypeError, ValueError, RecursionError) as error:
            self.updated.set()
            await self.send(text_data=json.dumps({"error": str(error)}))


async def lifecycle(scope, receive, send):
    await receive()
    task = asyncio.create_task(room.clock())
    await send({"type": "lifespan.startup.complete"})
    await receive()
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task
    await send({"type": "lifespan.shutdown.complete"})


app = ProtocolTypeRouter({
    "http": get_asgi_application(),
    "websocket": URLRouter([path("ws/control", Display.as_asgi()),
                            path("ws/field", Display.as_asgi())]),
    "lifespan": lifecycle,
})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="ORCA Gen2 practice server")
    parser.add_argument("--lan", action="store_true", help="Listen on all IPv4 interfaces")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if not (DIST / "index.html").exists():
        parser.error("Build the frontend first with npm run build")
    print(f"ORCA Gen2   http://localhost:{args.port}", flush=True)
    if args.lan:
        for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
            print(f"Network     http://{ip}:{args.port}")
        print(f"Control pairing code   {LAN_CODE}", flush=True)
    uvicorn.run(app, host="0.0.0.0" if args.lan else "127.0.0.1", port=args.port,
                ws_max_size=4096, ws_ping_interval=5, ws_ping_timeout=10, access_log=False)
