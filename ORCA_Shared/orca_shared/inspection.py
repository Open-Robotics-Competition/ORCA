"""Event-specific inspection access and transient checklist ownership."""
import secrets
from functools import lru_cache

import segno

from orca_shared.events import require


@lru_cache(maxsize=8)
def invitation(url, code):
    link = f"{url}#{code}"
    return dict(url=url, code=code, qr=segno.make_qr(link).png_data_uri(scale=6))


class Inspections:
    def __init__(self):
        self.uid = self.code = None
        self.open = {}  # Connected display -> robot ID, never written to disk.

    def refresh(self, event):
        uid = event["uid"] if event and not event["draft"] and not event["schedule"] else None
        if uid != self.uid:
            self.open.clear()
            self.uid = uid
            self.code = f"{secrets.randbelow(100_000_000):08d}" if uid else None
        if self.open:
            ids = {robot["id"] for robot in event["robots"]}
            self.open = {client: rid for client, rid in self.open.items() if rid in ids}

    def paired(self, code):
        return bool(self.code and isinstance(code, str) and code.isascii()
                    and secrets.compare_digest(self.code, code))

    def release(self, identity):
        self.open = {client: rid for client, rid in self.open.items() if rid != identity}

    def handle(self, client, tournament, cmd, now):
        require(self.uid and cmd.get("uid") == self.uid, "Inspection phase has changed.")
        action = cmd["action"]
        if action == "cancel_inspection":
            self.open.pop(client, None)
            return
        identity = cmd["id"]
        require(isinstance(identity, str))
        if action == "begin_inspection":
            require(not tournament.generation)
            require(any(r["id"] == identity for r in tournament.event["robots"]), "Robot unavailable.")
            require(identity not in self.open.values(), "Another inspector has this robot open.")
            self.open[client] = identity
            return
        require(action == "finish_inspection" and self.open.get(client) == identity,
                "Reopen the robot to inspect it.")
        # Unrelated robot submissions must not invalidate this inspector's form.
        tournament.advance(now)
        match = tournament.match
        tournament.apply(dict(cmd, run=match.run, stage=match.stage, revision=match.revision), now)
        self.open.pop(client)

    def snapshot(self, client, event, *, authenticated=False):
        if not self.uid:
            return dict(stage="idle", event=None)
        if not authenticated and not self.paired(client.inspection_code):
            return dict(pair=True)
        return dict(stage="idle", event=dict(uid=self.uid, name=event["name"], game=event["game"],
                    robots=event["robots"]), inspecting=self.open.get(client),
                    inProgress=list(self.open.values()))
