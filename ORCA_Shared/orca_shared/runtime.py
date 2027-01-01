"""Shared room and display protocol. Adapters supply authorization and storage."""
import asyncio
import base64
import json
import sqlite3
import time
from contextlib import suppress

from channels.generic.websocket import AsyncWebsocketConsumer
from .events import backup, desktop_zip, require
from .inspection import Inspections
from .qualification import generate

VIEWS = ("field", "pit", "queue")


class Room:
    """One event and its connected displays."""
    transferring = False
    now = staticmethod(time.monotonic)

    def __init__(self):
        self.tournament = None
        self.clients = set()
        self.result_animations = True
        self.animation_started = None
        self.inspections = Inspections()
        self.inspection_url = None

    def notify(self):
        self.inspections.refresh(self.tournament.event)
        for client in self.clients:
            client.updated.set()

    async def commit(self):
        self.notify()

    async def execute(self, cmd):
        tournament = self.tournament
        generated = None
        if cmd.get("action") == "generate":
            event = tournament.event
            require(event and not event["schedule"] and tournament.match.stage == "idle")
            require(len(event["robots"]) >= 4, "At least four robots are required.")
            generated = await self.generate_schedule(event["robots"], cmd)
        tournament.apply(cmd, self.now(), generated)
        if cmd["action"] == "inspect":
            self.inspections.release(cmd["id"])
        elif cmd["action"] == "pass_all":
            self.inspections.open.clear()
        self.animation_started = self.now() if cmd["action"] == "post" and self.result_animations else None
        await self.commit()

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



class Display(AsyncWebsocketConsumer):
    async def setup(self, room, role, host):
        self.room = room
        self.host = host
        self.control = role == "control"
        self.inspector = role == "inspection"
        self.view = "control" if self.control else "info"
        self.updated = asyncio.Event()
        self.last_seq = 0
        self.writer = None
        await self.accept()

    def inspection_snapshot(self):
        return self.room.inspections.snapshot(self, self.room.tournament.event)

    def control_snapshot(self, state):
        pass

    async def adapter_command(self, cmd):
        return False

    def join(self):
        room = self.room
        room.clients.add(self)
        self.writer = asyncio.create_task(self.publish())
        room.notify()

    async def publish(self):
        room = self.room
        # Coalesce updates for slow clients without holding up the clock.
        while True:
            await self.updated.wait()
            self.updated.clear()
            inspections = room.inspections
            if self.inspector:
                state = self.inspection_snapshot()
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
                    state["inProgress"] = list(inspections.open.values())
                    state["inspecting"] = inspections.open.get(self)
                state["controls"] = sum(c.control for c in room.clients)
                self.control_snapshot(state)
            await self.send(text_data=json.dumps(state))

    async def disconnect(self, code):
        if not hasattr(self, "room"):
            return
        room = self.room
        room.clients.discard(self)
        room.inspections.open.pop(self, None)
        if getattr(self, "writer", None):
            self.writer.cancel()
            with suppress(asyncio.CancelledError, OSError):
                await self.writer
            room.notify()

    async def receive(self, text_data=None, bytes_data=None):
        room = self.room
        try:
            cmd = json.loads(text_data or "")
            if not isinstance(cmd, dict):
                raise ValueError("Invalid command")
            if await self.authenticate(cmd):
                return
            if cmd.get("action") == "sync":
                if not self.control and not self.inspector and "view" in cmd:
                    require(cmd["view"] in ("info", *VIEWS))
                    self.view = cmd["view"]
                self.updated.set()
                return
            if (self.inspector or self.control) and cmd.get("action") in (
                    "begin_inspection", "cancel_inspection", "finish_inspection"):
                room.inspections.handle(self, room.tournament, cmd, time.monotonic())
                await room.commit()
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
            require(not room.transferring, "A venue transfer is in progress.")
            if await self.adapter_command(cmd):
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
            await room.execute(cmd)
        except (TypeError, ValueError, LookupError, AttributeError, RecursionError, sqlite3.Error) as error:
            self.updated.set()
            await self.send(text_data=json.dumps({"error": str(error)}))
