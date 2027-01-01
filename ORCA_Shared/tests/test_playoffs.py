import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from copy import deepcopy

from orca_shared.events import backup, restore
from orca_shared.qualification import generate
from orca_shared.tournament import Tournament
from orca_shared.playoffs import bracket, save, next_steps, progression


class PlayoffTests(unittest.TestCase):
    def setUp(self):
        self.t = Tournament(":memory:")
        self.addCleanup(self.t.store.db.close)
        self.send("new",name="Test",date="2026-12-01",game="LIFTOFF",test=True,count=16)
        self.send("pass_all")
        self.send("generate",generate(self.t.event["robots"],"Standard",1,1,42))
        self.send("finalize")
        self.send("remaining")

    def send(self, action, generated=None, **args):
        self.t.apply(dict(self.t.match.snapshot(0,True),action=action,**args),0,generated)

    def info(self):
        return self.t.snapshot(0,False)["event"]["playoff"]

    def start(self, count, double=False):
        for robot in self.t.event["robots"][2*count:]:
            self.send("inspect", id=robot["id"], status="Incomplete")
        self.send("select_alliances")
        self.assertEqual(self.info()["count"], count)
        for _ in range(count):
            self.send("accept",robot=self.info()["available"][0])
        self.send("finalize_alliances")
        self.send("configure",kind="double" if double else "single",extended=True,bronze=False)
        self.send("start_bracket")

    def test_automatic_alliance_count(self):
        self.send("close")
        self.send("new", name="Large", date="2026-12-01", game="OVERLOAD", test=True, count=18)
        self.send("pass_all")
        self.send("generate", generate(self.t.event["robots"], "Standard", 2, 1, 42))
        self.send("finalize")
        self.send("remaining")
        self.send("select_alliances")
        self.assertEqual(self.info()["count"], 8)
        self.send("cancel_selection")
        for robot in self.t.event["robots"][14:]:
            self.send("inspect", id=robot["id"], status="Incomplete")
        self.send("select_alliances")
        self.assertEqual(self.info()["count"], 7)

    def test_start_locks_selection(self):
        self.send("select_alliances")
        for _ in range(8):
            self.send("accept", robot=self.info()["available"][0])
        pairs = self.info()["pairs"]
        self.send("finalize_alliances")
        self.send("configure", kind="double", extended=False, bronze=False)
        self.send("cancel_bracket")
        self.assertFalse(self.info()["finalized"])
        self.assertEqual(self.info()["pairs"], pairs)
        self.assertEqual(restore(backup(self.t.event))["playoff"], self.t.event["playoff"])
        self.send("undo")
        self.assertEqual(self.info()["pairs"], pairs[:-1])
        self.send("accept", robot=pairs[-1][1])
        self.send("finalize_alliances")
        self.assertEqual(self.info()["kind"], "double")
        self.send("start_bracket")
        for action in ("cancel_bracket", "cancel_selection", "undo", "configure", "correct", "inspect"):
            with self.assertRaises(ValueError):
                self.send(action, number=1, id=self.t.event["robots"][0]["id"], status="Incomplete",
                          kind="single", extended=True, bronze=True)

    def test_selection(self):
        self.send("select_alliances")
        a,b = self.info()["available"][:2]
        self.send("decline",robot=a)
        with self.assertRaises(ValueError):
            self.send("accept",robot=a)
        self.send("accept",robot=b)
        self.assertEqual(self.info()["captain"],a)
        self.send("drop",robot=a)
        self.assertEqual(self.info()["count"], 8)
        self.assertEqual(restore(backup(self.t.event))["playoff"], self.t.event["playoff"])
        self.assertNotEqual(self.info()["captain"],a)
        self.send("undo")
        self.assertEqual(self.info()["count"], 8)
        self.assertEqual(self.info()["captain"],a)
        self.assertEqual(restore(backup(self.t.event))["playoff"],self.t.event["playoff"])

    def test_declines_force_ranked_pairs_and_undo(self):
        self.send("select_alliances")
        for _ in range(6):
            self.send("accept", robot=self.info()["available"][-1])
        before = self.info()
        captain = before["captain"]
        a, b, c = before["available"]
        self.send("decline", robot=c)
        self.send("decline", robot=a)
        self.assertEqual(self.info()["available"], [b])
        self.assertEqual(self.info()["pairs"], before["pairs"])
        self.send("decline", robot=b)
        self.assertEqual(self.info()["autoSeeds"], [7, 8])
        self.assertEqual(self.info()["pairs"], before["pairs"] + [[captain, a], [b, c]])
        self.assertTrue(self.info()["full"])
        self.send("undo")
        self.assertEqual(self.info()["pairs"], before["pairs"])
        self.assertEqual(self.info()["available"], [b])
        self.send("drop", robot=b)
        self.assertEqual(self.info()["pairs"][-1], [captain, a])
        self.assertTrue(self.info()["soloAvailable"])
        self.send("solo", robot=c)
        self.send("finalize_alliances")
        self.assertEqual(restore(backup(self.t.event))["playoff"], self.t.event["playoff"])

    def test_restore_withdrawal_after_last_decline(self):
        self.send("select_alliances")
        for _ in range(7):
            self.send("accept", robot=self.info()["available"][0])
        captain = self.info()["captain"]
        partner = self.info()["available"][0]
        self.send("decline", robot=partner)
        # Before automatic placement, the operator could drop the last partner.
        draft = self.t.event["playoff"]
        draft.update(initial_count=8)
        draft["actions"].append(["drop", partner])
        self.assertEqual(restore(backup(self.t.event))["playoff"], draft)
        self.assertTrue(self.info()["soloAvailable"])
        self.assertEqual(self.info()["captain"], captain)

    def test_last_robot_choice(self):
        self.send("inspect", id=self.t.event["robots"][0]["id"], status="Incomplete")
        self.send("select_alliances")
        with self.assertRaises(ValueError):
            self.send("solo", robot=self.info()["captain"])
        for _ in range(7):
            self.send("accept", robot=self.info()["available"][0])
        last = self.info()["captain"]
        self.assertTrue(self.info()["soloAvailable"])
        self.send("drop", robot=last)
        self.assertEqual(self.info()["count"], 7)
        self.assertTrue(self.info()["full"])
        self.assertEqual(restore(backup(self.t.event))["playoff"], self.t.event["playoff"])
        self.send("undo")
        self.send("solo", robot=last)
        self.assertEqual(self.info()["pairs"][-1], [last])
        self.send("finalize_alliances")
        self.send("start_bracket")
        self.send("run", number="QF1")
        lineup = self.t.snapshot(0, False)["lineup"]
        self.assertEqual(len(lineup["blue"]), 1)
        self.send("exit")
        self.send("simulate_bracket")
        self.assertTrue(self.info()["podium"])
        self.assertEqual(restore(backup(self.t.event))["playoff"], self.t.event["playoff"])

    def test_simulate_non_finals(self):
        self.start(7, double=True)
        self.send("simulate_bracket", stopBeforeFinals=True)
        info = self.info()
        self.assertIsNone(info["podium"])
        self.assertEqual([r["key"] for r in info["rows"] if r["ready"]], ["F1"])
        self.assertTrue(all(not r["history"] for r in info["rows"] if r["key"].startswith("F")))
        self.send("run", number="F1")
        self.assertEqual(self.t.match.stage, "preview")

    def test_brackets(self):
        self.start(8)
        for count in range(2,9):
            for kind in ("single","double"):
                for extended in (True,False):
                    for bronze in (True,False) if count>=4 and kind=="single" else (False,):
                        for blue in (True,False):
                            p = dict(self.t.event["playoff"], count=count,kind=kind,extended=extended,
                                     bronze=bronze, history={})
                            for _ in range(17):
                                rows, podium = bracket(p)
                                if podium:
                                    break
                                node = next(m for m in rows if m["ready"])
                                self.assertNotEqual(node["red"],node["blue"])
                                save(p,node["key"],dict(red=int(not blue),blue=int(blue)),False)
                            self.assertTrue(podium)
                            places = sum(podium,[])
                            self.assertEqual(len(set(places)),len(places))
                            self.assertEqual(len(places),min(count,4 if kind=="single" and not bronze else 3))
                            expected = count-1+int(bronze)+int(extended) if kind=="single" else 2*count-2+int(extended and blue)
                            self.assertEqual(len(p["history"]),expected)

    def test_preview_progression(self):
        p = dict(count=8, kind="double", bronze=False, extended=True, history={}, locked=False)
        def preview(key):
            node = next(row for row in bracket(p)[0] if row["key"] == key)
            return progression(p, node, False)
        self.assertEqual(preview("M1"), [("WINNER", "MATCH 7"), ("LOSER", "MATCH 5")])
        p.update(count=2, history={"M1": [dict(red=1, blue=0)]})
        self.assertEqual(preview("F1"), [("A1 WINS", "CHAMPION"), ("A2 WINS", "MATCH F2")])
        save(p, "F1", dict(red=0, blue=1), False)
        deciding = [("WINNER", "1ST"), ("LOSER", "2ND")]
        self.assertEqual(preview("F2"), deciding)
        p.update(kind="single", history={})
        self.assertEqual(preview("F1"), [("WINNER", "MATCH F2"), ("LOSER", "MATCH F2")])
        save(p, "F1", dict(red=0, blue=1), False)
        self.assertEqual(preview("F2"), [("A1 WINS", "MATCH F3"), ("A2 WINS", "CHAMPION")])
        save(p, "F2", dict(red=1, blue=0), False)
        self.assertEqual(preview("F3"), deciding)

    def test_next_steps(self):
        p = dict(count=8, kind="double", bronze=False, extended=True, history={}, locked=False)
        win = dict(red=2, blue=1)
        loss = dict(red=1, blue=2)
        self.assertEqual(next_steps(p, "M1", loss, False), dict(red="MATCH 5", blue="MATCH 7"))
        self.assertEqual(p["history"], {})
        p["count"] = 7
        self.assertEqual(next_steps(p, "M2", win, False), dict(red="MATCH 5", blue="MATCH 7"))
        p.update(count=8, kind="single")
        self.assertEqual(next_steps(p, "QF1", win, False), dict(red="MATCH SF1", blue="ELIMINATED"))
        p.update(count=4, bronze=True)
        self.assertEqual(next_steps(p, "SF1", win, False), dict(red="MATCH F1", blue="MATCH P3"))
        for key in ("SF1", "SF2"):
            save(p, key, win, False)
        self.assertEqual(next_steps(p, "P3", loss, False), dict(red="ELIMINATED", blue="3RD"))
        save(p, "F1", win, False)
        self.assertEqual(next_steps(p, "F2", win, False), dict(red="1ST", blue="2ND"))
        self.assertEqual(next_steps(p, "F2", loss, False), dict(red="MATCH F3", blue="MATCH F3"))
        p.update(count=2, kind="double", bronze=False, history={"M1": [win]})
        self.assertEqual(next_steps(p, "F1", win, False), dict(red="1ST", blue="2ND"))
        self.assertEqual(next_steps(p, "F1", loss, False), dict(red="MATCH F2", blue="MATCH F2"))

    def test_replays(self):
        self.start(4)
        original = deepcopy(self.t.event["schedule"])
        for goal,label in [(0,"SF1-1"),(0,"SF1-2"),(1,"SF1-3")]:
            self.send("run",number="SF1")
            self.send("simulate")
            for side, data in self.t.match.scores.items():
                for key in data:
                    self.send("set",side=side,key=key,value=goal if key=="goal" and side=="red" else 0)
            self.send("post")
            self.assertEqual(self.t.snapshot(0,False)["elim"]["label"],label)
            expected = dict(red="MATCH F1", blue="3RD") if goal else dict.fromkeys(
                ("red", "blue"), "MATCH SF1-" + str(int(label[-1]) + 1))
            self.assertEqual(self.t.snapshot(0,False)["elim"]["steps"], expected)
            self.send("save")
        self.assertEqual(len(self.info()["rows"][0]["history"]),3)
        self.send("correct",number="SF1")
        self.send("exit")
        self.send("simulate_bracket")
        with self.assertRaises(ValueError):
            self.send("correct",number="SF1")
        self.assertEqual(self.t.event["schedule"],original)
        self.send("lock")
        with self.assertRaises(ValueError):
            self.send("undo")
        self.assertEqual(restore(backup(self.t.event))["playoff"],self.t.event["playoff"])
        self.send("reopen")
        self.assertFalse(self.info()["locked"])

    def test_resume_elimination(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "restart.db"
            self.start(4)
            self.send("run",number="SF1")
            self.send("adjust",side="red",key="goal",value=1)
            self.send("start")
            original = self.t
            saved = Tournament(path)
            saved.store.save(original.event)
            saved.store.db.close()
            self.t = Tournament(path)
            try:
                self.assertEqual(self.t.match.stage,"calculating")
                self.assertEqual(self.t.snapshot(0,True)["elim"]["label"],"SF1")
                self.send("save")
                self.assertEqual(self.info()["rows"][0]["history"][0]["red"],3)
            finally:
                self.t.store.db.close()
                self.t = original

    def test_byes_are_unlisted_and_unnumbered(self):
        for count in range(2, 9):
            for kind in ("single", "double"):
                rows, _ = bracket(dict(count=count, kind=kind, bronze=False, extended=False,
                                       history={}, locked=False))
                labels = [row["label"] for row in rows]
                self.assertEqual(len(rows), (count-1) * (2 if kind == "double" else 1))
                for prefix in ("M", "QF", "SF"):
                    group = [s for s in labels if s.startswith(prefix)]
                    self.assertEqual(group, [f"{prefix}{i+1}" for i in range(len(group))])
                for i, row in enumerate(rows):
                    for side, source in zip(("red", "blue"), row["sources"]):
                        self.assertNotEqual(row[side], 0)
                        if isinstance(source, str):
                            self.assertIn(source[1:], labels[:i])
                        else:
                            self.assertIn(source, range(1, count+1))

    def test_correction_across_bye(self):
        self.start(5,True)
        for key in ["M2","M7","M8","M9","M11"]:
            self.send("run",number=key)
            self.send("adjust",side="red",key="goal",value=1)
            self.send("start")
            self.t.advance(2)
            self.send("end")
            self.send("save")
        # M7 feeds M11 through the automatic M10 bye.
        with self.assertRaises(ValueError):
            self.send("correct",number="M7")
        self.send("correct",number="M11")
        self.send("set",side="blue",key="goal",value=2)
        self.send("save")
        lower_final = next(r for r in self.info()["rows"] if r["key"] == "M13")
        self.assertEqual(lower_final["red"],4)
        self.assertEqual(lower_final["label"],"M7")

    def test_inspection_and_lock(self):
        self.send("inspect",id=self.t.event["robots"][0]["id"],status="Incomplete")
        self.send("select_alliances")
        self.assertEqual(self.info()["count"], 8)
        self.assertNotIn(1,self.info()["available"])
        self.assertNotEqual(1,self.info()["captain"])
        self.send("cancel_selection")
        self.send("inspect",id=self.t.event["robots"][0]["id"],status="Passed")
        self.start(3)
        self.send("simulate_bracket")
        self.send("lock")
        for action in ["simulate_bracket","remaining","details","configure","inspect"]:
            with self.assertRaises(ValueError):
                self.send(action)
        self.assertEqual(len(self.info()["podium"][2]),1)

    def test_conditional_finals(self):
        for kind in ("single", "double"):
            for needed in (False, True):
                p = dict(count=2, kind=kind, extended=True, bronze=False, history={}, locked=False)
                red, blue = dict(red=1, blue=0), dict(red=0, blue=1)
                if kind == "double":
                    save(p, "M1", red, False)
                else:
                    save(p, "F1", red, False)
                prior = "F1" if kind == "double" else "F2"
                save(p, prior, dict(red=1, blue=1), False)
                final = bracket(p)[0][-1]
                self.assertFalse(final["ready"] or final["skipped"])
                save(p, prior, blue if needed else red, False)
                final = bracket(p)[0][-1]
                self.assertEqual(final["ready"], needed)
                self.assertEqual(final["skipped"], not needed)

    def test_final_split(self):
        self.start(2)
        p = self.t.event["playoff"]
        for key in ("F1","F2","F3"):
            save(p,key,dict(red=int(key!="F2"),blue=int(key=="F2")),False)
        self.assertEqual(bracket(p)[1],[[1],[2],[]])

