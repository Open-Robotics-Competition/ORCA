"""Standalone practice session. Callers supply monotonic seconds."""
import random
from uuid import uuid4

from games import LIMITS, blank, summarize

COUNTDOWN = 1.5
DURATION = 120


class Practice:
    def __init__(self):
        self.game = "LIFTOFF"
        self.stage = "idle"
        self.run = uuid4().hex
        self.start = None
        self.scores = blank(self.game)
        self.revision = 0

    def advance(self, now):
        before = self.stage
        if self.stage == "countdown" and now >= self.start:
            self.stage = "running"
        if self.stage == "running" and now >= self.start + DURATION:
            self.stage = "calculating"
        if before != self.stage:
            self.revision += 1
            return True
        return False

    def reset(self, stage):
        self.stage = stage
        self.start = None
        self.run = uuid4().hex
        self.scores = blank(self.game)

    def edit(self, cmd):
        side, key = cmd.get("side"), cmd.get("key")
        limits = LIMITS[self.game]
        if key not in limits:
            raise ValueError("Unknown score field")
        if key.endswith("_owned"):
            if side not in ("red", "blue", "neutral"):
                raise ValueError("Unknown owner")
            for team, row in self.scores.items():
                row[key] = int(team == side)
            return
        if side not in self.scores:
            raise ValueError("Choose an alliance")
        row = self.scores[side]
        value = cmd.get("value")
        if cmd["action"] == "adjust":
            if type(value) is not int or value not in (-1, 1):
                raise ValueError("Invalid increment")
            value = max(0, row[key] + value)
        maximum = limits[key] if limits[key] is not None else 9999
        if type(value) is not int or not 0 <= value <= maximum:
            raise ValueError(f"Enter a whole number from 0 to {maximum}")
        row[key] = value

    def apply(self, cmd, now):
        self.advance(now)
        action = cmd.get("action")
        # Relative changes commute within one stage. Absolute edits need a fresh view.
        if (cmd.get("run") != self.run or cmd.get("stage") != self.stage or
                (action != "adjust" and cmd.get("revision") != self.revision)):
            raise ValueError("The match changed. Check the current display and try again.")
        if action == "create" and self.stage == "idle":
            if cmd.get("game") not in LIMITS:
                raise ValueError("Choose a game")
            self.game = cmd["game"]
            self.reset("preview")
        elif action == "start" and self.stage == "preview":
            self.start = now + COUNTDOWN
            self.stage = "countdown"
        elif action == "reset" and self.stage != "idle":
            self.reset("preview")
        elif action == "exit" and self.stage in ("preview", "calculating", "results"):
            self.reset("idle")
        elif action == "end" and self.stage == "running":
            self.stage = "calculating"
        elif action == "post" and self.stage == "calculating":
            self.stage = "results"
        elif action == "edit" and self.stage == "results":
            self.stage = "calculating"
        elif action in ("adjust", "set") and self.stage in ("preview", "running", "calculating"):
            self.edit(cmd)
        elif action == "simulate" and self.stage in ("preview", "running"):
            for side in self.scores:
                for key, limit in LIMITS[self.game].items():
                    if not key.endswith("_owned"):
                        bound = limit or (2 if "foul" in key else 40)
                        self.edit(dict(action="set", side=side, key=key, value=random.randint(0, bound)))
            for key in LIMITS[self.game]:
                if key.endswith("_owned"):
                    self.edit(dict(key=key, side=random.choice(["red", "blue", "neutral"])))
            self.stage = "calculating"
        else:
            raise ValueError("Action unavailable at this stage")
        self.revision += 1

    def snapshot(self, now, control):
        visible = control or self.stage in ("running", "results")
        return dict(stage=self.stage, game=self.game, run=self.run, revision=self.revision,
                    duration=DURATION, untilStart=None if self.start is None else self.start - now,
                    scores=summarize(self.game, self.scores) if visible else None)
