"""Venue credentials are separate from portable tournament records."""
import ctypes
import logging
import sys
import time


class Blob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("data", ctypes.c_void_p)]

    @classmethod
    def wrap(cls, data):
        return cls(len(data), ctypes.cast(ctypes.create_string_buffer(data), ctypes.c_void_p))


def protect(data, scope, *, decrypt=False):
    """Windows DPAPI, current user only, no interactive prompts."""
    crypt = ctypes.windll.crypt32
    operation = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    output = Blob()
    if not operation(ctypes.byref(Blob.wrap(data)), None, ctypes.byref(Blob.wrap(scope)),
                     None, None, 1, ctypes.byref(output)):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(output.data, output.size)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(output.data))


class VenueCache:
    def __init__(self, db):
        self.db = db
        self.memory = {}
        db.execute("""CREATE TABLE IF NOT EXISTS venue_codes (
            uid TEXT PRIMARY KEY, protected BLOB, expires REAL, paused INTEGER)""")
        with db:
            db.execute("DELETE FROM venue_codes WHERE expires <= ?", (time.time(),))

    @staticmethod
    def scope(event):
        link = event["platform"]
        return (event["uid"] + "|" + link["origin"] + "|" + link["target"]).encode()

    def forget(self, uid):
        self.memory.pop(uid, None)
        self.db.execute("DELETE FROM venue_codes WHERE uid=?", (uid,))

    def get(self, event):
        if not event or not event.get("platform") or event["platform"].get("revision"):
            return None
        uid, scope = event["uid"], self.scope(event)
        if uid not in self.memory:
            row = self.db.execute("SELECT protected,expires,paused FROM venue_codes WHERE uid=?",
                                  (uid,)).fetchone()
            if not row or sys.platform != "win32":
                return None
            try:
                code = protect(row[0], scope, decrypt=True).decode("ascii")
            except (OSError, UnicodeError):
                return None  # Another Windows user can still run the event offline.
            self.memory[uid] = (scope, code, row[1], bool(row[2]))
        saved_scope, code, expires, paused = self.memory[uid]
        if expires <= time.time():
            with self.db:
                self.forget(uid)
            return None
        if saved_scope == scope:
            return code, expires, paused

    def remember(self, event, code, expires, paused=False):
        uid, scope = event["uid"], self.scope(event)
        value = (scope, code, expires, paused)
        if self.memory.get(uid) == value:
            return
        self.forget(uid)
        if sys.platform == "win32":
            try:
                encrypted = protect(code.encode("ascii"), scope)
                self.db.execute("INSERT INTO venue_codes VALUES (?,?,?,?)",
                                (uid, encrypted, expires, paused))
            except OSError:
                logging.warning("Windows credential storage unavailable. Keeping venue code in memory.")
        self.memory[uid] = value

    def pause(self, event):
        saved = self.get(event)
        if saved:
            with self.db:
                self.remember(event, saved[0], saved[1], True)
