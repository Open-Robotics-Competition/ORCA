import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import run_tournament_manager as server
from event_storage import EventStorage
from tournament import Tournament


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
