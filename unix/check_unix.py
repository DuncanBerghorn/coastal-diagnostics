"""Exercise extracted package cleanup with disposable homes. Run under WSL.

Uses the actual Linux launcher and its private runtime. Mac validation extracts
the real bundle and exercises the Python removal logic under Linux. It never
launches the Mac executable. Requires an existing test environment with Qt.
"""
import json
import os
import plistlib
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
VERSION = "4.2.0"
PRODUCT = "Coastal Diagnostics"


def unpack(folder, mac):
    release = BASE / "release" / f"Coastal-Diagnostics-{VERSION}-"
    if mac:
        with zipfile.ZipFile(str(release) + "macOS-arm64.zip") as archive:
            assert archive.testzip() is None
            for info in archive.infolist():
                assert info.filename.startswith(PRODUCT + ".app/") and ".." not in Path(info.filename).parts
                assert not (info.external_attr >> 16 & 0o170000) == 0o120000
                name = Path(archive.extract(info, folder))
                name.chmod(info.external_attr >> 16 & 0o777)
            bundle = folder / (PRODUCT + ".app")
            contents = bundle / "Contents"
            app_info = plistlib.loads((contents / "Info.plist").read_bytes())
            assert app_info["CFBundleVersion"] == VERSION
            exe = contents / "MacOS" / app_info["CFBundleExecutable"]
            assert os.access(exe, os.X_OK)
            assert (contents / "MacOS" / "uv").read_bytes()[:8] == bytes.fromhex("cffaedfe0c000001")
            subprocess.run(["/bin/sh", "-n", exe], check=True)
            return contents / "Resources"
    with tarfile.open(str(release) + "Linux-x86_64.tar.gz") as archive:
        archive.extractall(folder, filter="data")
    return folder / PRODUCT


def check(mac, erase):
    with tempfile.TemporaryDirectory(prefix="coastal-uninstall-qa-") as scratch:
        folder = Path(scratch)
        home = folder / "fake local account"
        home.mkdir(mode=0o700)
        environment = dict(os.environ, HOME=str(home), QT_QPA_PLATFORM="offscreen",
                           XDG_DATA_HOME=str(home / ".local/share"), XDG_CONFIG_HOME=str(home / ".config"),
                           XDG_CACHE_HOME=str(home / ".cache"))
        app = unpack(folder, mac)
        data = home / ("Library/Application Support" if mac else ".local/share") / PRODUCT
        runtime = data / ("runtime-" + VERSION)
        personal = home / "report.pdf"
        personal.write_bytes(b"user-owned")
        if mac:
            for name in ("cache", "python", "env/bin"):
                (runtime / name).mkdir(parents=True)
            for name in ("ready", "setup.log", "env/pyvenv.cfg", "env/bin/python"):
                (runtime / name).write_bytes(b"illustrative Mac runtime")
            python = sys.executable
        else:
            launcher = app / "Coastal-Diagnostics"
            subprocess.run(["/bin/sh", "-n", launcher], check=True)
            try:
                subprocess.run([str(launcher), "--self-test"], env=environment, check=True, timeout=180)
            except Exception:
                if (runtime / "setup.log").exists():
                    print((runtime / "setup.log").read_text()[-500:])
                raise
            python = runtime / "env/bin/python"
            print("Runtime entries", len(json.loads((runtime / "installed-files.json").read_text())["files"]))
        subprocess.run([str(python), "-BEs", str(Path(__file__).resolve()), "--exercise", str(app),
                        "mac" if mac else "linux", "erase" if erase else "keep"],
                       check=True, env=environment, timeout=45)
        assert not (folder / (PRODUCT + (".app" if mac else ""))).exists()
        assert not runtime.exists()
        if erase:
            assert not data.exists(), list(data.iterdir())
        else:
            assert sorted(p.name for p in (data / "History").iterdir()) == ["history.vault", "previous.vault"]
        assert personal.read_bytes() == b"user-owned"
        print("PASS", "Mac bundle simulation" if mac else "Linux package", "erase" if erase else "keep")


def exercise(app, mac, erase):
    from unittest.mock import patch

    home = Path.home()
    assert home.name == "fake local account" and home.parent.name.startswith("coastal-uninstall-qa-")
    assert app.is_relative_to(home.parent)
    sys.path.insert(0, str(app))
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QDialog, QInputDialog, QMessageBox, QPushButton
    import actions
    import coastal
    import removal
    import uninstall_ui
    if mac:
        removal.MAC = True
    root, data = removal._paths()
    assert data.is_relative_to(home) and root.is_relative_to(home.parent)
    if mac:
        with patch.object(sys, "prefix", str(data / removal.RUNTIME / "env")):
            removal._record()
    assert removal.describe() == (str(root), str(data / "History"))
    app_qt = QApplication([])
    app_qt.setStyle("Fusion")
    path = data / "History"
    path.mkdir(mode=0o700)
    store = coastal.Vault(path, "isolated QA passphrase")
    store.create("Example ticket")
    messages = []

    def close_summary():
        current = QApplication.activeModalWidget()
        assert isinstance(current, QMessageBox), current
        messages.append(current.text())
        print(current.text(), current.informativeText(), flush=True)
        current.accept()

    def review():
        dialog = QApplication.activeModalWidget()
        assert isinstance(dialog, uninstall_ui.UninstallDialog), dialog
        if erase:
            dialog.erase.click()
            assert not dialog.remove.isEnabled()
            dialog.ack.click()
        assert dialog.remove.isEnabled()
        QTimer.singleShot(100, close_summary)
        dialog.remove.click()

    def at_prompt():
        prompt = QApplication.activeModalWidget()
        assert isinstance(prompt, QInputDialog), prompt
        button = next(b for b in prompt.findChildren(QPushButton) if b.text().startswith("Uninstall"))
        QTimer.singleShot(0, review)
        button.click()

    if not erase:
        store.close()
        with patch.object(actions, "DATA", data):
            QTimer.singleShot(0, at_prompt)
            assert actions.unlock() is None
    else:
        removal.reserve()
        desk = coastal.Desk(store)
        desk.show()

        def click_uninstall():
            QTimer.singleShot(0, review)
            desk.uninstall.click()

        QTimer.singleShot(0, click_uninstall)
        assert uninstall_ui.run_session(app_qt, desk, store) == 0
    assert messages == ["Coastal Diagnostics was uninstalled"], messages


if __name__ == "__main__":
    if sys.argv[1:2] == ["--exercise"]:
        exercise(Path(sys.argv[2]), sys.argv[3] == "mac", sys.argv[4] == "erase")
    else:
        for platform in ("mac", "linux"):
            if platform in sys.argv or len(sys.argv) == 1:
                for erase in (True, False):
                    check(platform == "mac", erase)
