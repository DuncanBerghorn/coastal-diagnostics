from pathlib import Path

from PySide6.QtCore import QProcess
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QInputDialog, QLineEdit, QMessageBox
from system_readings import DATA, MAC
from vault import Vault


def launch_settings(area):
    mac, linux, where = {
        "printers": (
            "Print-Scan-Settings.extension",
            [("gnome-control-center", "printers"), ("system-config-printer",)],
            "Printers",
        ),
        "startupapps": (
            "LoginItems-Settings.extension",
            [("gnome-session-properties",), ("xfce4-session-settings",)],
            "Login Items or Startup Applications",
        ),
        "storage": ("settings.Storage", [("baobab",), ("filelight",)], "Storage or Disk Usage"),
        "update": (
            "Software-Update-Settings.extension",
            [("update-manager",), ("gnome-software", "--mode=updates")],
            "Software Updates",
        ),
        "network": (
            "Network-Settings.extension",
            [("gnome-control-center", "network"), ("nm-connection-editor",)],
            "Network",
        ),
    }[area]
    choices = [("open", "x-apple.systempreferences:com.apple." + mac)] if MAC else linux
    for program, *args in choices:
        exe = "/usr/bin/" + program
        if Path(exe).is_file() and QProcess.startDetached(exe, args)[0]:
            return
    return "Open " + where + " manually in system settings."


def unlock():
    from removal import reserve

    reserve()
    DATA.mkdir(parents=True, exist_ok=True, mode=0o700)
    folder = DATA / "History"
    folder.mkdir(exist_ok=True, mode=0o700)
    new = not any((folder / f).exists() for f in ("history.vault", "previous.vault"))

    def get(prompt):
        dialog = QInputDialog()
        dialog.setWindowTitle("Coastal Diagnostics")
        dialog.setLabelText(prompt)
        dialog.setTextEchoMode(QLineEdit.Password)
        dialog.setOkButtonText("Continue")
        box = dialog.findChild(QDialogButtonBox)
        if box:
            def uninstall():
                from uninstall_ui import standalone

                dialog.reject()
                standalone()

            choice = box.addButton("Uninstall…", QDialogButtonBox.ActionRole)
            choice.setAutoDefault(False)
            choice.clicked.connect(uninstall)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            return dialog.textValue(), True
        return "", False

    while True:
        secret, ok = get(
            "Create a passphrase for local scan and ticket history.\nUse at least 12 characters. It cannot be recovered."
            if new
            else "Enter your passphrase to unlock local history."
        )
        if not ok:
            return
        if new:
            if len(secret.strip()) < 12:
                continue
            again, ok = get("Confirm your passphrase.")
            if not ok:
                return
            if secret != again:
                QMessageBox.warning(None, "Local history", "Passphrases did not match. Try again.")
                continue
        try:
            return Vault(folder, secret)
        except BlockingIOError:
            QMessageBox.information(
                None, "Local history", "Close the other Coastal Diagnostics window first."
            )
            return
        except Exception:
            if new:
                raise
            msg = QMessageBox(
                QMessageBox.Warning,
                "Local history",
                "Could not unlock history. Check the passphrase or the data file.",
                QMessageBox.Retry | QMessageBox.Cancel,
            )
            restore = (
                msg.addButton("Restore previous save", QMessageBox.ActionRole)
                if (folder / "previous.vault").exists()
                else None
            )
            result = msg.exec()
            if result == QMessageBox.Retry:
                continue
            if (
                restore
                and msg.clickedButton() == restore
                and QMessageBox.question(
                    None,
                    "Restore",
                    "Replace the current history with the last backup? The original will be kept separately.",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                == QMessageBox.Yes
            ):
                try:
                    return Vault(folder, secret, True)
                except Exception:
                    continue
            return
