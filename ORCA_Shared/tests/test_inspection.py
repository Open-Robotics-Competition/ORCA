import unittest
from types import SimpleNamespace

from orca_shared.events import backup, restore
from orca_shared.inspection import Inspections
from orca_shared.tournament import Tournament


class InspectionTests(unittest.TestCase):
    def setUp(self):
        self.t = Tournament(":memory:")
        self.addCleanup(self.t.store.db.close)
        self.send("new", name="Test", date="2026-01-01", game="OVERLOAD", test=True, count=6)
        self.ids = [r["id"] for r in self.t.event["robots"]]
        self.inspections = Inspections()
        self.inspections.refresh(self.t.event)

    def send(self, action, **args):
        self.t.apply(dict(self.t.match.snapshot(0, True), action=action, **args), 0)

    def inspect(self, client, n, action="begin_inspection", **args):
        self.inspections.handle(client, self.t, dict(action=action, uid=self.t.event["uid"],
                                                     id=self.ids[n], **args), 0)

    def test_independent_inspectors_and_persistence(self):
        self.assertTrue(all(r["status"] == "Not started" for r in self.t.event["robots"]))
        self.inspect("a", 0)
        self.inspect("b", 1)
        with self.assertRaises(ValueError):
            self.inspect("c", 0)
        with self.assertRaises(ValueError):
            self.inspect("a", 1, "finish_inspection", status="Passed", checks=list(range(12)))
        self.inspect("a", 0, "finish_inspection", status="Incomplete", checks=[11, 2])
        self.inspect("b", 1, "finish_inspection", status="Passed", checks=list(range(12)))
        self.assertFalse(self.inspections.open)
        for event in (self.t.store.load(), restore(backup(self.t.event))):
            self.assertEqual(event["robots"][0]["checks"], [2, 11])
            self.assertEqual(event["robots"][1]["status"], "Passed")
        self.send("pass_all")
        self.assertTrue(all(r["status"] == "Passed" and "checks" not in r for r in self.t.event["robots"]))

    def test_invalid_checklists(self):
        self.inspect("a", 0)
        for checks in ([], [1]*12, list(range(11)), list(range(1, 13)), [True], "all"):
            with self.assertRaises(ValueError):
                self.inspect("a", 0, "finish_inspection", status="Passed", checks=checks)
        self.assertEqual(self.t.event["robots"][0]["status"], "Not started")

    def test_pairing_expires(self):
        client = SimpleNamespace(inspection_code=None)
        self.assertEqual(self.inspections.snapshot(client, self.t.event), {"pair": True})
        code = self.inspections.code
        self.assertTrue(self.inspections.paired(code))
        self.inspect("a", 1)
        self.inspections.refresh(dict(self.t.event, draft=[{}]))
        self.assertIsNone(self.inspections.snapshot(client, self.t.event)["event"])
        self.assertFalse(self.inspections.open)
        self.inspections.refresh(self.t.event)
        self.assertFalse(self.inspections.paired(code))
