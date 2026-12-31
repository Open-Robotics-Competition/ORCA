"""Single-process local server. Each browser receives the latest session snapshot."""
import argparse
import base64
import asyncio
import json
import secrets
import sqlite3
import socket
import subprocess
import sys
import time
from contextlib import suppress
from pathlib import Path

import uvicorn
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.routing import ProtocolTypeRouter, URLRouter
from django.conf import settings
from django.core.asgi import get_asgi_application
from django.urls import path, re_path
from django.http import Http404, HttpResponse, HttpResponseRedirect

from tournament import Tournament
from inspection import Inspections, invitation
from event_storage import EventStorage, choose_folder, view_folder
from qualification import generate
from events import backup, desktop_zip, require

DIST = Path(__file__).resolve().parent / "dist"
LAN_CODE = secrets.token_hex(4)
# Keep control codes distinguishable from numeric inspection codes.
while LAN_CODE.isdigit():
    LAN_CODE = secrets.token_hex(4)
settings.configure(
    SECRET_KEY=secrets.token_urlsafe(), ROOT_URLCONF=__name__, ALLOWED_HOSTS=["*"],
    INSTALLED_APPS=[], MIDDLEWARE=["django.middleware.security.SecurityMiddleware"],
)


# Only the small, bundled assets matched by urlpatterns are served here.
TYPES = {".js": "text/javascript", ".css": "text/css", ".png": "image/png", ".gif": "image/gif",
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


DISPLAYS = ("control", "info", "inspection")
VIEWS = ("field", "pit", "queue")
urlpatterns = [
    re_path(r"^(?:" + "|".join(DISPLAYS) + r")?/?$", page),
    re_path(r"^(" + "|".join(VIEWS) + r")/?$", lambda request, view: HttpResponseRedirect("/info#" + view)),
    re_path(r"^(?P<path>assets/[\w.-]+|[\w-]+\.(?:png|gif|ttf|mp3))$", asset),
]


class Room:
    """All mutations happen synchronously on the ASGI event loop."""
    def __init__(self):
        self.tournament = None
        self.clients = set()
        self.result_animations = True
        self.animation_started = None
        self.inspections = Inspections()
        self.inspection_url = None
        self.folder = None
        self.picking = False

    async def folder_command(self, cmd):
        current = self.tournament
        require(self.folder and not current.event and current.match.stage == "idle")
        if cmd["action"] == "view_folder":
            view_folder(self.folder)
            return
        require(not storage.override and not self.picking, "Folder selection unavailable.")
        if cmd["action"] == "default_folder":
            folder = storage.default
            folder.mkdir(parents=True, exist_ok=True)
        else:
            self.picking = True
            try:
                choice = await asyncio.to_thread(choose_folder, self.folder)
            finally:
                self.picking = False
            if not choice:
                return
            folder = Path(choice).resolve(strict=True)
        # Another operator may have opened an event while the dialog was up.
        self.tournament.check(cmd)
        if folder == self.folder:
            return
        replacement = Tournament(folder / "events.sqlite3")
        try:
            storage.remember(folder)
        except Exception:
            replacement.store.db.close()
            raise
        self.tournament = replacement
        self.folder = folder
        current.store.db.close()
        self.notify()

    def notify(self):
        self.inspections.refresh(self.tournament.event)
        for client in self.clients:
            client.updated.set()

    async def generate_schedule(self, robots, cmd):
        loop = asyncio.get_running_loop()
        total = cmd["iterations"]
        require(type(total) is int and total > 0, "Choose a positive iteration count.")
        job = {"completed": 0, "total": total}
        tournament = self.tournament
        next_update = time.monotonic() + 0.1

        def publish_progress(completed):
            if tournament.generation is job:
                job["completed"] = completed
                for client in self.clients:
                    if client.control:
                        client.updated.set()

        def report(completed):
            # Throttle in the worker before queueing work on the server loop.
            nonlocal next_update
            now = time.monotonic()
            if now >= next_update:
                next_update = now + 0.1
                loop.call_soon_threadsafe(publish_progress, completed)

        tournament.generation = job
        publish_progress(0)
        try:
            return await asyncio.to_thread(generate, robots, cmd["mode"], cmd["batches"],
                                           total, progress=report)
        finally:
            tournament.generation = None
            self.notify()

    async def clock(self):
        last_sync = 0
        while True:
            now = time.monotonic()
            if self.tournament.advance(now) or now - last_sync >= 3:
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
        self.inspector = self.scope["path"] == "/ws/inspection"
        self.inspection_code = None
        self.host = host.decode("ascii")
        self.view = "control" if self.control else "info"
        self.last_seq = 0
        self.updated = asyncio.Event()
        self.writer = None
        local = self.scope["client"][0] == "127.0.0.1" and host.split(b":")[0] in (
            b"localhost", b"127.0.0.1"
        )
        self.local = local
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
            inspections = room.inspections
            if self.inspector:
                state = inspections.snapshot(self, room.tournament.event)
                await self.send(text_data=json.dumps(state))
                continue
            state = room.tournament.display_snapshot(time.monotonic(), self.view)
            if not self.control:
                state["display"] = self.view
                if state["event"] and inspections.open:
                    for robot in state["event"]["robots"]:
                        if robot["id"] in inspections.open.values():
                            robot["status"] = "In progress"
            state["resultAnimations"] = room.result_animations
            if state.get("posted") and room.animation_started is not None:
                state["animationElapsed"] = (time.monotonic() - room.animation_started) * 1000
            if self.control:
                if inspections.uid:
                    url = room.inspection_url if self.local and room.inspection_url else f"http://{self.host}/inspection"
                    state["invitation"] = invitation(url, inspections.code)
                    state["inProgress"] = list(inspections.open.values())
                    state["inspecting"] = inspections.open.get(self)
                state["controls"] = sum(c.control for c in room.clients)
                if self.local and room.folder and not room.tournament.event:
                    state["folder"] = dict(path=str(room.folder), fixed=bool(storage.override),
                                           default=room.folder == storage.default)
            await self.send(text_data=json.dumps(state))

    async def disconnect(self, code):
        room.clients.discard(self)
        room.inspections.open.pop(self, None)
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
                if not self.control and not self.inspector and "view" in cmd:
                    require(cmd["view"] in ("info", *VIEWS))
                    self.view = cmd["view"]
                self.updated.set()
                return
            if self.inspector:
                if "code" in cmd:
                    if not room.inspections.paired(cmd["code"]):
                        await asyncio.sleep(1)
                        raise ValueError("Incorrect inspection pairing code.")
                    self.inspection_code = cmd["code"]
                    self.updated.set()
                    return
                require(room.inspections.paired(self.inspection_code), "Pair this inspector first.")
            if (self.inspector or self.control) and cmd.get("action") in (
                    "begin_inspection", "cancel_inspection", "finish_inspection"):
                room.inspections.handle(self, room.tournament, cmd, time.monotonic())
                room.notify()
                return
            if not self.control:
                raise ValueError("Read-only display")
            seq = cmd.get("seq")
            if type(seq) is not int or seq <= self.last_seq:
                raise ValueError("Duplicate or missing sequence number")
            self.last_seq = seq
            if cmd.get("action") == "result_animations":
                require(type(cmd["enabled"]) is bool)
                room.result_animations = cmd["enabled"]
                if not room.result_animations:
                    room.animation_started = None
                room.notify()
                return
            tournament = room.tournament
            tournament.check(cmd)
            if cmd.get("action") in ("view_folder", "choose_folder", "default_folder"):
                require(self.local, "Manage folders on the server computer.")
                try:
                    await room.folder_command(cmd)
                except OSError as error:
                    raise ValueError(f"Cannot access the events folder: {error}") from error
                return
            if cmd.get("action") == "desktop":
                require(tournament.event and tournament.match.stage == "idle")
                payload = base64.b64encode(desktop_zip(tournament.event)).decode()
                await self.send(text_data=json.dumps({"desktop": payload}))
                return
            if cmd.get("action") == "export":
                require(tournament.event and tournament.match.stage == "idle")
                await self.send(text_data=json.dumps({"backup": backup(tournament.event)}))
                return
            generated = None
            if cmd.get("action") == "generate":
                event = tournament.event
                require(event and not event["schedule"] and tournament.match.stage == "idle")
                require(len(event["robots"]) >= 4, "At least four robots are required.")
                generated = await room.generate_schedule(event["robots"], cmd)
            tournament.apply(cmd, time.monotonic(), generated)
            if cmd["action"] == "inspect":
                room.inspections.release(cmd["id"])
            elif cmd["action"] == "pass_all":
                room.inspections.open.clear()
            room.animation_started = time.monotonic() if cmd["action"] == "post" and room.result_animations else None
            room.notify()
        except (TypeError, ValueError, LookupError, AttributeError, RecursionError, sqlite3.Error) as error:
            self.updated.set()
            await self.send(text_data=json.dumps({"error": str(error)}))


async def lifecycle(scope, receive, send):
    await receive()
    database = storage.database()
    if database != ":memory:":
        room.folder = Path(database).resolve().parent
        room.folder.mkdir(parents=True, exist_ok=True)
    room.tournament = Tournament(database)
    task = asyncio.create_task(room.clock())
    await send({"type": "lifespan.startup.complete"})
    await receive()
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task
    room.tournament.store.db.close()
    await send({"type": "lifespan.shutdown.complete"})


app = ProtocolTypeRouter({
    "http": get_asgi_application(),
    "websocket": URLRouter([path("ws/" + name, Display.as_asgi()) for name in DISPLAYS]),
    "lifespan": lifecycle,
})


storage = EventStorage()


def physical_wifi_addresses():
    if sys.platform != "win32":
        return set()
    # Interface type 71 is IEEE 802.11, independent of the adapter's display name.
    query = (
        "Get-NetAdapter -Physical | "
        "Where-Object { $_.InterfaceType -eq 71 -and $_.Status -eq 'Up' } | "
        "Get-NetIPAddress -AddressFamily IPv4 | Select-Object -ExpandProperty IPAddress"
    )
    try:
        output = subprocess.check_output(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", query],
            stderr=subprocess.DEVNULL, timeout=6, text=True,
        )
    except (OSError, subprocess.SubprocessError):
        return set()
    return set(output.split())


def print_display_links(label, host, port, recommended=False):
    base = f"http://{host}:{port}"
    note = "  (Recommended)" if recommended else ""
    for name in DISPLAYS:
        title = name.title()
        print(f"{label:<12}{title:<12}{base}/{name}{note}", flush=True)
        label = ""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="ORCA Gen2 tournament server")
    parser.add_argument("--lan", action=argparse.BooleanOptionalAction,
                        default=bool(getattr(sys, "frozen", False)),
                        help="Listen on all IPv4 interfaces (default in the standalone app)")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--database")
    args = parser.parse_args()
    storage = EventStorage(args.database)
    if not (DIST / "index.html").exists():
        parser.error("Build the frontend first with npm run build")
    print_display_links("ORCA Gen2", "localhost", args.port)
    if args.lan:
        wifi = physical_wifi_addresses()
        try:
            addresses = socket.gethostbyname_ex(socket.gethostname())[2]
        except socket.gaierror:
            addresses = []
        candidates = [ip for ip in [*sorted(wifi), *addresses] if not ip.startswith("127.")]
        if candidates:
            room.inspection_url = f"http://{candidates[0]}:{args.port}/inspection"
        for ip in dict.fromkeys([*addresses, *sorted(wifi)]):
            print_display_links("Network", ip, args.port, recommended=ip in wifi)
        if not addresses and not wifi:
            print("No network address found. Connect to the event network and restart.", flush=True)
        print(f"Control pairing code   {LAN_CODE}", flush=True)
    uvicorn.run(app, host="0.0.0.0" if args.lan else "127.0.0.1", port=args.port,
                ws_max_size=16 * 1024 * 1024, ws_ping_interval=5, ws_ping_timeout=10, access_log=False)
