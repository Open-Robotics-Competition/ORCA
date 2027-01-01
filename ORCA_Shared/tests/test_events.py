import json
import random
from collections import Counter
import io
import zipfile
import tempfile
import unittest
from pathlib import Path

from orca_shared.events import TEST_WORDS, backup, desktop_zip, legacy, restore, roster, samples
from orca_shared.qualification import generate
from orca_shared.qualification.ratings import offensive_ratings
from orca_shared.tournament import Tournament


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

    def test_delete_saved_event(self):
        for archived in (False, True):
            self.send("new", name="Local", date="2026-01-01", game="LIFTOFF", test=True, count=7)
            uid = self.t.event["uid"]
            with self.assertRaises(ValueError):
                self.send("delete", uid=uid, confirmed=True)
            self.send("close")
            self.send("archive", uid=uid, archived=archived)
            with self.assertRaises(ValueError):
                self.send("delete", uid=uid)
            self.assertEqual(len(self.t.saved), 1)
            self.send("delete", uid=uid, confirmed=True)
            self.start()
            self.assertFalse(self.t.saved)
            self.assertFalse(self.t.store.db.execute("SELECT uid FROM archived").fetchall())

    def test_generated_rosters(self):
        rng = random.Random(84)
        words = set(TEST_WORDS)
        self.assertEqual(len(words), len(TEST_WORDS))
        for word in words:
            self.assertRegex(word, r"^[A-Z]{3,5}$")
        totals = Counter()
        for count in range(4, 204):
            robots = samples(count, rng)
            self.assertEqual(len({r["id"] for r in robots}), count)
            sizes = Counter()
            for robot in robots:
                prefix, digit = robot["id"].split("-")
                self.assertEqual(robot["team"], f"Team {prefix}")
                self.assertEqual(robot["name"], f"{prefix} Robot {digit}")
                self.assertEqual(robot["status"], "Passed")
                sizes[prefix] += 1
            for prefix, size in sizes.items():
                self.assertIn(size, (1, 2, 3))
                totals["teams"] += 1
                totals["multiple"] += size > 1
                if prefix in words:
                    totals["word"] += 1
                elif prefix.isdigit():
                    self.assertIn(len(prefix), range(2, 6))
                    totals["number"] += 1
                else:
                    self.assertRegex(prefix, r"^[A-Z0-9]{5}$")
                    totals["random"] += 1
        for key, rate in dict(word=.50, number=.35, random=.15, multiple=.30).items():
            self.assertAlmostEqual(totals[key] / totals["teams"], rate, delta=.02)

    def test_generation_progress(self):
        for mode in ("Standard", "Round-robin"):
            completed = []
            args = (samples(8), mode, 2, 5, 42)
            self.assertEqual(generate(*args, progress=completed.append), generate(*args))
            self.assertEqual(completed, [1, 2, 3, 4, 5])

    def setup_schedule(self, test=True):
        self.send("new", name="Local", date="2026-01-01", game="LIFTOFF", test=test, count=7)
        if not test:
            self.send("roster", robots=samples(7))
        self.send("pass_all")
        self.send("generate", generate(self.t.event["robots"], "Standard", 3, 5, 42))
        for control in (False, True):
            event = self.t.snapshot(0, control)["event"]
            self.assertNotIn("draft", event)
            self.assertEqual(event["schedule"], [])
            self.assertNotIn("non_surrogate_matches", json.dumps(event))
        self.assertNotIn("draft", backup(self.t.event)["event"])
        self.send("finalize")

    def test_ratings(self):
        self.assertEqual(offensive_ratings(((1,2,20),)), (0,10,10))
        self.assertEqual(offensive_ratings(((1,2,28),(1,2,32),(1,3,40),(2,3,50))), (0,10,20,30))

    def test_posted_queue_result(self):
        self.setup_schedule()
        self.send("run", number=2)
        self.send("simulate")
        self.assertNotIn("posted", self.t.display_snapshot(0, "queue"))
        self.send("post")
        queue = self.t.display_snapshot(0, "queue")
        self.assertEqual(queue["posted"]["label"], "Q2")
        self.assertEqual(queue["recent"], [])
        self.assertIsNone(queue["event"]["schedule"][1]["result"])
        self.send("edit")
        self.assertNotIn("posted", self.t.display_snapshot(0, "queue"))
        self.send("post")
        self.send("save")
        saved = self.t.display_snapshot(0, "queue")
        self.assertNotIn("posted", saved)
        self.assertEqual(saved["recent"], [queue["posted"]])

    def test_display_save_order(self):
        self.setup_schedule()
        preview = self.t.display_snapshot(0, "field")
        self.assertEqual((preview["stage"], preview["number"]), ("preview", 1))
        for n in (3, 1):
            self.send("run", number=n)
            self.send("simulate")
            self.send("save")
        self.start()
        held = self.t.display_snapshot(0, "field")
        self.assertEqual((held["stage"], held["number"]), ("results", 1))
        self.assertEqual(self.t.match.stage, "idle")
        self.assertIsNone(self.t.number)
        recent = self.t.display_snapshot(0, "queue")["recent"]
        self.assertEqual([m["label"] for m in recent], ["Q1", "Q3"])
        self.assertTrue(recent[0]["blue"]["points"])
        self.assertEqual(restore(backup(self.t.event))["recent"], [[1,1],[3,1]])

    def test_identifiers(self):
        r = dict(id="space-0", name="A"*15, team="B"*30)
        self.assertEqual(roster([r, dict(r,id="SPACE-9")])[0]["id"], "SPACE-0")
        for prefix in ("a", "12", "ABC", "Z123", "SPACE"):
            first = dict(r, id=prefix+"-0")
            second = dict(r, id=prefix.upper()+"-9")
            self.assertEqual(roster([first, second])[0]["id"], prefix.upper()+"-0")
            with self.assertRaises(ValueError):
                roster([first, dict(second, team="Other")])
        for bad in [dict(r,id="SPACE-0"),dict(r,id="-1"),dict(r,id="ABCDEF-1"),dict(r,id="A!-1"),dict(r,id="SPACE-11"),
                    dict(r,id="SPACE-2",name="b"*16),dict(r,id="ABCDE-0",team="b"*31)]:
            with self.assertRaises(ValueError):
                roster([r,bad])

    def test_inspections(self):
        robots = samples(7)
        for i,status in zip([0,3,6],["Incomplete","Not started","Incomplete"]):
            robots[i]["status"] = status
        for mode in ["Standard","Round-robin"]:
            rows,_ = generate(robots, mode, 1, 3, 42)
            for m in rows:
                self.assertEqual(set(m["red"] + m["blue"]), {2,3,5,6})
        with self.assertRaises(ValueError):
            generate(robots[:5],"Standard",1,1)

    def test_event(self):
        self.setup_schedule()
        self.send("inspect", id=self.t.event["robots"][0]["id"], status="Incomplete")
        robot = self.t.snapshot(0,False)["event"]["robots"][0]
        self.assertEqual(robot["status"], "Incomplete")
        self.assertEqual(set(robot), {"id", "team", "name", "status"})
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
        self.assertEqual(clone["robots"][0]["status"],"Incomplete")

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

    def test_legacy_and_archive(self):
        event = legacy(dict(name="Desktop", game="LIFTOFF", date="2026-12-28",
            teamsText="eventID,name\n0,Zero\n1,One\n2,Two\n3,Three",
            scheduleText="red_team_1,red_team_2,blue_team_1,blue_team_2,batch,surrogate_team_ids,played\n0,1,2,3,1,,False"))
        self.assertEqual(event["schedule"][0]["red"], [1,2])
        self.send("import", bundle=backup(event))
        self.send("close")
        uid = self.t.saved[0]["uid"]
        self.send("archive", uid=uid, archived=True)
        self.start()
        self.assertTrue(self.t.saved[0]["archived"])
        self.send("archive", uid=uid, archived=False)
        self.send("open",uid=uid)
        self.assertEqual(self.t.event["robots"][0]["id"],"L0001-1")

    def test_rank_changes_and_official_timer(self):
        self.setup_schedule(False)
        self.send("run",number=1)
        self.send("start")
        self.t.advance(2)
        self.t.apply(dict(self.t.match.snapshot(2,True), action="adjust", side="blue",key="goal",value=1),2)
        self.t.advance(122)
        self.assertIsNone(self.t.snapshot(122,False)["scores"])
        self.send("post")
        lineup = self.t.snapshot(122,False)["lineup"]
        self.assertEqual(sorted(r["newRank"] for r in lineup["blue"]),[1,2])
        self.send("save")
        self.start()
        self.assertEqual(self.t.event["schedule"][0]["result"]["blue"],3)

    def test_desktop_round_trip(self):
        self.setup_schedule()
        self.send("remaining")
        with zipfile.ZipFile(io.BytesIO(desktop_zip(self.t.event))) as archive:
            event = legacy(dict(name="Restored", game="LIFTOFF", date="2026-12-28",
                                teamsText=archive.read("team_list.txt").decode(),
                                scheduleText=archive.read("schedule.txt").decode()))
        self.assertEqual(event["robots"], self.t.event["robots"])
        self.assertEqual(event["schedule"], self.t.event["schedule"])
