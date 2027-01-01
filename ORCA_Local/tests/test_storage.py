import tempfile
import unittest
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import run_orca_local as server
from event_storage import EventStorage
from orca_shared.tournament import Tournament


class StorageTests(unittest.IsolatedAsyncioTestCase):
    async def test_switch_and_restore(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            storage = EventStorage(root=root)
            other = root / "Second library"
            other.mkdir()
            room = server.Room()
            room.tournament = Tournament(storage.database())
            room.folder = storage.default
            def command(action, **kwargs):
                return dict(room.tournament.match.snapshot(0, True), action=action, **kwargs)
            try:
                with patch.object(server, "storage", storage), patch.object(server, "choose_folder", return_value=str(other)):
                    room.tournament.apply(command("new", name="First", game="OVERLOAD",
                                                  date="2026-12-29", test=True, count=4), 0)
                    room.tournament.apply(command("close"), 0)
                    await room.folder_command(command("choose_folder"))
                    self.assertEqual(EventStorage(root=root).database(), other / "events.sqlite3")
                    self.assertFalse(room.tournament.saved)
                    await room.folder_command(command("default_folder"))
                    self.assertEqual(room.tournament.saved[0]["name"], "First")
                    self.assertEqual(EventStorage(root=root).database(), storage.default / "events.sqlite3")
            finally:
                room.tournament.store.db.close()


@unittest.skipUnless(sys.platform == "win32", "Windows credential store")
class VenueStorageTests(unittest.TestCase):
    def test_restore_pause_and_retire(self):
        from orca_shared.events import create, backup
        import time
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "venue.sqlite3"
            event = create(dict(name="Venue", game="OVERLOAD", date="2027-01-01"))
            event["platform"] = dict(origin=server.PLATFORM, target="test")
            code = "AB12-CD34-EF56"
            room = server.Room()
            room.tournament = Tournament(path)
            room.tournament.store.save(event, credential=(code, time.time()+3600))
            room.tournament.store.db.close()
            self.assertNotIn(code.encode(), path.read_bytes())
            room.tournament = Tournament(path)
            room.notify()
            self.assertEqual(room.live.code, code)
            self.assertNotIn(code, str(backup(room.tournament.event)))
            room.tournament.store.codes.pause(event)
            room.tournament.store.db.close()
            room = server.Room()
            room.tournament = Tournament(path)
            room.notify()
            self.assertIsNone(room.live.code)
            self.assertEqual(room.tournament.store.codes.get(event)[0], code)
            room.tournament.store.save(dict(event, platform=dict(event["platform"],revision=1)))
            self.assertIsNone(room.tournament.store.codes.get(event))
            room.tournament.store.db.close()
