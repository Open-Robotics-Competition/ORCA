"""SQLite event records and portable qualification backups."""
import csv
import zipfile
import io
import json
import random
import re
import sqlite3
import string
import time
from datetime import date
from pathlib import Path
from uuid import uuid4

from orca_shared.games import LIMITS
from orca_shared.qualification import result

STATUSES = ("Not started", "Incomplete", "Passed")
OLD_STATUSES = {"Pending": "Not started", "Failed": "Incomplete", "Reinspection": "Incomplete"}
CHECK_COUNT = 12


def require(condition, message="Action unavailable at this stage."):
    if not condition:
        raise ValueError(message)


def text(value, length, optional=False):
    require(isinstance(value, str), "Expected text.")
    value = value.strip()
    require((optional or value) and len(value) <= length, f"Expected up to {length} characters.")
    return value


def inspection_checks(checks):
    require(isinstance(checks, list) and all(type(i) is int and 0 <= i < CHECK_COUNT for i in checks)
            and len(set(checks)) == len(checks), "Invalid inspection checklist.")
    return sorted(checks)


def robot(data):
    identity = text(data["id"], 7)
    require(re.fullmatch("[A-Za-z0-9]{1,5}-[0-9]", identity), "Team ID must contain 1 to 5 letters or digits, a hyphen and one digit, e.g. A-0 or SPACE-1.")
    status = data.get("status", "Not started")
    status = OLD_STATUSES.get(status, status)
    require(status in STATUSES, "Unknown inspection status.")
    row = dict(id=identity.upper(), team=text(data["team"], 30), name=text(data["name"], 15),
               status=status)
    if status == "Incomplete":
        row["checks"] = inspection_checks(data.get("checks", []))
    return row


def roster(rows):
    robots = [robot(row) for row in rows]
    require(len({r["id"] for r in robots}) == len(robots), "Duplicate Team ID in this event.")
    names = {}
    for r in robots:
        require(names.setdefault(r["id"].split("-")[0], r["team"]) == r["team"],
                "Robots with the same Team ID prefix must share a team name.")
    return robots


TEST_WORDS = Path(__file__).with_name("test_teams.txt").read_text(encoding="utf-8").split()


def samples(count, rng=None):
    require(type(count) == int and count >= 4, "At least four robots are required.")
    rng = rng or random.Random()
    words = TEST_WORDS.copy()
    rng.shuffle(words)
    used = set()
    rows = []
    while len(rows) < count:
        # Once the word bank is exhausted, retain the 35:15 ratio.
        roll = rng.randrange(100 if words else 50)
        if roll < 15:
            prefix = "".join(rng.choices(string.ascii_uppercase + string.digits, k=5))
        elif roll < 50:
            digits = rng.randint(2, 5)
            prefix = str(rng.randrange(10 ** (digits - 1), 10 ** digits))
        else:
            prefix = words.pop()
        if prefix in used:
            continue
        used.add(prefix)
        size = rng.randint(2, 3) if rng.random() < 0.30 else 1
        for digit in rng.sample(range(10), min(size, count - len(rows))):
            rows.append(dict(id=f"{prefix}-{digit}", team=f"Team {prefix}",
                             name=f"{prefix} Robot {digit}", status="Passed"))
    return roster(rows)


def metadata(data):
    require(data["game"] in LIMITS, "Choose a game.")
    return dict(name=text(data["name"], 100), game=data["game"],
                date=date.fromisoformat(data["date"]).isoformat(),
                location=text(data.get("location", ""), 150, True),
                description=text(data.get("description", ""), 2000, True),
                eventId=text(data.get("eventId", ""), 100, True))


def create(data):
    test = data.get("test") is True
    return dict(uid=uuid4().hex, **metadata(data), test=test,
                robots=[dict(r, status="Not started") for r in samples(data["count"])] if test else [],
                draft=None, metrics=None, schedule=[], active=None)


def backup(event):
    # Draft assignments never leave the server, even through a backup.
    return dict(version=1, event={k:v for k,v in event.items()
                                 if k not in ("draft", "metrics", "active", "platform")})


def validate_result(game, outcome):
    if outcome is None:
        return None
    scores = outcome["scores"]
    if scores is None:
        return dict(scores=None, red=int(outcome["red"]), blue=int(outcome["blue"]),
                    rp={s:int(outcome["rp"][s]) for s in ("red","blue")})
    limits = LIMITS[game]
    require(set(scores) == {"red","blue"})
    for values in scores.values():
        require(set(values) == set(limits), "Score fields do not match the selected game.")
        for key, value in values.items():
            require(type(value) == int and 0 <= value <= (limits[key] or 9999), "Invalid score.")
    for key in limits:
        if key.endswith("_owned"):
            require(sum(row[key] for row in scores.values()) <= 1, "Conflicting scale owners.")
    return result(game, scores)


def restore(bundle):
    require(bundle["version"] == 1, "Unsupported event backup version.")
    data = bundle["event"]
    event = create(dict(data, test=False))
    event["test"] = data.get("test") is True
    event["robots"] = roster(data["robots"])
    for m in data["schedule"]:
        ids = m["red"] + m["blue"]
        require(len(m["red"]) == len(m["blue"]) == 2 and len(set(ids)) == 4 and
                all(type(i) == int and 1 <= i <= len(event["robots"]) for i in ids)
                and all(type(i) == int and i in ids for i in m["surrogates"]), "Invalid match assignments.")
        event["schedule"].append(dict(red=m["red"], blue=m["blue"], surrogates=m["surrogates"],
                                      batch=int(m["batch"]), result=validate_result(event["game"], m["result"])))
    if data.get("playoff"):
        from orca_shared.playoffs import restore_playoff
        restore_playoff(event, data["playoff"])
    if "recent" in data:
        recent = data["recent"]
        require(isinstance(recent, list) and len(recent) <= 4 and all(
            isinstance(ref, list) and len(ref) == 2 and type(ref[0]) in (int, str)
            and type(ref[1]) is int for ref in recent), "Invalid recent matches.")
        event["recent"] = recent
    return event


def legacy(data):
    """Import the desktop CSV pair, assigning provisional IDs when none exist."""
    def rows(key):
        return csv.DictReader(io.StringIO(data[key].lstrip("\ufeff")))

    robots, numbers, schedule = [], {}, []
    for i, row in enumerate(rows("teamsText"), 1):
        require(row["eventID"] not in numbers, "Duplicate legacy event ID.")
        numbers[row["eventID"]] = i
        robots.append(dict(id=row.get("robotID") or f"L{i:04}-1",
                           team=row["name"], name=row.get("robotName") or f"Robot {i}",
                           status=row.get("inspection") or "Not started"))
    require(robots, "Select the original team_list.txt.")
    for row in rows("scheduleText"):
        outcome = None
        if row["played"].lower() in ("true", "1"):
            scores = {}
            for side in ("red","blue"):
                raw = row.get(side + "_breakdown") or ""
                scores[side] = {k:int(v) for k,v in (item.split(":") for item in raw.split(";") if item)}
            outcome = dict(scores=scores if all(scores.values()) else None,
                           red=row["red_score"], blue=row["blue_score"],
                           rp=dict(red=row["red_rp"], blue=row["blue_rp"]))
        schedule.append(dict(red=[numbers[row["red_team_1"]], numbers[row["red_team_2"]]],
                             blue=[numbers[row["blue_team_1"]], numbers[row["blue_team_2"]]],
                             surrogates=[numbers[i] for i in row["surrogate_team_ids"].split(";") if i],
                             batch=row["batch"] or 0, result=outcome))
    return restore(dict(version=1, event=dict(data, robots=robots, schedule=schedule)))


def desktop_zip(event):
    """Compatibility export for the desktop CSV reader. Never include a draft."""
    require(event["schedule"], "Finalize the schedule before exporting assignments.")
    teams, matches = io.StringIO(), io.StringIO()
    writer = csv.writer(teams)
    writer.writerow(["eventID", "name", "bestSoloScore", "robotID", "robotName", "inspection"])
    for n, r in enumerate(event["robots"], 1):
        writer.writerow([n, r["team"], 0, r["id"], r["name"], r["status"]])
    writer = csv.writer(matches)
    writer.writerow(["match_number", "match_type", "batch", "red_team_1", "red_team_2",
                     "blue_team_1", "blue_team_2", "surrogate_team_ids", "red_score", "blue_score",
                     "red_rp", "blue_rp", "played", "red_breakdown", "blue_breakdown"])
    for n, m in enumerate(event["schedule"], 1):
        outcome = m["result"]
        totals, breakdowns = [-1]*4, ["", ""]
        if outcome:
            totals = [outcome["red"], outcome["blue"], outcome["rp"]["red"], outcome["rp"]["blue"]]
            if outcome["scores"]:
                breakdowns = [";".join(f"{k}:{v}" for k,v in outcome["scores"][side].items())
                              for side in ("red","blue")]
        writer.writerow([n, "Q", m["batch"], *m["red"], *m["blue"],
                         ";".join(map(str, m["surrogates"])), *totals, bool(outcome), *breakdowns])
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("team_list.txt", teams.getvalue())
        archive.writestr("schedule.txt", matches.getvalue())
    return buffer.getvalue()


class Store:
    def __init__(self, path):
        from orca_shared.venue_cache import VenueCache
        self.db = sqlite3.connect(path)
        self.codes = VenueCache(self.db)
        self.db.execute("CREATE TABLE IF NOT EXISTS events (uid TEXT PRIMARY KEY, body TEXT, updated INTEGER)")
        self.db.execute("CREATE TABLE IF NOT EXISTS archived (uid TEXT PRIMARY KEY)")
        self.db.execute("CREATE TABLE IF NOT EXISTS current (slot INTEGER PRIMARY KEY, uid TEXT)")

    def load(self, uid=None):
        if uid is None:
            row = self.db.execute("SELECT uid FROM current").fetchone()
            if not row or not row[0]:
                return None
            uid = row[0]
        row = self.db.execute("SELECT body FROM events WHERE uid=?", (uid,)).fetchone()
        require(row, "Event not found.")
        event = json.loads(row[0])
        for r in event["robots"]:
            r["status"] = OLD_STATUSES.get(r["status"], r["status"])
        return event

    def delete(self, uid):
        with self.db:
            self.codes.forget(uid)
            require(self.db.execute("DELETE FROM events WHERE uid=?", (uid,)).rowcount,
                    "Event not found.")
            self.db.execute("DELETE FROM archived WHERE uid=?", (uid,))

    def archive(self, uid, archived):
        self.load(uid)
        with self.db:
            if archived:
                self.db.execute("INSERT OR IGNORE INTO archived VALUES (?)", (uid,))
            else:
                self.db.execute("DELETE FROM archived WHERE uid=?", (uid,))

    def list(self):
        return [dict(uid=u, name=n, date=d, game=g, test=bool(t), archived=bool(a)) for u,n,d,g,t,a in self.db.execute(
            """SELECT uid,json_extract(body,'$.name'),json_extract(body,'$.date'),
               json_extract(body,'$.game'),json_extract(body,'$.test'),
               uid IN (SELECT uid FROM archived) FROM events ORDER BY updated DESC""")]

    def save(self, event, *, credential=None):
        uid = event and event["uid"]
        with self.db:
            if event:
                link = event.get("platform")
                if credential:
                    self.codes.remember(event, *credential)
                elif link and link.get("revision"):
                    self.codes.forget(uid)
                if link and not link.get("revision"):
                    event["platform"] = dict(link, sequence=link.get("sequence", 0) + 1)
                self.db.execute("INSERT OR REPLACE INTO events VALUES (?,?,?)",
                                (uid, json.dumps(event), time.time_ns()))
            self.db.execute("INSERT OR REPLACE INTO current VALUES (1,?)", (uid,))
