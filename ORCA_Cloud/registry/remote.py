"""One active runtime per event on a single ASGI process."""
import asyncio
import logging
import time
from copy import deepcopy

from channels.db import database_sync_to_async
from django.db import transaction

from .hosting import access, authorized, save_public
from .models import HostedEvent
from engine import Tournament
from orca_shared.events import require
from orca_shared.match import DURATION
from orca_shared.runtime import Room, Display
from orca_shared.projection import submission

rooms = {}
log = logging.getLogger(__name__)


class SnapshotStore:
    """Stage mutations until the room commits them in the registry."""
    def __init__(self, state):
        self.state = state

    def load(self):
        return deepcopy(self.state)

    def list(self):
        return []

    def save(self, event):
        self.state = event


@database_sync_to_async
@transaction.atomic
def persist(pk, generation, serial, state, refresh, final):
    host = HostedEvent.objects.select_for_update().get(
        pk=pk, generation=generation, active=True, serial=serial)
    host.state = state
    host.serial += 1
    if final:
        save_public(host, False)
        host.active = False
    elif refresh and not host.base:
        save_public(host, True)
    host.save(update_fields=["state", "serial", "active"])
    return host.serial


class HostedRoom(Room):
    def __init__(self, host):
        super().__init__()
        self.host = host
        self.tournament = Tournament(store=SnapshotStore(host.state))
        self.lock = asyncio.Lock()
        self.closed = self.saving = False
        self.recovering = False
        active = host.state.get("active") or {}
        if active.get("stage") in ("running", "countdown"):
            self.recovering = True
            left = active.get("deadline", 0) - time.time()
            if left > 0:
                m = self.tournament.match
                m.start = time.monotonic() + left - DURATION
                m.stage = "countdown" if left > DURATION else "running"
        self.timer = asyncio.create_task(self.clock())
        self.notify()

    def notify(self):
        if not self.saving and not self.closed:
            super().notify()

    async def commit(self):
        event = self.tournament.event
        if event == self.host.state:
            return self.notify()
        state = deepcopy(event)
        m = self.tournament.match
        if state.get("active") and m.stage in ("running", "countdown"):
            state["active"]["deadline"] = time.time() + m.start + DURATION - time.monotonic()
        final = bool((state.get("playoff") or {}).get("locked"))
        refresh = submission(state, live=True) != submission(self.host.state, live=True)
        self.saving = True
        try:
            self.host.serial = await persist(self.host.pk, self.host.generation,
                self.host.serial, state, refresh, final)
            self.host.state = state
        except Exception:
            log.exception("Hosted state commit failed")
            await self.shutdown(1011)
            return
        finally:
            self.saving = False
        if m.stage in ("idle", "preview", "results"):
            self.recovering = False
        if final:
            await self.shutdown(4001)
        else:
            self.notify()

    async def shutdown(self, code):
        self.closed = True
        self.timer.cancel()
        if rooms.get(self.host.pk) is self:
            rooms.pop(self.host.pk)
        await asyncio.gather(*(c.close(code=code) for c in list(self.clients)), return_exceptions=True)


@database_sync_to_async
def authenticate(public_id, role, cookies):
    host = HostedEvent.objects.select_related("event").filter(event__public_id=public_id).first()
    if host and authorized(host, role, cookies):
        return host


class RemoteDisplay(Display):
    async def connect(self):
        headers = dict(self.scope["headers"])
        host = headers.get(b"host", b"").decode("ascii")
        origin = headers.get(b"origin", b"").decode("ascii")
        protocol = "https" if self.scope["scheme"] == "wss" else "http"
        if origin != protocol + "://" + host:
            await self.close()
            return
        params = self.scope["url_route"]["kwargs"]
        role = params["role"]
        obj = await authenticate(params["public_id"], role, self.scope["cookies"])
        if not obj:
            await self.accept()
            await self.close(4003)
            return
        room = rooms.get(obj.pk)
        if room is None:
            room = rooms[obj.pk] = HostedRoom(obj)
        if room.closed or room.host.generation != obj.generation:
            await self.close()
            return
        self.origin = origin
        self.role = role
        self.invites = ([access(obj, r, origin) for r in ("inspection", "info")]
                        if role == "control" else [])
        await self.setup(room, role, host)
        if room.closed:
            await self.close(4001)
            return
        self.join()

    def inspection_snapshot(self):
        return self.room.inspections.snapshot(self, self.room.tournament.event, authenticated=True)

    def control_snapshot(self, state):
        state.pop("saved", None)
        if self.room.inspections.uid:
            state["invitation"] = self.invites[0]
        state["hosted"] = dict(invites=self.invites, correction=bool(self.room.host.base),
                               recovery=self.room.recovering)

    async def receive(self, **kwargs):
        async with self.room.lock:
            if not self.room.closed:
                await super().receive(**kwargs)

    async def authenticate(self, cmd):
        if self.room.recovering:
            t = self.room.tournament
            t.advance(time.monotonic())
            require(cmd.get("action") == "sync" or t.match.stage not in ("running","countdown"),
                    "Wait until the interrupted match reaches 0:00.")
        return False

    async def adapter_command(self, cmd):
        require(cmd["action"] not in {"open","close","delete","archive","import","new","roster",
                "details","reopen","venue","live","choose_folder","default_folder","view_folder"},
                "Use the event page to manage this tournament.")
        if cmd["action"] == "generate":
            require(type(cmd.get("iterations")) is int and 1 <= cmd["iterations"] <= 10000
                    and type(cmd.get("batches")) is int and 1 <= cmd["batches"] <= 100,
                    "Choose up to 100 batches and 10,000 iterations.")
        return False
