import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import removal


class WindowsHandoff(unittest.TestCase):
    def test_no_source_uninstall(self):
        with patch.object(removal.sys, "frozen", False, create=True), self.assertRaises(OSError):
            removal.describe()

    def test_missing_package(self):
        with tempfile.TemporaryDirectory() as t, patch.object(removal.sys, "frozen", True, create=True), \
                patch.object(removal.sys, "executable", str(Path(t) / "Coastal.exe")), \
                self.assertRaises(OSError):
            removal.location()

    def test_wrong_version(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t)
            (p / "_internal").mkdir()
            (p / "Uninstall.exe").write_bytes(b"not a Windows executable")
            with patch.object(removal.sys, "frozen", True, create=True), \
                    patch.object(removal.sys, "executable", str(p / "Coastal.exe")), \
                    self.assertRaises(OSError):
                removal.location()

    def test_choice_and_path(self):
        with tempfile.TemporaryDirectory(prefix="Tickets & lab ") as t, \
                patch.object(removal, "describe", return_value=(t, "test")), \
                patch.object(removal.win32event, "WaitForSingleObject", return_value=0), \
                patch.object(removal.subprocess, "Popen") as launch:
            for choice in (False, True):
                self.assertEqual(removal.finish(choice), "HANDOFF")
                args, kw = launch.call_args
                self.assertEqual(args[0], [str(Path(t) / "Uninstall.exe")])
                self.assertEqual(kw["env"]["COASTAL_REMOVE_PID"], str(os.getpid()))
                self.assertEqual(kw["env"]["COASTAL_REMOVE_CHOICE"], "erase" if choice else "keep")
                self.assertFalse(kw.get("shell"))

    def test_unconfirmed_handoff(self):
        with patch.object(removal, "describe", return_value=("C:\\Test", "test")), \
                patch.object(removal.subprocess, "Popen"), \
                patch.object(removal.win32event, "WaitForSingleObject", return_value=258), \
                self.assertRaises(OSError):
            removal.finish(True)

    def test_failed_handoff(self):
        with patch.object(removal, "describe", return_value=("C:\\Test", "test")), \
                patch.object(removal.subprocess, "Popen", side_effect=OSError), \
                self.assertRaises(OSError):
            removal.finish(True)
