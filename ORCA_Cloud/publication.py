"""Private staging exercise. No network access or live library writes."""
import argparse
import json
import sqlite3
from uuid import UUID

from engine import events, playoffs, rankings


def preview(bundle, *, allow_test=False, live=False):
    try:
        raw = bundle["event"]
        if type(bundle["version"]) is not int or type(raw["test"]) is not bool or (raw["test"] and not allow_test):
            raise ValueError("Only official v1 backups are eligible")
        p = raw.get("playoff") or {}
        if raw.get("active") or (not live and not all(p[k] is True for k in ("locked", "started", "finalized"))):
            raise ValueError("Finalize the event first")
        e = events.restore(bundle)
        bracket = playoffs.view(e) if p else {}
        if live and p.get("locked"):
            raise ValueError("Submit finalized results via publication.")
        if not live and (not bracket["locked"] or not bracket["podium"]):
            raise ValueError("Incomplete bracket")
        # Reject legacy totals without a verifiable score breakdown for this prototype.
        if any(not row["result"]["scores"] for row in e["schedule"] if row["result"] or not live):
            raise ValueError("Qualification score breakdown required")
        if any(len(set(m["surrogates"])) != len(m["surrogates"]) for m in e["schedule"]):
            raise ValueError("Duplicate surrogate")
    except (KeyError, TypeError, AttributeError, IndexError, StopIteration, OverflowError) as exc:
        raise ValueError("Malformed or incomplete backup") from exc

    # Explicit output fields. Positions must stay one-based, including unassigned robots.
    from orca_shared.qualification.ratings import offensive_ratings
    ratings = offensive_ratings(tuple((*m[s], m["result"][s]) for m in e["schedule"] if m["result"] for s in ("red","blue")))
    table = rankings(e["robots"], e["schedule"])
    for row in table:
        row["opr"] = round(ratings[row["number"]], 2) if row["number"] < len(ratings) else 0
        row["average"] = round(row["total_score"] / max(1, row["matches_played"]), 2)
    data = dict(version=1, game=e["game"], date=e["date"], test=e["test"],
                robots=[r["id"] for r in e["robots"]],
                qualifications=[dict(red=m["red"], blue=m["blue"], surrogates=m["surrogates"],
                                     totals={k:m["result"][k] for k in ("red","blue","rp")} if m["result"] else None)
                                for m in e["schedule"]],
                standings=table,
                format={k:bracket[k] for k in ("kind","extended","bronze")} if bracket else {},
                alliances=bracket.get("pairs", []), podium=bracket.get("podium") or [],
                eliminations=[dict(red=m["red"], blue=m["blue"], sources=m["sources"], history=m["history"])
                              for m in bracket.get("rows", []) if m["history"]])
    if live:
        current = bundle.get("on_field")
        if current is not None:
            if (type(current) is not int or bracket or not 1 <= current <= len(e["schedule"])
                    or e["schedule"][current - 1]["result"] is not None):
                raise ValueError("Invalid on-field qualification match.")
            data["on_field"] = current
        data["podium"] = []
        data["captain"] = bracket.get("captain")
        data["selection"] = bool(bracket)
        if bracket.get("finalized"):
            data["diagram"] = {k:bracket[k] for k in
                ("count","kind","extended","bronze","pairs","started","rows")}
    return data


class Conflict(Exception):
    pass


class Staging:
    """Local test adapter. Target and grants supplied by trusted host code."""
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.execute("""CREATE TABLE IF NOT EXISTS revisions (
            target TEXT, revision INTEGER, request TEXT, body TEXT,
            PRIMARY KEY(target, revision), UNIQUE(target, request))""")

    def stage(self, target, grants, request, expected, bundle):
        if not isinstance(target, UUID) or "publish" not in grants.get(target, ()):
            raise PermissionError("No publication grant")
        if not isinstance(request, UUID) or type(expected) is not int or expected < 0:
            raise ValueError("Invalid request or revision")
        body = json.dumps(preview(bundle), sort_keys=True, allow_nan=False)
        key = str(target)
        with self.db as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT revision, body FROM revisions WHERE target=? AND request=?",
                             (key, str(request))).fetchone()
            if old:
                if old != (expected + 1, body):
                    raise Conflict("Request reused with different content or revision")
                return old[0]
            latest = db.execute("SELECT COALESCE(MAX(revision),0) FROM revisions WHERE target=?",
                                (key,)).fetchone()[0]
            if latest != expected:
                raise Conflict("Review the latest revision before submitting a correction")
            db.execute("INSERT INTO revisions VALUES (?,?,?,?)",
                       (key, latest + 1, str(request), body))
            return latest + 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Preview a private result projection locally")
    parser.add_argument("backup")
    args = parser.parse_args()
    try:
        with open(args.backup, encoding="utf-8-sig") as stream:
            print(json.dumps(preview(json.load(stream)), indent=2))
    except (OSError, ValueError) as error:
        parser.error(str(error))
