"""Passphrase-protected snapshots. The active store lives in memory."""

import os

from core import Store
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from PySide6.QtCore import QIODevice, QLockFile, QSaveFile


def atomic(path, data):
    f = QSaveFile(str(path))
    if not f.open(QIODevice.WriteOnly) or f.write(data) != len(data) or not f.commit():
        f.cancelWriting()
        raise IOError("Save failed")


class Vault(Store):
    def cipher(self, salt):
        if self.salt != salt:
            key = Scrypt(salt=salt, length=32, n=2**15, r=8, p=2).derive(self.secret)
            self.aes = AESGCM(key)
            self.salt = salt
        return self.aes

    def seal(self, data):
        salt = self.salt or os.urandom(16)
        nonce = os.urandom(12)
        return b"CD41" + salt + nonce + self.cipher(salt).encrypt(nonce, data, b"CD41")

    def unseal(self, data):
        if data[:4] != b"CD41":
            raise ValueError("Invalid file")
        return self.cipher(data[4:20]).decrypt(data[20:32], data[32:], b"CD41")

    def __init__(self, folder, secret, restore=False):
        self.salt = None
        self.secret = secret.encode()
        self.path = folder / "history.vault"
        self.backup = folder / "previous.vault"
        self.lock = QLockFile(str(folder / "history.lock"))
        self.lock.setStaleLockTime(0)
        if not self.lock.tryLock(0):
            raise BlockingIOError("Already open")
        try:
            super().__init__(":memory:")
            if restore or self.path.exists():
                b = (self.backup if restore else self.path).read_bytes()
                self.db.deserialize(self.unseal(b))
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
            else:
                self.persist()
        except Exception:
            self.lock.unlock()
            raise

    def persist(self):
        b = self.seal(self.db.serialize())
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
