"""Single-process local server. Each browser receives the latest session snapshot."""
import argparse
import asyncio
import secrets
import socket
import subprocess
import sys
from contextlib import suppress
from pathlib import Path

import uvicorn
# PyInstaller places the shared package and browser bundle beside this entry point.
SHARED = Path(__file__).resolve().parent
if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(SHARED / "ORCA_Local"))
    SHARED = SHARED / "ORCA_Shared"
    sys.path.insert(0, str(SHARED))

import venue_transfer
from live_sync import LiveSync
from channels.routing import ProtocolTypeRouter, URLRouter
from django.conf import settings
from django.core.asgi import get_asgi_application
from django.urls import path, re_path
from django.http import Http404, HttpResponse, HttpResponseRedirect

from orca_shared.tournament import Tournament
from orca_shared.inspection import invitation
from event_storage import EventStorage, choose_folder, view_folder
from orca_shared.events import require

DIST = SHARED / "dist"
PLATFORM = "http://127.0.0.1:8100"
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


from orca_shared.runtime import Room as SharedRoom, Display as SharedDisplay


class Room(SharedRoom):
    def __init__(self):
        super().__init__()
        self.live = LiveSync()
        self.loaded_uid = None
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
        event = self.tournament.event
        uid = event and event["uid"]
        if uid != self.loaded_uid:
            self.loaded_uid = uid
            self.live.detached = True
            self.live = LiveSync()
            saved = self.tournament.store.codes.get(event)
            if saved and not saved[2] and event["platform"]["origin"] in venue_transfer.platform_choices(PLATFORM):
                self.live.command(event, dict(operation="connect", code=saved[0]), PLATFORM)
        super().notify()


room = Room()


class Display(SharedDisplay):
    async def connect(self):
        headers = dict(self.scope["headers"])
        host = headers.get(b"host", b"")
        if headers.get(b"origin") != b"http://" + host:
            await self.close()
            return
        await self.setup(room, self.scope["path"].split("/")[-1], host.decode("ascii"))
        self.inspection_code = None
        local = self.scope["client"][0] == "127.0.0.1" and host.split(b":")[0] in (
            b"localhost", b"127.0.0.1"
        )
        self.local = local
        self.catalog = None
        if self.control and not local:
            await self.send(text_data='{"pair":true}')
        else:
            self.join()

    def control_snapshot(self, state):
        inspections = room.inspections
        if inspections.uid:
            url = room.inspection_url if self.local and room.inspection_url else f"http://{self.host}/inspection"
            state["invitation"] = invitation(url, inspections.code)
        state["live"] = room.live.status(room.tournament.event)
        if self.local:
            saved = room.tournament.store.codes.get(room.tournament.event)
            state["venue"] = dict(savedCode=saved[0] if saved else None, origin=PLATFORM, busy=room.transferring, live=bool(state["live"]),
                                  platforms=venue_transfer.platform_choices(PLATFORM),
                                  catalog=self.catalog if not state["event"] else None,
                                  link=(room.tournament.event or {}).get("platform"))
        if self.local and room.folder and not room.tournament.event:
            state["folder"] = dict(path=str(room.folder), fixed=bool(storage.override),
                                   default=room.folder == storage.default)

    async def authenticate(self, cmd):
        if self.writer is None:
            if not secrets.compare_digest(str(cmd.get("code")), LAN_CODE):
                await asyncio.sleep(1)
                raise ValueError("Incorrect pairing code")
            self.join()
            return True
        if self.inspector:
            if "code" in cmd:
                if not room.inspections.paired(cmd["code"]):
                    await asyncio.sleep(1)
                    raise ValueError("Incorrect inspection pairing code.")
                self.inspection_code = cmd["code"]
                self.updated.set()
                return True
            require(room.inspections.paired(self.inspection_code), "Pair this inspector first.")
        return False

    async def adapter_command(self, cmd):
        tournament = room.tournament
        if cmd.get("action") == "live":
            require(self.local, "Manage synchronization on the venue PC.")
            if cmd["operation"] == "retry":
                room.live.command(tournament.event, cmd, PLATFORM)
            else:
                replacement = LiveSync()
                replacement.command(tournament.event, cmd, PLATFORM)
                if cmd["operation"] == "disconnect":
                    tournament.store.codes.pause(tournament.event)
                room.live.detached = True
                room.live = replacement
            room.notify()
            return True
        if cmd.get("action") == "venue":
            require(not room.live.uid, "Disconnect live sync before a manual transfer.")
            require(self.local, "Use Control on the venue server computer.")
            room.transferring = True
            self.catalog = None
            room.notify()
            try:
                self.catalog = await venue_transfer.transfer(tournament, cmd, PLATFORM)
            finally:
                room.transferring = False
                room.notify()
            return True
        if cmd.get("action") in ("view_folder", "choose_folder", "default_folder"):
            require(self.local, "Manage folders on the server computer.")
            try:
                await room.folder_command(cmd)
            except OSError as error:
                raise ValueError(f"Cannot access the events folder: {error}") from error
            return True
        return False


async def lifecycle(scope, receive, send):
    await receive()
    database = storage.database()
    if database != ":memory:":
        room.folder = Path(database).resolve().parent
        room.folder.mkdir(parents=True, exist_ok=True)
    room.tournament = Tournament(database)
    room.notify()
    task = asyncio.create_task(room.clock())
    async def sync_loop():
        while True:
            await asyncio.sleep(0.5)
            if not room.transferring:
                await room.live.tick(room)
    worker = asyncio.create_task(sync_loop())
    await send({"type": "lifespan.startup.complete"})
    await receive()
    worker.cancel()
    task.cancel()
    with suppress(asyncio.CancelledError):
        await worker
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
    parser = argparse.ArgumentParser(description="ORCA Local tournament server")
    parser.add_argument("--lan", action=argparse.BooleanOptionalAction,
                        default=bool(getattr(sys, "frozen", False)),
                        help="Listen on all IPv4 interfaces (default in the standalone app)")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--database")
    parser.add_argument("--platform", type=venue_transfer.origin, default=PLATFORM)
    args = parser.parse_args()
    PLATFORM = args.platform
    storage = EventStorage(args.database)
    if not (DIST / "index.html").exists():
        parser.error("Run npm run build in ORCA_Shared first")
    print_display_links("ORCA Local", "localhost", args.port)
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
