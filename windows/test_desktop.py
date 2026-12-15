from pathlib import Path
import os
import tempfile
import unittest
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QPA_FONTDIR"] = os.environ["WINDIR"] + "\\Fonts"
from coastal import Desk, render
from core import CAT, EXAMPLES, LIMIT, Store, evaluate, safe, stamp, start_spooler
from PySide6.QtWidgets import QApplication

app = QApplication([])


def fixture(n=0):
    return evaluate({r["Key"]: r["Reading"] for r in EXAMPLES[n]["checks"]})


class Diagnostics(unittest.TestCase):
    def test_reference(self):
        for i, case in enumerate(EXAMPLES):
            self.assertEqual(
                {r["Key"]: r["Status"] for r in case["checks"]},
                {r["Key"]: r["Status"] for r in fixture(i)},
            )

    def test_boundaries(self):
        for key, (t, high, _, maximum) in LIMIT.items():
            if key == "osBuild":
                continue
            for x in (t, t - 1):
                status = next(r["Status"] for r in evaluate({key: x}) if r["Key"] == key)
                self.assertEqual(status, "Review" if (x >= t) == high else "OK")

    def test_missing(self):
        self.assertTrue(all(r["Status"] == "Unknown" for r in evaluate({})))

    def test_invalid(self):
        for val in ["bad", -1, None, float("nan"), float("inf"), 999999999]:
            self.assertTrue(
                all(r["Status"] == "Unknown" for r in evaluate({r["Key"]: val for r in CAT}))
            )

    def test_false(self):
        self.assertEqual(
            [
                r["Status"]
                for r in evaluate({"restartPending": False})
                if r["Key"] == "restartPending"
            ],
            ["OK"],
        )

    def test_guide(self):
        self.assertEqual(len({r["Key"] for r in CAT}), 15)
        self.assertTrue(all(all(r.values()) for r in CAT))

    def test_access_denied(self):
        self.assertIsNone(safe(lambda: 1 / 0))

    def test_cancel(self):
        with patch("psutil.win_service_get") as m:
            for x in (False, None, 1, "yes"):
                self.assertEqual(start_spooler(x), "Cancelled")
            m.assert_not_called()

    def test_disabled_or_running(self):
        with (
            patch("psutil.win_service_get") as svc,
            patch("win32serviceutil.StartService") as start,
        ):
            for status, typ in [("running", "auto"), ("stopped", "disabled")]:
                svc.return_value.status.return_value = status
                svc.return_value.start_type.return_value = typ
                start_spooler(True)
                start.assert_not_called()

    def test_approved_mock(self):
        with (
            patch("psutil.win_service_get") as svc,
            patch("win32serviceutil.StartService") as start,
            patch("win32serviceutil.WaitForServiceStatus") as wait,
        ):
            svc.return_value.status.return_value = "stopped"
            svc.return_value.start_type.return_value = "manual"
            start_spooler(True)
            start.assert_called_once_with("Spooler")
            wait.assert_called_once_with("Spooler", 4, 6)


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.file = Path(self.tmp.name) / "qa.db"
        self.s = Store(self.file)
        self.n = self.s.record(fixture())
        self.i = self.s.create("Printing", self.n)

    def tearDown(self):
        self.s.db.close()
        self.tmp.cleanup()

    def test_blank(self):
        with self.assertRaises(ValueError):
            self.s.create(" ")
        with self.assertRaises(ValueError):
            self.s.note(self.i, " ")

    def test_save_reopen(self):
        self.s.note(self.i, "Don't delete jobs")
        self.s.db.close()
        self.s = Store(self.file)
        self.assertEqual(
            self.s.all("SELECT body FROM notes ORDER BY id DESC")[0][0], "Don't delete jobs"
        )
        self.assertEqual(self.s.all("SELECT scan FROM tickets")[0][0], self.n)

    def test_resolution(self):
        self.s.advance(self.i)
        self.s.advance(self.i)
        for message, verified in [("", True), ("printed", False)]:
            with self.assertRaises(ValueError):
                self.s.advance(self.i, message, verified)
        self.s.advance(self.i, "printed", True)
        self.assertEqual(self.s.all("SELECT stage FROM tickets")[0][0], 3)
        self.s.advance(self.i)
        self.assertEqual(self.s.all("SELECT stage FROM tickets")[0][0], 1)

    def test_isolation(self):
        self.s.note(self.s.create("Another"), "';DROP TABLE tickets;--")
        self.assertEqual(len(self.s.all("SELECT * FROM notes WHERE ticket=?", self.i)), 1)

    def test_long_pdf(self):
        self.assertTrue(
            render(evaluate({}), stamp(), ("Test", ["word " * 1500, "a" * 2500]), True).startswith(
                b"%PDF"
            )
        )

    def test_navigation(self):
        w = Desk(self.s, True)
        for i in range(5):
            w.go(i)
            self.assertEqual(w.stack.currentIndex(), i)
        self.assertFalse(w.service.isEnabled())
        self.assertFalse(w.run.isEnabled())
        self.assertEqual(w.grid.rowCount(), 15)
        w.filter("spooler")
        self.assertGreater(w.topics.count(), 0)
        self.assertTrue(w.light)
        w.switch()
        self.assertFalse(w.light)
        w.switch()
        self.assertTrue(w.light)
        w.close()

    def test_history(self):
        self.s.record(fixture(3))
        w = Desk(self.s, True)
        self.assertEqual(w.hist.rowCount(), 15)
        self.assertIn("Review → OK", w.hist.item(0, 3).text())
        w.close()

    def test_empty(self):
        db = Store(":memory:")
        w = Desk(db, False)
        self.assertFalse(w.pdf.isEnabled())
        w.tick()
        w.freeze()
        self.assertFalse(w.timer.isActive())
        w.scanned(fixture())
        self.assertTrue(w.pdf.isEnabled())
        w.close()
        db.db.close()

    def test_drafts(self):
        w = Desk(self.s, True)
        w.note.setPlainText("first")
        w.subject.setText("new issue")
        w.create()
        self.assertEqual(w.note.toPlainText(), "")
        w.ticketlist.selectRow(1)
        self.assertEqual(w.note.toPlainText(), "first")
        w.save_note()
        w.close()

    def test_guides_by_filter(self):
        w = Desk(self.s, True)
        w.filters["OK"].click()
        expected = w.visible_rows[0]["Check"]
        w.guidebutton.click()
        self.assertEqual(w.topics.currentItem().text(), expected)
        w.previous_page()
        self.assertEqual(w.stack.currentIndex(), 0)
        w.from_check()
        self.assertEqual(w.subject.text(), expected + " follow-up")
        w.close()

    def test_sample_changes(self):
        w = Desk(self.s, True)
        for i in (1, 2, 3, 0):
            w.examples.setCurrentIndex(i)
            self.assertEqual(
                w.rows[0]["Status"],
                sorted(
                    fixture(i), key=lambda r: ["Review", "Unknown", "OK", "Info"].index(r["Status"])
                )[0]["Status"],
            )
            self.assertEqual(w.grid.rowCount(), 15)
            self.assertFalse(w.service.isEnabled())
        w.close()

    def test_service_binding(self):
        w = Desk(self.s, False)
        self.assertEqual(w.service.text(), "Start spooler")
        self.assertTrue(w.service.isEnabled())
        w.confirm = lambda text: False
        with patch("coastal.start_spooler") as repair:
            w.service.click()
            repair.assert_not_called()
        w.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)

