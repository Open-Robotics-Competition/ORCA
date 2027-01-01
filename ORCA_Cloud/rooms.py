"""Test fixture for the shared runtime with a manually advanced clock."""
import asyncio
import time
from copy import deepcopy
from pathlib import Path
from uuid import uuid4, UUID

from engine import Tournament
from orca_shared.runtime import Room as SharedRoom


class Host:
    def __init__(self, directory, now=time.monotonic):
        self.root = Path(directory)
        self.root.mkdir(parents=True, exist_ok=True)
        self.rooms = {}
        self.now = now

    def provision(self, metadata):
        key = uuid4()
        t = Tournament(self.root / f"{key}.sqlite3")
        try:
            t.apply(dict(metadata, action="new", run=t.match.run, stage=t.match.stage,
                         revision=t.match.revision), self.now())
        except Exception:
            t.store.db.close()
            raise
        self.rooms[key] = Room(t, self.now)
        return key

    def resume(self, key):
        if not isinstance(key, UUID) or key in self.rooms:
            raise ValueError("Invalid or already active room")
        path = self.root / f"{key}.sqlite3"
        if not path.is_file():
            raise KeyError(key)
        t = Tournament(path)
        if not t.event:
            t.store.db.close()
            raise ValueError("No active tournament")
        self.rooms[key] = Room(t, self.now)

    def connect(self, key, grants, view):
        # grants come from the trusted adapter, never from a display command.
        role = {"control": "operate", "inspection": "inspect", "info": "view",
                "field": "view", "queue": "view", "pit": "view"}.get(view)
        if not role or role not in grants.get(key, ()):
            raise PermissionError("No access to this display")
        return self.rooms[key].join(view)

    async def close(self):
        for room in self.rooms.values():
            room.timer.cancel()
            await asyncio.gather(room.timer, return_exceptions=True)
            for client in list(room.clients):
                client.disconnect()
            room.t.store.db.close()
        self.rooms.clear()


class Room(SharedRoom):
    def __init__(self, tournament, now):
        super().__init__()
        self.tournament = self.t = tournament
        self.now = now
        self.notify()
        self.timer = asyncio.create_task(self.clock())

    def join(self, view):
        client = Session(self, view)
        self.clients.add(client)
        self.notify()
        return client

    def tick(self):
        if self.t.advance(self.now()):
            self.notify()

    async def clock(self):
        while True:
            self.tick()
            await asyncio.sleep(.025)


class Session:
    def __init__(self, room, view):
        self.room = room
        self.view = view
        self.control = view == "control"
        self.updated = asyncio.Event()

    def disconnect(self):
        self.room.clients.discard(self)
        self.room.inspections.open.pop(self, None)
        self.room.notify()
        self.updated.set()

    def check(self):
        if self not in self.room.clients:
            raise PermissionError("Session closed")

    def snapshot(self):
        self.check()
        r = self.room
        r.tick()
        self.updated.clear()
        if self.view == "inspection":
            return deepcopy(r.inspections.snapshot(self,r.t.event,authenticated=True))
        state = r.t.display_snapshot(r.now(), self.view)
        if self.view == "control":
            state.pop("saved", None)
            state["controls"] = sum(c.view == "control" for c in r.clients)
        return deepcopy(state)

    async def send(self, command):
        self.check()
        r = self.room
        t = r.t
        cmd = deepcopy(command)
        action = cmd["action"]
        if self.view == "inspection":
            r.inspections.handle(self, t, cmd, r.now())
            r.notify()
            return
        if self.view != "control" or action in {
            "open", "close", "delete", "archive", "import", "new", "create",
            "finish_inspection", "view_folder", "choose_folder", "default_folder"
        }:
            raise PermissionError("Unavailable in this session")
        t.check(cmd)
        await r.execute(cmd)
