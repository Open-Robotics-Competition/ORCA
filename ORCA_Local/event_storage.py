"""Per-user event library location and local desktop controls."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile


class EventStorage:
    def __init__(self, override=None, root=None):
        self.root = root or Path(os.getenv("LOCALAPPDATA") or Path.home() / ".local/share") / "OpenRoboticsCompetition"
        self.default = self.root / "events"
        self.preference = self.root / "events-folder.txt"
        self.override = override

    def database(self):
        if self.override:
            return self.override
        if self.preference.exists():
            folder = Path(self.preference.read_text(encoding="utf-8"))
            if not folder.is_dir():
                raise ValueError(f"Events folder unavailable: {folder}. Check {self.preference}")
            return folder / "events.sqlite3"
        self.default.mkdir(parents=True, exist_ok=True)
        return self.default / "events.sqlite3"

    def remember(self, folder):
        if self.override:
            raise ValueError("The database is fixed by --database.")
        if folder == self.default:
            self.preference.unlink(missing_ok=True)
            return
        with tempfile.TemporaryDirectory(dir=self.root) as temp:
            setting = Path(temp) / self.preference.name
            setting.write_text(str(folder), encoding="utf-8")
            setting.replace(self.preference)


def choose_folder(current):
    try:
        import tkinter as tk
        from tkinter.filedialog import askdirectory
    except ImportError as exc:
        raise ValueError("Install Python's Tcl/Tk support to select a folder.") from exc
    try:
        window = tk.Tk()
        window.withdraw()
        try:
            window.attributes("-topmost", True)
            return askdirectory(parent=window, initialdir=str(current), mustexist=True,
                                title="Select events folder")
        finally:
            window.destroy()
    except tk.TclError as exc:
        raise ValueError("Unable to open the folder picker on the server desktop.") from exc


def view_folder(folder):
    if sys.platform == "win32":
        os.startfile(folder, "explore")
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(folder)])
