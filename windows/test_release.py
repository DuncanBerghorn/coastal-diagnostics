from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from coastal import Desk, DetailDialog, Vault, render, sample_rows
from core import Store, stamp
from insights import connection, detail_sections, flush_cache, summarize
from test_desktop import fixture


class Upgrade(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def vault(self):
        s = Vault(self.folder)
        self.addCleanup(s.close)
        return s

    def test_encrypted(self):
        s = self.vault()
        t = s.create("sample confidential")
        s.note(t, "private ticket note")
        for f in (s.path, s.backup):
            self.assertNotIn(b"sample confidential", f.read_bytes())
        s.close()
        b = self.vault()
        self.assertEqual(
            b.all("SELECT body FROM notes ORDER BY id DESC")[0]["body"], "private ticket note"
        )

    def test_lock(self):
        self.vault()
        with self.assertRaises(BlockingIOError):
            Vault(self.folder)

    def test_recovery(self):
        s = self.vault()
        s.create("one")
        s.create("two")
        s.close()
        s.path.write_bytes(b"bad")
        with self.assertRaises(Exception):
            Vault(self.folder)
        b = Vault(self.folder, True)
        try:
            self.assertEqual(len(b.all("SELECT * FROM tickets")), 1)
        finally:
            b.close()

    def test_migration(self):
        db = Store(self.folder / "desk.sqlite3")
        db.create("original")
        db.db.close()
        self.assertEqual(self.vault().all("SELECT title FROM tickets")[0][0], "original")

    def test_write_failure(self):
        s = self.vault()
        with patch("vault.atomic", side_effect=OSError):
            with self.assertRaises(OSError):
                s.create("No save")
        self.assertEqual(len(s.all("SELECT * FROM tickets")), 0)

    def test_pin_and_compare(self):
        s = self.vault()
        s.record(sample_rows(0))
        w = Desk(s, True)
        w.from_check()
        w.scanned(sample_rows(3))
        w.create()
        self.assertEqual(w.cases[0]["scan"], 1)
        with self.assertRaises(ValueError):
            s.retest(w.tid, 1)
        s.retest(w.tid, 2)
        w.list_tickets()
        self.assertIn("Stopped", w.entries[-1])
        self.assertIn("Running", w.entries[-1])
        w.close()

    def test_priority(self):
        self.assertIn("7 jobs", summarize(sample_rows(0))[1])
        self.assertIn("connection", summarize(sample_rows(1))[0])
        r = sample_rows(0)
        r[0]["Details"] = dict(diskEvents=1)
        self.assertIn("storage", summarize(r)[0])

    def test_missing_sensors(self):
        self.assertIn(("Temperature", "Unavailable"), detail_sections(fixture())[1][1])

    def test_report_details(self):
        self.assertTrue(render(sample_rows(0), stamp(), sample=True).startswith(b"%PDF"))

    def test_network_failures(self):
        with patch("socket.getaddrinfo", side_effect=OSError), patch("insights.echo") as m:
            self.assertIn("Failed", connection()[0][1])
            m.assert_not_called()

    def test_no_local_probe(self):
        with (
            patch("socket.getaddrinfo", return_value=[(0, 0, 0, 0, ("127.0.0.1", 443))]),
            patch("insights.echo") as m,
        ):
            self.assertIn("Skipped", connection()[-1][1])
            m.assert_not_called()

    def test_losses(self):
        with (
            patch("socket.getaddrinfo", return_value=[(0, 0, 0, 0, ("93.184.216.34", 443))]),
            patch("insights.echo", return_value=[20, 24, 30]),
            patch("insights.http.client.HTTPSConnection", side_effect=OSError),
        ):
            net = dict(connection())
            self.assertIn("25%", net["Packet loss"])
            self.assertEqual(net["Median ping"], "24 ms")

    def test_preview(self):
        s = Store(":memory:")
        s.record(sample_rows(0))
        w = Desk(s, True)
        d = DetailDialog(w)
        with patch("coastal.connection") as connect, patch("coastal.flush_cache") as flush:
            d.probe()
            w.flush()
            connect.assert_not_called()
            flush.assert_not_called()
        self.assertEqual(d.tabs.count(), 5)
        d.close()
        w.close()
        s.db.close()

    def test_dns_confirmation(self):
        with patch("subprocess.run") as m:
            self.assertEqual(flush_cache(False), "Cancelled")
            m.assert_not_called()
            m.return_value.returncode = 0
            self.assertIn("cleared", flush_cache(True))


if __name__ == "__main__":
    unittest.main()

