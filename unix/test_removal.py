"""Exercise the real POSIX remover under private temporary home folders."""

import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import removal as r


class ReceiptTests(unittest.TestCase):
    def fixture(self, mac=False):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name).resolve()
        self.enterContext(patch.dict(os.environ, HOME=str(home)))
        self.enterContext(patch.object(r, "MAC", mac))
        self.root = home / ("Coastal Diagnostics.app" if mac else "Coastal Diagnostics")
        self.assets = self.root / "Contents/Resources" if mac else self.root
        self.enterContext(patch.object(r, "__file__", str(self.assets / "removal.py")))
        self.enterContext(patch.object(r, "_guard", None))
        self.data = home / ("Library/Application Support" if mac else ".local/share") / r.PRODUCT
        self.history = self.data / "History"
        self.history.mkdir(parents=True)
        for name in r.HISTORY:
            (self.history / name).write_bytes(b"CD41" + os.urandom(64))
        self.runtime = self.data / r.RUNTIME
        self.outside = home / "personal.pdf"
        self.outside.write_bytes(b"keep")
        app_files = [self.assets / name for name in r.RESOURCES]
        if mac:
            app_files.extend(self.root / "Contents" / name for name in (
                "Resources/Coastal.icns", "MacOS/Coastal", "MacOS/uv", "Info.plist"))
        else:
            app_files.extend((self.root / "uv", self.root / "Coastal-Diagnostics"))
        for path in app_files:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"simulated package file")
        hashes = {str(path.relative_to(self.root)): hashlib.sha256(path.read_bytes()).hexdigest()
                  for path in app_files}
        (self.root / r.RECEIPT).write_text(json.dumps(
            dict(files=hashes, kind="app", version=r.VERSION, product=r.PRODUCT)))
        for name in ("env/bin", "python/bin", "cache/wheels"):
            (self.runtime / name).mkdir(parents=True)
        for name in ("env/pyvenv.cfg", "setup.log", "ready", "python/bin/python3"):
            (self.runtime / name).write_text("runtime")
        (self.runtime / "env/bin/python").symlink_to("../../python/bin/python3")
        with patch.object(sys, "prefix", str(self.runtime / "env")):
            r._record()
        self.assertEqual(r.describe(), (str(self.root), str(self.history)))

    def test_linux_erase(self):
        self.fixture()
        r.reserve()
        self.assertIsNone(r.finish(True))
        self.assertFalse(self.root.exists())
        self.assertFalse(self.data.exists())
        self.assertEqual(self.outside.read_bytes(), b"keep")

    def test_macos_bundle_erase(self):
        self.fixture(True)
        self.assertIsNone(r.finish(True))
        self.assertFalse(self.root.exists())
        self.assertFalse(self.data.exists())

    def test_keep_vault_and_backups(self):
        self.fixture(True)
        files = {p.name: p.read_bytes() for p in self.history.iterdir()}
        self.assertIsNone(r.finish(False))
        self.assertFalse(self.root.exists())
        self.assertFalse(self.runtime.exists())
        self.assertEqual(files, {p.name: p.read_bytes() for p in self.history.iterdir()})

    def test_only_receipted_files(self):
        self.fixture()
        additions = (self.assets / "report.pdf", self.runtime / "cache/photo.png",
                     self.history / "keep.txt", self.runtime / "env/pyvenv.cfg",
                     self.assets / "core.py", self.history / "unreadable.vault")
        for path in additions:
            path.write_bytes(b"personal file")
        self.assertIn("Review", r.finish(True))
        for path in additions:
            self.assertEqual(path.read_bytes(), b"personal file")
        self.assertFalse((self.history / "previous.vault").exists())

    def test_other_runtime_is_reported(self):
        self.fixture()
        previous = self.data / "runtime-4.1.0"
        previous.mkdir()
        self.assertIn(str(previous), r.finish(True))
        self.assertTrue(previous.is_dir())

    def test_file_symlink_preserved(self):
        self.fixture()
        for file in (self.history / "history.vault", self.assets / "guide.json",
                     self.runtime / "env/bin/python"):
            file.unlink()
            file.symlink_to(self.outside)
        self.assertIn("Review", r.finish(True))
        self.assertEqual(self.outside.read_bytes(), b"keep")
        self.assertTrue((self.history / "history.vault").is_symlink())

    def test_receipt_cannot_target_parent(self):
        self.fixture()
        for folder in (self.root, self.runtime):
            p = folder / r.RECEIPT
            original = p.read_bytes()
            bad = json.loads(original)
            bad["files"]["env/../../personal.pdf"] = hashlib.sha256(b"keep").hexdigest()
            p.write_text(json.dumps(bad))
            with self.assertRaises(OSError):
                r.finish(True)
            self.assertTrue((self.history / "history.vault").is_file())
            self.assertTrue((self.root / "coastal.py").is_file())
            self.assertTrue(self.outside.is_file())
            p.write_bytes(original)

    def test_busy_store(self):
        self.fixture()
        (self.history / "history.lock").write_text("busy")
        with self.assertRaisesRegex(OSError, "Close all"):
            r.finish(True)
        self.assertTrue((self.history / "history.vault").exists())
        self.assertTrue((self.root / r.RECEIPT).exists())
        self.assertTrue((self.runtime / r.RECEIPT).exists())

    def test_active_passphrase_prompt(self):
        self.fixture()
        with (self.runtime / r.RECEIPT).open("rb") as stream:
            r.fcntl.flock(stream, r.fcntl.LOCK_SH)
            with self.assertRaisesRegex(OSError, "Close other"):
                r.finish(True)
            self.assertTrue((self.history / "history.vault").is_file())
        self.assertIsNone(r.finish(True))

    def test_linked_runtime_subfolder(self):
        self.fixture()
        path = self.runtime / "python"
        elsewhere = self.root.parent / "other"
        path.rename(elsewhere)
        path.symlink_to(elsewhere, target_is_directory=True)
        with self.assertRaises(OSError):
            r.finish(True)
        self.assertTrue((elsewhere / "bin/python3").exists())
        self.assertTrue((self.history / "history.vault").exists())

    def test_unwritable_bundle(self):
        self.fixture(True)
        self.assets.chmod(0o555)
        try:
            if os.access(self.assets, os.W_OK):
                self.skipTest("Directory remains writable")
            with self.assertRaises(OSError):
                r.finish(True)
            self.assertTrue((self.runtime / r.RECEIPT).exists())
            self.assertTrue((self.history / "history.vault").exists())
        finally:
            self.assets.chmod(0o755)

    def test_refuse_linked_history(self):
        self.fixture()
        old = self.history.with_name("other")
        self.history.rename(old)
        self.history.symlink_to(old, target_is_directory=True)
        with self.assertRaises(OSError):
            r.finish(True)
        self.assertTrue((old / "history.vault").is_file())
        self.assertTrue((self.runtime / r.RECEIPT).is_file())

    def test_fail_closed_for_missing_or_invalid_receipt(self):
        self.fixture()
        p = self.root / r.RECEIPT
        p.write_text("broken")
        with self.assertRaises(OSError):
            r.describe()
        p.unlink()
        with self.assertRaises(OSError):
            r.finish(True)
        self.assertTrue((self.history / "history.vault").exists())

    def test_absent_history(self):
        self.fixture()
        for path in self.history.iterdir():
            path.unlink()
        self.history.rmdir()
        self.assertIsNone(r.finish(True))
        self.assertFalse(self.data.exists())


if __name__ == "__main__":
    unittest.main()
