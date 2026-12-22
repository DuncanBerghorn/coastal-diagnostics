"""Exercise the actual Qt review flow with a fake backend and in-memory tickets."""
import os
import unittest
from unittest.mock import Mock, patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog

from coastal import Desk
from core import Store
import uninstall_ui as ui


class DialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")

    def setUp(self):
        # No tests here call a real removal function, even when packaged.
        self.engine = Mock()
        self.engine.describe.return_value = ("app path", "history path")
        self.engine.finish.return_value = None
        self.modules = patch.dict("sys.modules", {"removal": self.engine})
        self.modules.start()
        self.addCleanup(self.modules.stop)
        self.notices = patch.object(ui, "message")
        self.message = self.notices.start()
        self.addCleanup(self.notices.stop)
        self.db = Store(":memory:")
        self.window = Desk(self.db)
        self.window.timer.stop()
        self.window.resize(960, 640)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.hide()
        self.window.deleteLater()
        self.db.db.close()
        self.app.processEvents()

    def review(self):
        dialog = ui.UninstallDialog(self.window, "application", "history")
        dialog.show()
        self.app.processEvents()
        self.addCleanup(dialog.deleteLater)
        return dialog

    def test_sidebar_and_default_cancel(self):
        self.assertTrue(self.window.uninstall.isVisible())
        self.assertLessEqual(self.window.height(), 640)
        d = self.review()
        self.assertTrue(d.keep.isChecked())
        self.assertTrue(d.cancel.isDefault())
        self.assertFalse(d.remove.autoDefault())
        QTest.keyClick(d, Qt.Key_Return)
        self.assertEqual(d.result(), QDialog.Rejected)
        self.assertFalse(d.isVisible())

    def test_erase_requires_new_acknowledgement_each_time(self):
        d = self.review()
        d.erase.click()
        self.assertFalse(d.remove.isEnabled())
        d.accept()
        self.assertTrue(d.isVisible())
        d.ack.click()
        self.assertTrue(d.remove.isEnabled())
        d.keep.click()
        d.erase.click()
        self.assertFalse(d.ack.isChecked())
        self.assertFalse(d.remove.isEnabled())
        d.ack.click()
        d.remove.click()
        self.assertEqual(d.result(), QDialog.Accepted)

    def test_dark_and_light_layout(self):
        for _ in range(2):
            self.window.switch()
            d = self.review()
            for r in [d.erase, d.keep]:
                r.click()
                self.app.processEvents()
                self.assertLessEqual(d.height(), 590)
                self.assertGreaterEqual(d.scope.height(), d.scope.heightForWidth(d.scope.width()))
                self.assertTrue(d.rect().contains(d.cancel.geometry()))
                self.assertTrue(d.rect().contains(d.remove.geometry()))
            d.reject()

    def test_blocks_job_and_unsaved_work(self):
        with patch.object(self.window, "info") as info:
            self.window.job = object()
            self.window.uninstall.click()
            self.window.job = None
            self.window.subject.setText("Printer")
            self.window.uninstall.click()
            self.window.subject.clear()
            self.window.note.setPlainText("Unsaved note")
            self.window.uninstall.click()
            self.window.note.clear()
            self.window.drafts[4] = "Inactive draft"
            self.window.uninstall.click()
            self.assertEqual(info.call_count, 4)
        self.engine.describe.assert_not_called()
        self.assertIsNone(self.window.uninstall_choice)

    def test_escape_stays_in_the_app(self):
        QTimer.singleShot(0, lambda: QTest.keyClick(self.app.activeModalWidget(), Qt.Key_Escape))
        self.window.uninstall.click()
        self.assertTrue(self.window.isVisible())
        self.assertIsNone(self.window.uninstall_choice)
        self.engine.finish.assert_not_called()

    def test_close_veto_never_defers_removal(self):
        with patch.object(ui, "choose", return_value=True), patch.object(
            self.window, "close", return_value=False
        ):
            self.window.uninstall.click()
        self.assertIsNone(self.window.uninstall_choice)
        self.engine.finish.assert_not_called()

    def test_db_closes_before_confirmed_erasure(self):
        def review_and_confirm():
            d = self.app.activeModalWidget()
            d.erase.click()
            d.ack.click()
            d.remove.click()

        QTimer.singleShot(0, review_and_confirm)
        self.window.uninstall.click()
        self.assertIs(self.window.uninstall_choice, True)
        self.engine.finish.assert_not_called()
        app = Mock()
        app.exec.return_value = 0
        store = Mock()
        events = []
        store.close.side_effect = lambda: events.append("close")
        self.engine.finish.side_effect = lambda erase: events.append(("remove", erase))
        self.assertEqual(ui.run_session(app, self.window, store), 0)
        self.assertEqual(events, ["close", ("remove", True)])

    def test_default_mode_does_not_erase(self):
        QTimer.singleShot(0, lambda: self.app.activeModalWidget().remove.click())
        self.window.uninstall.click()
        self.assertIs(self.window.uninstall_choice, False)
        self.window.preview = True
        app = Mock()
        app.exec.return_value = 0
        store = Mock()
        self.engine.finish.return_value = "HANDOFF"
        self.assertEqual(ui.run_session(app, self.window, store), 0)
        store.db.close.assert_called_once()
        self.engine.finish.assert_called_once_with(False)
        self.message.assert_not_called()

    def test_no_handoff_on_normal_exit_or_app_error(self):
        app = Mock()
        for code, choice in [(0, None), (2, True)]:
            app.exec.return_value = code
            self.window.uninstall_choice = choice
            store = Mock()
            self.assertEqual(ui.run_session(app, self.window, store), code)
            store.close.assert_called_once()
        self.engine.finish.assert_not_called()

    def test_failed_preflight_does_not_close_or_delete(self):
        self.engine.describe.side_effect = OSError("Missing receipt")
        self.window.uninstall.click()
        self.assertTrue(self.window.isVisible())
        self.assertEqual(ui.standalone(), 1)
        self.assertEqual(self.message.call_count, 2)
        self.engine.finish.assert_not_called()

    def test_standalone_is_always_interactive(self):
        QTimer.singleShot(0, lambda: self.app.activeModalWidget().cancel.click())
        self.assertEqual(ui.standalone(), 0)
        self.engine.finish.assert_not_called()
        QTimer.singleShot(0, lambda: self.app.activeModalWidget().remove.click())
        self.assertEqual(ui.standalone(), 0)
        self.engine.finish.assert_called_once_with(False)

    def test_partial_and_error_are_reported(self):
        self.engine.finish.return_value = "User files remain."
        self.assertEqual(ui.finish(True), 1)
        self.message.assert_called_once_with("Some items remain", "User files remain.")
        self.engine.finish.side_effect = OSError("Locked")
        self.assertEqual(ui.finish(False), 1)
        self.message.assert_called_with("Uninstall could not finish", "Locked")


if __name__ == "__main__":
    unittest.main()
