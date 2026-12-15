"""Windows user-bound snapshots. The active store lives in memory."""

import sqlite3

import win32crypt
from core import Store
from PySide6.QtCore import QIODevice, QLockFile, QSaveFile


def atomic(path, data):
    f = QSaveFile(str(path))
    if not f.open(QIODevice.WriteOnly) or f.write(data) != len(data) or not f.commit():
        f.cancelWriting()
        raise IOError("Save failed")


def seal(data):
    return win32crypt.CryptProtectData(data, "Coastal Diagnostics", None, None, None, 1)


def unseal(data):
    return win32crypt.CryptUnprotectData(data, None, None, None, 1)[1]


class Vault(Store):
    def __init__(self, folder, restore=False):
        self.path = folder / "history.vault"
        self.backup = folder / "previous.vault"
        self.lock = QLockFile(str(folder / "history.lock"))
        self.lock.setStaleLockTime(0)
        if not self.lock.tryLock(0):
            raise BlockingIOError("Already open")
        try:
            super().__init__(":memory:")
            legacy = folder / "desk.sqlite3"
            if restore or self.path.exists():
                b = (self.backup if restore else self.path).read_bytes()
                self.db.deserialize(unseal(b))
                if self.db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise ValueError("Invalid history")
                self.db.execute("SELECT id, results FROM scans LIMIT 1")
                self.db.execute("SELECT id, title FROM tickets LIMIT 1")
                self.db.execute("SELECT ticket, body FROM notes LIMIT 1")
                if restore:
                    if self.path.exists():
                        atomic(folder / "unreadable.vault", self.path.read_bytes())
                    atomic(self.path, b)
            elif self.backup.exists():
                raise ValueError("Restore backup")
            elif legacy.exists():
                source = sqlite3.connect(legacy.as_uri() + "?mode=ro", uri=True)
                try:
                    source.backup(self.db)
                finally:
                    source.close()
                self.db.execute(
                    "CREATE TABLE IF NOT EXISTS retests(ticket INTEGER PRIMARY KEY, scan INTEGER NOT NULL)"
                )
                self.persist()
        except Exception:
            self.lock.unlock()
            raise

    def persist(self):
        b = seal(self.db.serialize())
        if self.path.exists():
            atomic(self.backup, self.path.read_bytes())
        atomic(self.path, b)

    def change(self, op, *args):
        original = self.db.serialize()
        try:
            result = op(*args)
            self.persist()
            return result
        except Exception:
            self.db.deserialize(original)
            raise

    def record(self, *a):
        return self.change(super().record, *a)

    def note(self, *a):
        return self.change(super().note, *a)

    def create(self, *a):
        return self.change(super().create, *a)

    def advance(self, *a):
        return self.change(super().advance, *a)

    def retest(self, *a):
        return self.change(super().retest, *a)

    def close(self):
        self.db.close()
        self.lock.unlock()
