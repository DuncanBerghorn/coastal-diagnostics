"""Interactive removal. A successful review is a request, never a silent switch."""

import sys

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from core import VERSION
from design import beacon, graphic, theme


def sidebar_button(owner):
    button = QPushButton("   Uninstall…")
    button.setObjectName("nav")
    button.setAccessibleName("Uninstall Coastal Diagnostics")
    button.setToolTip("Review removal options and saved history")
    button.setCursor(Qt.PointingHandCursor)
    icon = graphic(
        '<svg viewBox="0 0 24 24"><path d="M15 5H5v14h10 M10 12h11 M17 8l4 4-4 4"'
        ' stroke="#c7dce6" stroke-width="1.7" stroke-linejoin="round"'
        ' stroke-linecap="round" fill="none"/></svg>',
        20, 20,
    )
    button.setIcon(QIcon(icon))
    button.setIconSize(QSize(18, 18))
    button.clicked.connect(lambda: request(owner))
    return button


def text(value, kind="normal"):
    label = QLabel()
    label.setTextFormat(Qt.PlainText)
    label.setWordWrap(True)
    label.setText(value)
    label.setObjectName(kind)
    return label


def location(path, name):
    field = QLineEdit(str(path))
    field.setAccessibleName(name)
    field.setReadOnly(True)
    field.setCursorPosition(0)
    field.setToolTip(str(path))
    field.setFixedHeight(36)
    return field


class Acknowledgement(QCheckBox):
    """Keep the checked state distinct even with the app's solid checkboxes."""

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.isChecked():
            with QPainter(self) as painter:
                painter.setRenderHint(QPainter.Antialiasing)
                painter.setPen(QPen(QColor(self.mark), 2))
                y = self.height() // 2
                painter.drawLine(4, y, 8, y + 4)
                painter.drawLine(8, y + 4, 14, y - 4)


class UninstallDialog(QDialog):
    """Show the exact paths before accepting an uninstall request."""

    def __init__(self, owner, app_path, history_path):
        super().__init__(owner)
        self.setWindowTitle("Uninstall Coastal Diagnostics")
        self.setWindowIcon(QIcon(beacon()))
        self.setWindowModality(Qt.ApplicationModal)
        self.setFixedWidth(min(548, self.screen().availableGeometry().width() - 24))
        light = getattr(owner, "light", True)
        danger = "#ab3228" if light else "#ffb2a8"
        amber = "#7a342c" if light else "#ffcabf"
        accent = "#076858" if light else "#83e4cb"
        edge = "#516a7b" if light else "#aec4d5"
        fill = "#fff" if light else "#142638"
        font = "Georgia" if sys.platform in ("win32", "darwin") else "DejaVu Serif"
        self.setStyleSheet((owner.styleSheet() if owner else theme(True)) + f"""
            QLabel#heading {{font:normal 26px '{font}';}}
            QRadioButton {{background:transparent; font-weight:600; spacing:8px;}}
            QRadioButton::indicator {{width:14px;height:14px;border:1px solid {edge};
                                     border-radius:8px;background:{fill};}}
            QRadioButton::indicator:checked {{background:{accent};border:2px solid {accent};}}
            QRadioButton:focus {{text-decoration:underline;}}
            QCheckBox {{spacing:8px; color:{amber};}}
            QCheckBox:focus {{text-decoration:underline;}}
            QPushButton#erase {{background:#a23129; color:white; border:1px solid #a23129;}}
            QPushButton#erase:hover {{background:#822920;}}
            QPushButton#erase:disabled {{color:{danger};border-color:{danger};background:transparent;}}
            QPushButton#erase:focus {{border-color:#37bca8;}}
        """)
        frame = QVBoxLayout(self)
        frame.setContentsMargins(0, 0, 0, 18)
        frame.setSpacing(0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        frame.addWidget(scroll)
        body = QWidget()
        outer = QVBoxLayout(body)
        outer.setContentsMargins(22, 18, 22, 15)
        outer.setSpacing(10)
        outer.addWidget(text("COASTAL DIAGNOSTICS    /    " + VERSION, "tag"))
        outer.addWidget(text("Uninstall this copy?", "heading"))
        scope = (
            "Removes the app and its Start menu and Installed apps entries, if present."
            if sys.platform == "win32"
            else "Removes the app and its private Python runtime."
        )
        if getattr(owner, "preview", False):
            scope = "Even in preview, uninstalling removes the real app and any matching shortcuts and registration."
        outer.addWidget(text(scope))
        outer.addWidget(location(app_path, "Application location"))
        box = QFrame()
        box.setObjectName("panel")
        options = QVBoxLayout(box)
        options.setContentsMargins(16, 14, 16, 14)
        options.setSpacing(9)
        options.addWidget(text("History shared by all versions on this account", "tag"))
        options.addWidget(location(history_path, "Shared history location"))
        self.keep = QRadioButton("Keep my history")
        self.keep.setChecked(True)
        self.erase = QRadioButton("Also erase my local history")
        for option in (self.keep, self.erase):
            option.setCursor(Qt.PointingHandCursor)
            options.addWidget(option)
        self.scope = text("", "dim")
        options.addWidget(self.scope)
        self.ack = Acknowledgement("I understand this cannot be undone.")
        self.ack.mark = "#fff" if light else "#092c28"
        self.ack.setCursor(Qt.PointingHandCursor)
        options.addWidget(self.ack)
        outer.addWidget(box)
        outer.addWidget(text(
            "Original downloads, exported PDFs, personal files and operating system records are left alone.",
            "dim",
        ))
        outer.addStretch(1)
        scroll.setWidget(body)
        self.body = body
        buttons = QHBoxLayout()
        buttons.setContentsMargins(22, 0, 22, 0)
        buttons.setSpacing(10)
        buttons.addStretch()
        self.cancel = QPushButton("Cancel")
        self.cancel.setDefault(True)
        self.cancel.clicked.connect(self.reject)
        self.remove = QPushButton()
        self.remove.setAutoDefault(False)
        self.remove.clicked.connect(self.accept)
        for button in (self.cancel, self.remove):
            button.setCursor(Qt.PointingHandCursor)
            buttons.addWidget(button)
        frame.addLayout(buttons)
        self.erase.toggled.connect(self.update_choice)
        self.ack.toggled.connect(self.remove.setEnabled)
        self.update_choice(False)
        self.cancel.setFocus()

    def update_choice(self, erase):
        self.ack.setChecked(False)
        self.ack.setVisible(erase)
        self.remove.setEnabled(not erase)
        self.remove.setText("Erase and uninstall" if erase else "Uninstall")
        self.remove.setObjectName("erase" if erase else "primary")
        self.remove.style().unpolish(self.remove)
        self.remove.style().polish(self.remove)
        self.scope.setText(
            "Deletes scans, tickets, notes, local backups and older history databases. "
            "Other copies using this folder will also lose access."
            if erase
            else "Leave scans, tickets and notes available for other copies or a later installation."
        )
        self.ensurePolished()
        self.body.layout().activate()
        height = self.body.layout().totalHeightForWidth(self.width() - 14)
        self.body.setMinimumHeight(height + 6)
        desired = height + self.cancel.sizeHint().height() + 24
        self.setFixedHeight(min(desired, self.screen().availableGeometry().height() - 55))

    def accept(self):
        if self.keep.isChecked() or (self.erase.isChecked() and self.ack.isChecked()):
            super().accept()


def message(title, body, *, warning=True, parent=None):
    dialog = QMessageBox(parent)
    dialog.setTextFormat(Qt.PlainText)
    dialog.setIcon(QMessageBox.Warning if warning else QMessageBox.Information)
    dialog.setWindowTitle("Coastal Diagnostics")
    dialog.setText(title)
    dialog.setInformativeText(body)
    dialog.exec()


def choose(owner=None):
    import removal

    dialog = UninstallDialog(owner, *removal.describe())
    try:
        if dialog.exec() == QDialog.Accepted:
            if dialog.keep.isChecked():
                return False
            if dialog.erase.isChecked() and dialog.ack.isChecked():
                return True
        return None
    finally:
        dialog.deleteLater()


def request(owner):
    if owner.job is not None:
        owner.info("Wait for the current operation to finish before uninstalling.")
        return
    drafts = any(v.strip() for k, v in owner.drafts.items() if k != owner.tid)
    if drafts or owner.note.toPlainText().strip() or owner.subject.text().strip():
        owner.info("Save or clear your unsaved ticket title and notes before uninstalling.")
        return
    try:
        choice = choose(owner)
    except OSError as error:
        message("Uninstall unavailable", str(error), parent=owner)
        return
    if choice is not None and owner.close():
        owner.uninstall_choice = choice


def finish(erase):
    import removal

    try:
        result = removal.finish(erase)
    except OSError as error:
        message("Uninstall could not finish", str(error))
        return 1
    if result == "HANDOFF":
        return 0  # The native uninstaller waits for exit and reports its own result.
    if result:
        message("Some items remain", result)
        return 1
    message(
        "Coastal Diagnostics was uninstalled",
        "Local history was removed." if erase else "Your local history was kept.",
        warning=False,
    )
    return 0


def standalone():
    """The lock-screen fallback requires the same interactive review."""
    try:
        choice = choose()
    except OSError as error:
        message("Uninstall unavailable", str(error))
        return 1
    return 0 if choice is None else finish(choice)


def run_session(app, window, db):
    """Always release the store first. A rejected close leaves the app running."""
    try:
        code = app.exec()
    finally:
        if window.preview:
            db.db.close()
        else:
            db.close()
    if code == 0 and window.uninstall_choice is not None:
        return finish(window.uninstall_choice)
    return code
