import unittest

from orca_shared.match import Practice


class MatchTests(unittest.TestCase):
    def setUp(self):
        self.match = Practice()

    def send(self, action, now=0, **data):
        state = self.match.snapshot(now, True)
        self.match.apply(dict(state, action=action, **data), now)

    def test_clock_and_publication(self):
        self.send("create", game="LIFTOFF")
        self.send("start")
        self.match.advance(1.49)
        self.assertEqual(self.match.stage, "countdown")
        self.match.advance(1.5)
        self.assertEqual(self.match.stage, "running")
        self.send("set", 3, side="red", key="goal", value=30)
        self.match.advance(121.5)
        self.assertIsNone(self.match.snapshot(122, False)["scores"])
        self.send("post", 123)
        red = self.match.snapshot(124, False)["scores"]["red"]
        self.assertEqual((red["total"], red["rp"]), (90, 4))

    def test_simulate_after_timeout(self):
        self.send("create", game="OVERLOAD")
        self.send("start")
        self.match.advance(121.5)
        original = self.match.scores
        self.send("simulate", 122)
        self.assertIsNot(self.match.scores, original)
        self.assertEqual(self.match.stage, "calculating")
        self.assertIsNone(self.match.snapshot(122, False)["scores"])
        self.send("post", 123)
        with self.assertRaises(ValueError):
            self.send("simulate", 124)

    def test_no_clients(self):
        self.send("create", game="OVERLOAD")
        self.send("start")
        self.match.advance(200)
        self.assertEqual(self.match.stage, "calculating")

    def test_exclusive_ownership_and_limits(self):
        self.send("create", game="OVERLOAD")
        for side in ("red", "blue"):
            self.send("set", side=side, key="scale1_owned")
        with self.assertRaises(ValueError):
            self.send("set", side="blue", key="walls", value=5)
        scores = self.match.snapshot(0, True)["scores"]
        self.assertEqual([scores[s]["total"] for s in ("red", "blue")], [0, 15])

    def test_stale_actions_and_reset(self):
        self.send("create", game="LIFTOFF")
        old = self.match.snapshot(0, True)
        self.send("start")
        with self.assertRaises(ValueError):
            self.match.apply(dict(old, action="start"), 0)
        self.send("reset")
        with self.assertRaises(ValueError):
            self.match.apply(dict(old, action="adjust", key="goal", side="red", value=1), 0)

    def test_simulate_and_exit(self):
        for game in ("LIFTOFF", "OVERLOAD"):
            self.send("create", game=game)
            self.send("simulate")
            self.assertEqual(self.match.stage, "calculating")
            self.send("exit")
            self.assertEqual(self.match.stage, "idle")
