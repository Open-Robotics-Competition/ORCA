import json
import tempfile
import unittest
from pathlib import Path

from events import backup, restore, roster, samples
from qualification import generate
from tournament import Tournament


class EventTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "test.db"
        self.start()

    def start(self):
        self.t = Tournament(self.path)
        self.addCleanup(self.t.store.db.close)

    def send(self, action, generated=None, **kwargs):
        state = self.t.match.snapshot(0, True)
        self.t.apply(dict(state, action=action, **kwargs), 0, generated)

    def setup_schedule(self, test=True):
        self.send("new", name="Local", date="2026-01-01", game="LIFTOFF", test=test, count=7)
        if not test:
            self.send("roster", robots=samples(7))
        self.send("generate", generate(samples(7), "Standard", 3, 5, 42))
        for control in (False, True):
            event = self.t.snapshot(0, control)["event"]
            self.assertNotIn("draft", event)
            self.assertEqual(event["schedule"], [])
            self.assertNotIn("non_surrogate_matches", json.dumps(event))
        self.assertNotIn("draft", backup(self.t.event)["event"])
        self.send("finalize")

    def test_identifiers(self):
        r = dict(id="space-0", name="A"*15, team="B"*30)
        self.assertEqual(roster([r, dict(r,id="SPACE-9")])[0]["id"], "SPACE-0")
        for bad in [dict(r,id="SPACE-0"),dict(r,id="ABC-1"),dict(r,id="SPACE-11"),
                    dict(r,id="SPACE-2",name="b"*16),dict(r,id="ABCDE-0",team="b"*31)]:
            with self.assertRaises(ValueError):
                roster([r,bad])

    def test_event(self):
        self.setup_schedule()
        self.send("inspect", id="TEAMA-1", status="Failed")
        self.assertNotIn("status",self.t.snapshot(0,False)["event"]["robots"][0])
        self.send("run", number=1)
        self.send("simulate")
        self.send("post")
        planned = self.t.snapshot(0,False)["lineup"]
        self.send("save")
        table = self.t.snapshot(0,False)["event"]["rankings"]
        for r in planned["blue"]:
            self.assertEqual(r["newRank"], next(x["rank"] for x in table if
                self.t.event["robots"][x["number"]-1]["id"] == r["id"]))
        self.send("correct", number=1)
        with self.assertRaises(ValueError):
            self.send("reset")
        self.send("set",key="goal",side="blue",value=4)
        self.send("save")
        self.send("remaining")
        self.start()
        self.assertEqual(self.t.event["schedule"][0]["result"]["scores"]["blue"]["goal"],4)
        self.assertTrue(all(r["matches_played"] == 3 for r in self.t.snapshot(0,True)["event"]["rankings"]))
        clone = restore(backup(self.t.event))
        self.assertEqual(clone["schedule"], self.t.event["schedule"])
        self.assertEqual(clone["robots"][0]["status"],"Failed")

    def test_official_isolation(self):
        self.setup_schedule(False)
        initial = backup(self.t.event)
        self.send("create",game="OVERLOAD")
        self.send("simulate")
        self.send("exit")
        self.assertEqual(initial,backup(self.t.event))
        with self.assertRaises(ValueError):
            self.send("remaining")
        self.send("run",number=1)
        self.send("start")
        self.start()
        self.assertEqual(self.t.match.stage,"calculating")
        for action in ["simulate","create","close"]:
            with self.assertRaises(ValueError):
                self.send(action,game="OVERLOAD")
        self.send("save")
        self.send("close")
        self.send("open",uid=self.t.saved[0]["uid"])
        self.assertIsNotNone(self.t.event["schedule"][0]["result"])

    def test_round_robin(self):
        rows, stats = generate(samples(16), "Round-robin",1,3,42)
        self.assertEqual(len(rows),60)
        self.assertEqual(stats["minimum"],15)
        self.assertEqual(stats["repeat_partner_cases"],0)
