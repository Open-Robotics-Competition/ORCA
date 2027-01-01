import random
import unittest

from orca_shared.games import LIMITS, simulate
from orca_shared.games.overload import SCALES


class SimulationTests(unittest.TestCase):
    def test_overload_distribution(self):
        rng = random.Random(42)
        samples = 10000
        totals = set()
        fouls = {"red": 0, "blue": 0}
        upsets = contested = 0
        for _ in range(samples):
            scores = simulate("OVERLOAD", rng)
            totals.add(sum(row["ground"] + sum(row[s + "_blocks"] for s in SCALES)
                           for row in scores.values()))
            for side, row in scores.items():
                for key, bound in LIMITS["OVERLOAD"].items():
                    self.assertGreaterEqual(row[key], 0)
                    if bound is not None:
                        self.assertLessEqual(row[key], bound)
                count = row["minor_foul"] + row["major_foul"]
                self.assertLessEqual(count, 1)
                fouls[side] += count
            for scale in SCALES:
                red, blue = scores["red"], scores["blue"]
                diff = red[scale + "_blocks"] - blue[scale + "_blocks"]
                owned = scale + "_owned"
                self.assertEqual(red[owned] + blue[owned], int(diff != 0))
                if diff:
                    contested += 1
                    upsets += blue[owned] if diff > 0 else red[owned]
        self.assertEqual(totals, set(range(36, 57)))
        self.assertAlmostEqual(upsets / contested, 0.20, delta=0.01)
        for count in fouls.values():
            self.assertAlmostEqual(count / samples, 0.15, delta=0.015)
