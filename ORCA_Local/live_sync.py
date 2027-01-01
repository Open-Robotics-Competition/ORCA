"""Send only the latest committed public state. Use the event's own venue code."""
import asyncio
import logging
import time
from datetime import datetime, timezone

from orca_shared.events import require
import venue_transfer


class LiveSync:
    def __init__(self):
        self.uid = self.code = self.last = self.error = None
        self.sent = self.previous = None
        self.busy = self.detached = False
        self.retry_at = 0
        self.check_at = 0
        self.delay = 2

    def command(self, event, cmd, configured):
        link = (event or {}).get("platform")
        require(link and not link.get("revision"), "Use a downloaded event before publication.")
        operation = cmd["operation"]
        if operation == "disconnect":
            self.__init__()
            return
        require(link["origin"] in venue_transfer.platform_choices(configured),
                "Start the venue server with the original platform address.")
        if operation == "connect":
            code = venue_transfer.normalize_code(cmd["code"])
            self.__init__()
            self.uid, self.code = event["uid"], code
        else:
            require(operation == "retry" and self.uid == event["uid"])
        self.retry_at = self.check_at = 0
        self.sent = self.previous = None

    def status(self, event):
        if not self.uid or not event or event["uid"] != self.uid:
            return None
        return dict(last=self.last, error=self.error, busy=self.busy,
                    pending=self.sent != event["platform"].get("sequence"))

    async def push(self, tournament, notify):
        event = tournament.event
        if not self.uid:
            return
        if not event or event["uid"] != self.uid or event.get("platform", {}).get("revision"):
            self.__init__()
            return
        link = event["platform"]
        sequence = link.get("sequence", 0)
        now = time.monotonic()
        if now < self.retry_at or (self.sent == sequence and now < self.check_at):
            return
        final = bool((event.get("playoff") or {}).get("locked"))
        bundle = venue_transfer.submission(event, live=not final)
        heartbeat = bundle == self.previous and not self.error
        if heartbeat and now < self.check_at:
            self.sent = sequence
            return
        payload = dict(action="publish" if final else "live", bundle=bundle,
                       sequence=sequence, source=self.uid, target=link["target"], revision=0)
        if heartbeat:
            payload = dict(action="heartbeat", source=self.uid, target=link["target"])
        self.busy = True
        notify()
        try:
            response = await asyncio.to_thread(venue_transfer.request, link["origin"], self.code, payload)
            current = tournament.event
            if not current or current["uid"] != self.uid or current["platform"].get("revision"):
                return
            require(response["target"] == link["target"], "Unexpected event receipt.")
            self.check_at = time.monotonic() + 30
            if heartbeat:
                self.sent = sequence
                return
            if final:
                require(response["revision"] == 1 and response["status"] == "published",
                        "Check publication on the platform.")
                # Never restore a stale snapshot over a newer local edit.
                updated = dict(current, platform=dict(current["platform"], revision=1,
                               status="published", note=response["note"]))
                tournament.store.save(updated)
                tournament.event = updated
                tournament.saved = tournament.store.list()
                self.__init__()
                return
            require(response["sequence"] == sequence, "Unexpected live receipt.")
            if "expires" in response and self.uid and not self.detached:
                with tournament.store.db:
                    tournament.store.codes.remember(current, self.code, response["expires"])
            self.sent, self.previous = sequence, bundle
            self.last = datetime.now(timezone.utc).isoformat()
            self.error, self.delay = None, 2
        except (ValueError, TypeError, KeyError) as exc:
            self.error = str(exc) or "Invalid platform response."
            self.check_at = 0
            self.retry_at = time.monotonic() + self.delay
            self.delay = min(60, self.delay * 2)
        finally:
            self.busy = False
            notify()

    async def tick(self, room):
        try:
            await self.push(room.tournament, room.notify)
        except Exception:
            logging.exception("Live update failed")
            self.error = "Could not synchronize. Local play can continue."
            self.retry_at = time.monotonic() + 30
            room.notify()
