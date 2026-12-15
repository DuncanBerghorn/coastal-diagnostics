import os
import plistlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"

import system_readings as sr
from coastal import Desk, DetailDialog, Vault, render
from core import CAT, LIMIT, Store, evaluate, stamp
from cryptography.exceptions import InvalidTag
from PySide6.QtWidgets import QApplication

app = QApplication([])


def rows():
    return evaluate(
        dict(
            diskFreePercent=8,
            cpuPercent=42,
            batteryCharge=55,
            swapPercent=0,
            defaultRoute=True,
            adapterUp=True,
            dnsConfigured=True,
            queuedJobs=7,
            spoolerRunning=False,
            volumeWritable=True,
            memoryFreePercent=60,
            uptimeDays=2,
            recentReports=0,
            batteryCapacity=92,
            osVersion="6.8.1",
        )
    )


class Tests(unittest.TestCase):
    def test_ui(self):
        db = Store(":memory:")
        w = Desk(db)
        w.resize(1260, 840)
        w.show()
        app.processEvents()
        self.assertFalse(w.pdf.isEnabled())
        w.scanned(rows())
        w.tick()
        app.processEvents()
        self.assertEqual(15, w.grid.rowCount())
        self.assertTrue(w.priority.text().startswith("Printing is blocked"))
        for name, b in w.filters.items():
            b.click()
        w.filters["All"].click()
        w.guidebutton.click()
        self.assertEqual(w.stack.currentIndex(), 3)
        w.previous_page()
        w.from_check()
        w.create()
        w.note.setPlainText("Example note")
        w.save_note()
        w.scanned(rows())
        db.retest(w.tid, 2)
        w.list_tickets()
        self.assertEqual(w.retest_id, 2)
        self.assertEqual(w.hist.rowCount(), 15)
        dlg = DetailDialog(w)
        self.assertEqual(dlg.tabs.count(), 5)
        w.confirm = lambda s: False
        with patch("coastal.connection") as fn, patch("coastal.launch_settings") as settings:
            dlg.probe()
            w.service.click()
            fn.assert_not_called()
            settings.assert_not_called()
        dlg.close()
        for i in range(5):
            w.go(i)
            app.processEvents()
            self.assertEqual(w.stack.currentIndex(), i)

            w.switch()
            w.switch()
        w.resize(960, 640)
        app.processEvents()
        self.assertLessEqual(w.width(), 960)
        w.close()
        db.db.close()

    def test_reports(self):
        for data in [rows(), evaluate({})]:
            self.assertTrue(render(data, stamp(), ("Issue", ["Note " * 750])).startswith(b"%PDF"))

    def test_vault(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            db = Vault(folder, "a-test-secret")
            with self.assertRaises(BlockingIOError):
                Vault(folder, "a-test-secret")
            db.create("ConfidentialExample")
            db.note(1, "private")
            db.close()
            self.assertNotIn(b"ConfidentialExample", (folder / "history.vault").read_bytes())
            with self.assertRaises(InvalidTag):
                Vault(folder, "wrong")
            original = (folder / "history.vault").read_bytes()
            (folder / "history.vault").write_bytes(original[:-5])
            with self.assertRaises(InvalidTag):
                Vault(folder, "a-test-secret")
            db = Vault(folder, "a-test-secret", True)
            self.assertEqual(db.all("SELECT title FROM tickets")[0][0], "ConfidentialExample")
            db.close()

    def test_mac(self):
        def answer(*a):
            if "ioreg" in a[0]:
                return plistlib.dumps([dict(AppleRawMaxCapacity=4600, DesignCapacity=5000)])
            if "netstat" in a[0]:
                return b"default 192.0.2.1 UGScg en0\n"
            if "scutil" in a[0]:
                return b"nameserver[0] : 192.0.2.1"
            if "diskutil" in a[0]:
                return plistlib.dumps(dict(AllDisksAndPartitions=[dict(Size=512 * 2**30)]))
            return b"Apple M"

        with (
            patch.object(sr, "MAC", True),
            patch.object(sr, "cmd", answer),
            patch("platform.mac_ver", return_value=("27.0", (), "")),
        ):
            self.assertEqual(sr.battery(), 92)
            self.assertTrue(sr.route())
            self.assertTrue(sr.dns())
            self.assertEqual(sr.disks(), [(512, None)])
            self.assertEqual(len(sr.collect()), 15)

    def test_thresholds(self):
        self.assertEqual(len(CAT), 15)
        self.assertTrue(all(r["Status"] == "Unknown" for r in evaluate({})))
        for key, (t, high, _, limit) in LIMIT.items():
            for v in [t, t - 1]:
                r = next(x for x in evaluate({key: v}) if x["Key"] == key)
                self.assertEqual(r["Status"] == "Review", (v >= t) == high)

    def test_case(self):
        db = Store(":memory:")
        scan = db.record(rows())
        tid = db.create("case", scan)
        with self.assertRaises(ValueError):
            db.retest(tid, scan)
        db.advance(tid)
        db.advance(tid)
        with self.assertRaises(ValueError):
            db.advance(tid, "unconfirmed", False)
        db.advance(tid, "confirmed", True)
        db.advance(tid)
        self.assertEqual(db.all("SELECT stage FROM tickets")[0][0], 1)
        db.db.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
