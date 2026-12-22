import json
import math
import os
import sys
from pathlib import Path

import psutil
import uninstall_ui
from core import (
    CAT,
    EXAMPLES,
    ROOT,
    STAGES,
    VERSION,
    Store,
    collect,
    evaluate,
    live,
    stamp,
    start_spooler,
)
from insights import (
    changes,
    connection,
    detail_sections,
    flush_cache,
    next_connection,
    summarize,
)
from PySide6.QtCore import QIODevice, QSaveFile, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFont, QIcon, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)
from report import render
from vault import Vault


def sample_rows(i):
    data = evaluate({r["Key"]: r["Reading"] for r in EXAMPLES[i]["checks"]})
    data[0]["Details"] = EXAMPLES[i]["details"]
    return data


class DetailDialog(QDialog):
    def __init__(self, owner, scan=None):
        super().__init__(owner)
        self.setWindowTitle("Scan details   /   Coastal Diagnostics")
        self.resize(730, 535)
        self.owner = owner
        self.reading = scan or owner.scans[0]
        self.source_rows = json.loads(self.reading["results"])
        self.pending = None
        self.tabs = QTabWidget()
        layout = box(self, pad=18)
        head = row(layout)
        head.addWidget(label("Scan details   /   #" + str(self.reading["id"]), "sub"))
        head.addStretch()
        head.addWidget(label("Fictional case" if owner.preview else "Saved readings", "dim"))
        layout.addWidget(self.tabs)
        for name, lines, helptext in detail_sections(self.source_rows):
            page = QWidget()
            self.tabs.addTab(page, name)
            v = box(page, pad=12)
            grid = table(v, ["Reading", "Result"])
            grid.setMinimumHeight(155)
            grid.verticalHeader().setDefaultSectionSize(33)
            populate(grid, lines)
            v.addWidget(label(helptext, "dim", True))
            if name == "Connection":
                self.connection_grid = grid
                self.lines = lines
                self.result = label("", "dim", True)
                v.addWidget(self.result)
                self.test = button(
                    "Show sample test" if owner.preview else "Test connection",
                    self.probe,
                    "primary",
                )
                v.addWidget(self.test)
            if name == "Startup" and not owner.preview:
                v.addWidget(button("Open Startup apps", lambda: owner.settings("startupapps")))
        self.donebutton = button("Close", self.reject)
        layout.addWidget(self.donebutton, 0, Qt.AlignRight)

    def reject(self):
        if not self.pending:
            super().reject()

    def probe(self):
        if self.pending:
            return
        if self.owner.preview:
            i = (
                1
                if any(
                    r["Key"] == "adapterUp" and r["Status"] == "Review" for r in self.source_rows
                )
                else 0
            )
            self.display(
                [["DNS lookup", "Failed"], ["HTTPS and ping", "Skipped until DNS works"]]
                if i == 1
                else [
                    ["DNS lookup", "Resolved in 18 ms"],
                    ["HTTPS page", "Verified"],
                    ["Median ping", "24 ms"],
                    ["Packet loss", "0%   (4 of 4 replies)"],
                ]
            )
            return
        if not self.owner.confirm(
            "Contact example.com using DNS, HTTPS and four IPv4 pings? The service sees your public address. Results stay in this dialog."
        ):
            return
        self.test.setEnabled(False)
        self.donebutton.setEnabled(False)
        self.result.setText("Testing DNS, HTTPS and ping…")
        self.pending = Job(connection, self)
        self.pending.result.connect(self.display)
        self.pending.finished.connect(self.finished_test)
        self.pending.start()

    def finished_test(self):
        self.pending.deleteLater()
        self.pending = None
        self.test.setEnabled(True)
        self.donebutton.setEnabled(True)

    def display(self, values):
        populate(self.connection_grid, (values or [["Test", "Unavailable"]]))
        self.connection_grid.scrollToTop()
        self.result.setText(
            ("Simulated. " if self.owner.preview else "Current test. ") + next_connection(values)
        )


class Selector(QComboBox):
    def __init__(self):
        super().__init__()
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self, event):
        super().paintEvent(event)
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setPen(QPen(self.palette().text().color(), 1.6))
            x, y = self.width() - 15, self.height() // 2
            painter.drawLine(x - 4, y - 2, x, y + 2)
            painter.drawLine(x, y + 2, x + 4, y - 2)


def label(text="", kind="normal", wrap=False):
    w = QLabel(text)
    w.setTextFormat(Qt.PlainText)
    w.setObjectName(kind)
    w.setWordWrap(wrap)
    return w


def button(text, fn, kind="btn"):
    w = QPushButton(text)
    w.setCursor(Qt.PointingHandCursor)
    w.setObjectName(kind)
    w.clicked.connect(lambda checked=False: fn())
    return w


def box(parent=None, h=False, pad=0, gap=10):
    layout = (QHBoxLayout if h else QVBoxLayout)(parent)
    layout.setContentsMargins(pad, pad, pad, pad)
    layout.setSpacing(gap)
    return layout


def panel(layout, h=False, pad=16, stretch=0):
    w = QFrame()
    w.setObjectName("panel")
    layout.addWidget(w, stretch)
    return box(w, h, pad)


def row(layout):
    r = box(h=True)
    layout.addLayout(r)
    return r


def table(layout, heads):
    t = QTableWidget(0, len(heads))
    layout.addWidget(t, 1)
    t.setHorizontalHeaderLabels(heads)
    t.verticalHeader().hide()
    t.verticalHeader().setDefaultSectionSize(39)
    t.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    t.setWordWrap(False)
    t.setShowGrid(False)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    t.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
    t.horizontalHeader().setMinimumSectionSize(85)
    return t


def populate(t, rows):
    t.blockSignals(True)
    t.clearSelection()
    t.setCurrentCell(-1, -1)
    t.setRowCount(len(rows))
    for y, r in enumerate(rows):
        for x, v in enumerate(r):
            item = QTableWidgetItem("  " + str(v) + "  ")
            if t.horizontalHeaderItem(x).text() in (
                "Reading",
                "Baseline",
                "Selected",
                "ID",
                "Flagged",
            ):
                face = QFont("Consolas")
                face.setPixelSize(14)
                item.setFont(face)
            item.setToolTip(str(v))
            t.setItem(y, x, item)
    t.blockSignals(False)
    if rows:
        t.selectRow(0)


from design import Badge, Trace, beacon, decorate, glyph, shoreline, theme
from PySide6.QtGui import QKeySequence, QShortcut


class Job(QThread):
    result = Signal(object)

    def __init__(self, fn, parent):
        super().__init__(parent)
        self.fn = fn

    def run(self):
        try:
            self.result.emit(self.fn())
        except Exception:
            self.result.emit(None)


class Desk(QMainWindow):
    names = [
        "System overview",
        "Scan history",
        "Support tickets",
        "Knowledge base",
        "Guided repairs",
    ]

    def __init__(self, store, preview=False):
        super().__init__()
        from PySide6.QtGui import QFontDatabase

        if "Coastal Metrics" not in QFontDatabase.families():
            QFontDatabase.addApplicationFont(str(ROOT / "SpaceGrotesk.ttf"))
        self.setWindowTitle("Coastal Diagnostics  |  Duncan Berghorn")
        self.setWindowIcon(QIcon(beacon()))
        self.store = store
        self.preview = preview
        self.light = True
        self.job = None
        self.uninstall_choice = None
        self.tid = None
        self.setMinimumSize(960, 640)
        self.resize(1260, 840)
        w = QWidget()
        self.setCentralWidget(w)
        outer = box(w, True, 0, 0)
        rail = QFrame()
        rail.setObjectName("rail")
        rail.setFixedWidth(213)
        outer.addWidget(rail)
        side = box(rail, pad=16, gap=6)
        side.addSpacing(10)
        mark = row(side)
        logo = label()
        logo.setPixmap(beacon())
        mark.addWidget(logo)
        word = box(gap=0)
        mark.addLayout(word)
        word.addWidget(label("Coastal", "brand"))
        word.addWidget(label("DIAGNOSTICS", "wordmark"))
        mark.addStretch()
        side.addSpacing(23)
        self.nav = []
        for i, (n, icon) in enumerate(
            zip(
                ["Overview", "Scan history", "Tickets", "Knowledge base", "Guided repairs"],
                ["overview", "history", "tickets", "guide", "repair"],
            )
        ):
            if i == 3:
                side.addSpacing(10)
            b = decorate(button("   " + n, lambda i=i: self.go(i), "nav"), icon)
            b.setAccessibleName(n)
            b.setCheckable(True)
            b.setShortcut("Ctrl+" + str(i + 1))
            b.setToolTip(n + "   Ctrl+" + str(i + 1))
            self.nav.append(b)
            side.addWidget(b)
        side.addStretch()
        self.toggle = decorate(button("   Dark mode", self.switch, "nav"), "moon")
        side.addWidget(self.toggle)
        self.uninstall = uninstall_ui.sidebar_button(self)
        side.addWidget(self.uninstall)
        art = label()
        art.setPixmap(shoreline())
        side.addWidget(art)
        side.addSpacing(4)
        side.addWidget(label("Duncan Berghorn"))
        side.addWidget(label("Windows   ·   " + VERSION, "muted"))
        main = box(pad=20, gap=10)
        outer.addLayout(main, 1)
        top = row(main)
        self.heading = label("", "title")
        top.addWidget(self.heading)
        top.addStretch()
        self.mode = label("Preview" if preview else "This PC", "mode")
        top.addWidget(self.mode)
        self.shortcut = QShortcut(QKeySequence("Ctrl+K"), self)
        self.shortcut.activated.connect(self.find_guide)
        self.back = QShortcut(QKeySequence("Alt+Left"), self)
        self.back.activated.connect(self.previous_page)
        self.trail = []
        self.stack = QStackedWidget()
        main.addWidget(self.stack, 1)
        for fn in (self.overview, self.history, self.tickets, self.knowledge, self.repairs):
            page = QWidget()
            self.stack.addWidget(page)
            fn(box(page, gap=12))
        self.status = label("", "dim", True)
        main.addWidget(self.status)
        self.setStyleSheet(theme(self.light))
        self.refresh()
        self.go(0)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        if not preview:
            psutil.cpu_percent()
            self.timer.start(1000)
        else:
            self.sample_charts()

    def switch(self):
        self.light = not self.light
        self.setStyleSheet(theme(self.light))
        self.toggle.setText("   Dark mode" if self.light else "   Light mode")
        self.icons()

    def icons(self):
        color = "#086456" if self.light else "#83e4cb"
        decorate(self.pdf, "download", color)
        decorate(self.new, "plus", color)
        decorate(self.run, "scan", "#fff" if self.light else "#0b2e2b")

    def find_guide(self):
        self.go(3)
        self.search.setFocus()
        self.search.selectAll()

    def show_guide(self):
        i = self.grid.currentRow()
        if i < 0:
            return
        self.search.clear()
        self.topics.setCurrentRow(
            next(k for k, r in enumerate(CAT) if r["Key"] == self.visible_rows[i]["Key"])
        )
        self.go(3)
        self.topics.setFocus()

    def previous_page(self):
        if self.trail:
            self.go(self.trail.pop(), False)

    def go(self, i, remember=True):
        if remember and i != self.stack.currentIndex():
            self.trail = (self.trail + [self.stack.currentIndex()])[-25:]
        self.heading.setText(self.names[i])
        self.stack.setCurrentIndex(i)
        for j, b in enumerate(self.nav):
            b.setChecked(i == j)
        self.status.setText(
            [
                "Live usage stays in memory. Scan details include hardware, startup and event data. Network tests are optional.",
                "Compare saved scans from this PC. Gaps indicate an unavailable reading.",
                "History is encrypted for your Windows account. Exported PDFs are separate. Keep private details out of notes.",
                "Select any of the 15 checks for its rule, next action and retest.",
                "No automatic changes. Windows settings and service actions require a separate click.",
            ][i]
            if not self.preview
            else "Sample tickets stay in this window. Repairs are disabled. Uninstall affects the real app."
        )

    def info(self, s):
        QMessageBox.information(self, "Coastal Diagnostics", s)

    def confirm(self, s):
        return (
            QMessageBox.question(
                self, "Confirm action", s, QMessageBox.Yes | QMessageBox.No, QMessageBox.No
            )
            == QMessageBox.Yes
        )

    def overview(self, l):
        bar = row(l)
        bar.addWidget(label("Resource usage", "sub"))
        bar.addWidget(label("Last 60 seconds" if not self.preview else "Simulated minute", "dim"))
        bar.addStretch()
        self.pause = button("Pause live view", self.freeze)
        bar.addWidget(self.pause)
        self.run = button("Run scan", self.scan, "primary")
        bar.addWidget(self.run)
        for b in [self.pause, self.run]:
            b.setEnabled(not self.preview)
            b.setVisible(not self.preview)
        if self.preview:
            self.examples = Selector()
            self.examples.setAccessibleName("Sample case")
            self.examples.addItems([x["title"] for x in EXAMPLES])
            bar.addWidget(self.examples)
            self.examples.currentIndexChanged.connect(self.sample)
        self.graphs = []
        self.numbers = []
        charts = row(l)
        for name, icon, color in zip(
            ["CPU load", "Memory used", "Disk used"],
            ["cpu", "ram", "disk"],
            ["#0aa78c", "#3987e2", "#a074cd"],
        ):
            col = panel(charts, pad=12, stretch=1)
            a = row(col)
            a.setSpacing(6)
            badge = label()
            badge.setPixmap(glyph(icon, color, 19))
            a.addWidget(badge)
            a.addWidget(label(name, "dim"))
            a.addStretch()
            v = label("—", "number")
            a.addWidget(v)
            self.numbers.append(v)
            g = Trace(color)
            col.addWidget(g)
            self.graphs.append(g)
        self.priority = label("", "tag", True)
        self.priority.setStyleSheet("border-left:3px solid #0aa78c;padding:3px 9px;")
        l.addWidget(self.priority)
        bar = row(l)
        self.last = label("Scan results", "scanid")
        bar.addWidget(self.last)
        bar.addStretch()
        self.details = button("Scan details", self.inspect)
        bar.addWidget(self.details)
        self.new = button("Create ticket", self.from_check)
        bar.addWidget(self.new)
        self.pdf = button("Export PDF", lambda: self.export(self.scans[0]))
        bar.addWidget(self.pdf)
        self.icons()
        controls = row(l)
        controls.setSpacing(4)
        self.filters = {}
        for key in ("All", "Review", "Unknown", "OK", "Info"):
            b = button(key, lambda key=key: self.filter_grid(key), "filter")
            b.setCheckable(True)
            controls.addWidget(b)
            self.filters[key] = b
        controls.addStretch()
        self.summary = label("", "dim", True)
        controls.addWidget(self.summary)
        self.grid = table(l, ["Check", "Category", "Reading", "Status"])
        self.grid.setAccessibleName("Scan results")
        self.grid.setItemDelegateForColumn(3, Badge(self.grid))
        self.grid.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.empty = QFrame()
        self.empty.setObjectName("panel")
        emptybox = box(self.empty, pad=20)
        emptybox.addStretch()
        emptybox.addWidget(label("Start with a baseline scan", "sub"), 0, Qt.AlignCenter)
        emptybox.addWidget(
            label(
                "Choose Run scan for 15 core checks plus hardware, startup and event details.",
                "dim",
                True,
            ),
            0,
            Qt.AlignCenter,
        )
        emptybox.addStretch()
        l.addWidget(self.empty, 1)
        self.grid.doubleClicked.connect(lambda *_: self.show_guide())
        self.grid.currentCellChanged.connect(self.explain)
        tip = panel(l, True, 12)
        self.hint = label("", "normal", True)
        self.hint.setMinimumHeight(42)
        tip.addWidget(self.hint, 1)
        self.guidebutton = button("Open guide", self.show_guide)
        tip.addWidget(self.guidebutton)

    def inspect(self):
        if self.job or not self.scans:
            return
        dialog = DetailDialog(self)
        dialog.exec()
        dialog.deleteLater()

    def sample(self, i):
        if self.preview:
            self.scanned(sample_rows(i))
            self.sample_charts()

    def sample_charts(self):
        data = {r["Key"]: r["Reading"] for r in self.rows}
        for j, key in enumerate(["cpuPercent", "memoryFreePercent", "diskFreePercent"]):
            g = self.graphs[j]
            g.points = []
            x = data.get(key)
            if j and x is not None:
                x = 100 - x
            for t in range(-59, 1):
                delta = [
                    10 * math.sin(t * 0.38)
                    + 6 * math.sin(t * 1.7)
                    + (20 if t in (-44, -30, -29) else 0),
                    3 * math.sin(t * 0.14) + 1.2 * math.sin(t * 0.71),
                    t * 0.029,
                ][j]
                g.push(None if x is None else max(0, min(100, x + delta)))
            self.numbers[j].setText("—" if x is None else f"{x:.0f}%")

    def filter_grid(self, key):
        for name, b in self.filters.items():
            count = sum(name == "All" or r["Status"] == name for r in self.rows)
            b.setVisible(bool(self.rows))
            b.setText(f"{name}  {count}")
            b.setEnabled(count > 0)
            b.setChecked(name == key)
        self.visible_rows = [r for r in self.rows if key == "All" or r["Status"] == key]
        self.new.setEnabled(bool(self.visible_rows))
        self.guidebutton.setEnabled(bool(self.visible_rows))
        populate(
            self.grid,
            [[r[k] for k in ("Check", "Group", "Value", "Status")] for r in self.visible_rows],
        )
        self.grid.scrollToTop()

    def freeze(self):
        if self.timer.isActive():
            self.timer.stop()
            self.pause.setText("Resume live view")
        else:
            psutil.cpu_percent()
            self.timer.start(1000)
            self.pause.setText("Pause live view")

    def tick(self):
        for g, num, x in zip(self.graphs, self.numbers, live()):
            g.push(x)
            num.setText(f"{x:.0f}%" if x is not None else "—")

    def explain(self, *args):
        i = self.grid.currentRow()
        if i >= 0:
            r = self.visible_rows[i]
            self.hint.setText(
                r["Check"]
                + "   /   "
                + (
                    r["Action"]
                    if r["Status"] == "Review"
                    else (
                        "Reading unavailable. Confirm manually if relevant."
                        if r["Status"] == "Unknown"
                        else r["Context"]
                    )
                )
            )

    def work(self, fn, done):
        if self.job is not None:
            return
        self.job = Job(fn, self)
        self.job.result.connect(done)
        self.job.finished.connect(self.unbusy)
        self.details.setEnabled(False)
        self.clear_dns.setEnabled(False)
        self.run.setEnabled(False)
        self.service.setEnabled(False)
        self.job.start()

    def unbusy(self):
        self.job.deleteLater()
        self.job = None
        self.clear_dns.setEnabled(not self.preview)
        self.details.setEnabled(bool(self.scans))
        self.run.setEnabled(not self.preview)
        self.service.setEnabled(not self.preview)
        self.run.setText("Run scan")

    def closeEvent(self, e):
        if self.job:
            e.ignore()
            self.info("Wait for the current Windows operation to finish.")
            return
        if (
            self.note.toPlainText().strip()
            or any(v.strip() for k, v in self.drafts.items() if k != self.tid)
        ) and not self.confirm("Discard unsaved ticket notes and close?"):
            e.ignore()
            return
        e.accept()

    def scan(self):
        if self.preview:
            return
        self.run.setText("Reading Windows…")
        self.work(collect, self.scanned)

    def scanned(self, data):
        if not data:
            self.info("Could not collect readings. The previous scan is unchanged.")
            return
        self.store.record(data)
        self.refresh()

    def refresh(self):
        self.scans = self.store.all("SELECT * FROM scans ORDER BY id DESC")
        self.rows = []
        if self.scans:
            s = self.scans[0]
            raw = json.loads(s["results"])
            focus = summarize(raw)[0]
            preferred = {
                "Printing is blocked": ["spoolerRunning", "queuedJobs"],
                "Check storage first": ["drivesHealthy"],
                "Check the connection first": ["adapterUp", "defaultRoute"],
                "Verify the update": ["lastUpdateSucceeded", "restartPending"],
            }.get(focus, [])
            self.rows = sorted(
                raw,
                key=lambda r: (
                    ["Review", "Unknown", "OK", "Info"].index(r["Status"]),
                    preferred.index(r["Key"]) if r["Key"] in preferred else 50,
                ),
            )
            self.last.setText(
                "Scan #" + str(s["id"]) + "    ·    " + s["created"][:16].replace("T", "  ")
            )
            self.summary.setText("")
        else:
            self.summary.setText("No saved scans")
            self.hint.setText("A scan reads Windows settings and services. It makes no repairs.")
        self.priority.setVisible(bool(self.rows))
        self.details.setEnabled(bool(self.rows) and not self.job)
        if self.rows:
            title, action = summarize(json.loads(self.scans[0]["results"]))
            self.priority.setText(title + "   /   " + action)
        self.pdf.setEnabled(bool(self.rows))
        self.grid.setVisible(bool(self.rows))
        self.empty.setVisible(not self.rows)
        self.filter_grid("All")
        for selector in (self.after, self.before):
            selector.blockSignals(True)
            selector.clear()
            for s in self.scans:
                selector.addItem("#" + str(s["id"]) + "  " + s["created"][:16].replace("T", " "))
                selector.setItemData(selector.count() - 1, s["created"], Qt.ToolTipRole)
            selector.blockSignals(False)
        if len(self.scans) > 1:
            self.before.setCurrentIndex(1)
        self.compare()
        self.list_tickets()

    def history(self, l):
        a = row(l)
        self.after = Selector()
        self.before = Selector()
        for title, s in [("Scan", self.after), ("Baseline", self.before)]:
            a.addWidget(label(title, "dim"))
            a.addWidget(s, 1)
            s.currentIndexChanged.connect(self.compare)
        self.history_details = button("Scan details", self.inspect_saved)
        a.addWidget(self.history_details)
        self.history_pdf = button(
            "Export scan", lambda: self.export(self.scans[self.after.currentIndex()])
        )
        a.addWidget(self.history_pdf)
        self.after.setAccessibleName("Selected scan")
        self.before.setAccessibleName("Baseline scan")
        self.hist = table(l, ["Check", "Baseline", "Selected", "Status change", "Flagged"])
        self.hist.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        l.addWidget(
            label(
                "Flagged shows how often a check needed review in the last ten scans.", "dim", True
            )
        )

    def inspect_saved(self):
        if self.job or not self.scans:
            return
        dialog = DetailDialog(self, self.scans[self.after.currentIndex()])
        dialog.exec()
        dialog.deleteLater()

    def compare(self, *args):
        self.history_details.setEnabled(bool(self.scans))
        self.history_pdf.setEnabled(bool(self.scans))
        if not self.scans:
            return
        sets = [{r["Key"]: r for r in json.loads(s["results"])} for s in self.scans]
        rows = []
        for k, r in sets[self.after.currentIndex()].items():
            b = sets[self.before.currentIndex()][k] if len(sets) > 1 else None
            change = (
                "—"
                if not b
                else ("Same" if b["Status"] == r["Status"] else b["Status"] + " → " + r["Status"])
            )
            rows.append(
                [
                    r["Check"],
                    b["Value"] if b else "—",
                    r["Value"],
                    change,
                    str(sum(s[k]["Status"] == "Review" for s in sets[:10]))
                    + " / "
                    + str(min(10, len(sets))),
                ]
            )
        populate(self.hist, rows)

    def tickets(self, l):
        a = row(l)
        self.subject = QLineEdit()
        self.subject.setMaxLength(105)
        self.subject.setPlaceholderText("Brief issue title")
        a.addWidget(self.subject, 1)
        self.attach = QCheckBox("Attach latest scan")
        a.addWidget(self.attach)
        self.bound = None
        self.attach.toggled.connect(self.pin)
        a.addWidget(button("New ticket", self.create, "primary"))
        self.ticketlist = table(l, ["ID", "Issue", "Status", "Updated"])
        self.ticketlist.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.ticketlist.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.ticketlist.setItemDelegateForColumn(2, Badge(self.ticketlist))
        self.ticketlist.currentCellChanged.connect(self.detail)
        a = row(l)
        self.ticketname = label("Select a ticket", "sub", True)
        a.addWidget(self.ticketname, 1)
        self.recheck = button("Link retest", self.link_retest)
        a.addWidget(self.recheck)
        self.ticket_pdf = button("Export case PDF", self.case_report)
        a.addWidget(self.ticket_pdf)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        l.addWidget(self.log, 1)
        self.note = QPlainTextEdit()
        self.note.setPlaceholderText("Add an observation or the result of a retest…")
        self.note.setFixedHeight(70)
        l.addWidget(self.note)
        a = row(l)
        self.add = button("Save note", self.save_note)
        a.addWidget(self.add)
        a.addStretch()
        self.next = button("Start investigation", self.advance, "primary")
        a.addWidget(self.next)
        self.drafts = {}

    def pin(self, on):
        self.bound = self.scans[0]["id"] if on and self.scans else None
        self.attach.setText(
            "Attach scan #" + str(self.bound) if self.bound else "Attach latest scan"
        )

    def link_retest(self):
        t = self.cases[self.ticketlist.currentRow()]
        options = [s for s in self.scans if s["id"] > t["scan"]]
        if not options:
            self.info(
                "Choose Printing follow-up in Overview, then return here."
                if self.preview
                else "Run another scan after the fix, then return here."
            )
            return
        names = ["#" + str(s["id"]) + "    " + s["created"][:19].replace("T", " ") for s in options]
        name, ok = QInputDialog.getItem(
            self, "Link retest", "Choose the scan taken after the change.", names, 0, False
        )
        if not ok:
            return
        scan = options[names.index(name)]
        if self.retest_id and not self.confirm(
            "Use this retest instead of the previous one? Both scans will remain in history."
        ):
            return
        self.store.retest(t["id"], scan["id"])
        self.list_tickets()

    def from_check(self):
        if self.grid.currentRow() < 0:
            return
        self.go(2)
        self.subject.setText(self.visible_rows[self.grid.currentRow()]["Check"] + " follow-up")
        self.attach.setChecked(True)
        self.pin(True)
        self.subject.setFocus()

    def create(self):
        if self.attach.isChecked() and not self.bound:
            self.info("Run a scan first or uncheck Attach latest scan.")
            return
        try:
            i = self.store.create(self.subject.text(), self.bound)
        except ValueError as e:
            self.info(str(e))
            return
        self.subject.clear()
        self.attach.setChecked(False)
        self.list_tickets(i)

    def list_tickets(self, select=None):
        active = select or self.tid
        self.cases = self.store.all("SELECT * FROM tickets ORDER BY id DESC")
        populate(
            self.ticketlist,
            [
                [
                    f"CD-{t['id']:04}",
                    t["title"],
                    STAGES[t["stage"]],
                    t["updated"][:16].replace("T", " "),
                ]
                for t in self.cases
            ],
        )
        for i, t in enumerate(self.cases):
            if t["id"] == active:
                self.ticketlist.selectRow(i)
        self.detail()

    def detail(self, *args):
        if self.tid:
            self.drafts[self.tid] = self.note.toPlainText()
        i = self.ticketlist.currentRow()
        for w in (self.next, self.add, self.note, self.ticket_pdf, self.recheck):
            w.setEnabled(i >= 0)
        if i < 0:
            return
        t = self.cases[i]
        self.tid = t["id"]
        self.note.setPlainText(self.drafts.get(self.tid, ""))
        self.ticketname.setText(
            t["title"] + ("    /    Scan #" + str(t["scan"]) if t["scan"] else "")
        )
        linked = self.store.all("SELECT scan FROM retests WHERE ticket=?", self.tid)
        self.retest_id = linked[0]["scan"] if linked else None
        self.recheck.setEnabled(bool(t["scan"]))
        self.recheck.setText("Retest #" + str(self.retest_id) if linked else "Link retest")
        self.ticket_pdf.setEnabled(bool(t["scan"]))
        self.next.setText(
            ["Start investigation", "Await verification", "Verify and resolve", "Reopen ticket"][
                t["stage"]
            ]
        )
        self.entries = [
            n["created"][:19].replace("T", "  ") + "   /   " + n["body"]
            for n in self.store.all("SELECT * FROM notes WHERE ticket=? ORDER BY id", self.tid)
        ]
        if self.retest_id:
            pair = [
                json.loads(next(s["results"] for s in self.scans if s["id"] == i))
                for i in (t["scan"], self.retest_id)
            ]
            diff = changes(*pair)
            self.entries.append(
                "Scan #"
                + str(t["scan"])
                + " to #"
                + str(self.retest_id)
                + "   /   "
                + (
                    "; ".join(k + " " + a + " → " + b for k, a, b in diff)
                    or "No change in the 15 core readings."
                )
            )
        self.log.setPlainText("\n\n".join(self.entries))
        self.log.verticalScrollBar().setValue(self.log.verticalScrollBar().maximum())

    def save_note(self):
        try:
            self.store.note(self.tid, self.note.toPlainText())
        except ValueError as e:
            self.info(str(e))
            return
        self.note.clear()
        self.list_tickets()

    def advance(self):
        if self.note.toPlainText().strip():
            self.info("Save your pending note first.")
            return
        stage = self.cases[self.ticketlist.currentRow()]["stage"]
        summary = ""
        verified = False
        if stage == 2:
            summary, ok = QInputDialog.getMultiLineText(
                self, "Resolution", "What changed and how was it tested?"
            )
            if not ok or not summary.strip():
                return
            verified = self.confirm(
                "Did you repeat the affected task and obtain confirmation from the user?"
            )
            if not verified:
                return
        self.store.advance(self.tid, summary, verified)
        self.list_tickets()

    def case_report(self):
        t = self.cases[self.ticketlist.currentRow()]
        if not t["scan"]:
            self.info(
                "This ticket has no diagnostic scan. Create a ticket with Attach latest scan for a combined PDF."
            )
            return
        if self.note.toPlainText().strip():
            self.info("Save your pending note first.")
            return
        if self.confirm(
            "Include this ticket title and saved notes in the PDF? Check them for private details first."
        ):
            self.export(
                next(s for s in self.scans if s["id"] == t["scan"]),
                (
                    f"CD-{self.tid:04}   /   " + STAGES[t["stage"]] + "   /   " + t["title"],
                    self.entries,
                ),
            )

    def export(self, s, ticket=None):
        path, _ = QFileDialog.getSaveFileName(
            self, "Save private report", f"Coastal-Scan-{s['id']}.pdf", "PDF (*.pdf)"
        )
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            self.info("Choose a file ending in .pdf.")
            return
        try:
            data = render(json.loads(s["results"]), s["created"], ticket, self.preview)
            file = QSaveFile(path)
            if (
                not file.open(QIODevice.WriteOnly)
                or file.write(data) != len(data)
                or not file.commit()
            ):
                raise OSError()
            self.status.setText("PDF saved locally.")
        except Exception:
            self.info("Unable to create PDF. Check the destination and Windows fonts.")

    def knowledge(self, l):
        backrow = row(l)
        backrow.addWidget(button("Back to results", lambda: self.go(0)))
        backrow.addWidget(label("Ctrl+K to search    ·    Alt+Left to go back", "dim"))
        backrow.addStretch()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search by symptom or check   (Ctrl+K)")
        self.search.setClearButtonEnabled(True)
        l.addWidget(self.search)
        a = row(l)
        self.topics = QListWidget()
        a.addWidget(self.topics, 2)
        self.article = QTextEdit()
        self.article.setReadOnly(True)
        a.addWidget(self.article, 4)
        self.topics.currentRowChanged.connect(self.read)
        self.search.textChanged.connect(self.filter)
        self.filter("")

    def filter(self, q):
        self.filtered = [r for r in CAT if q.casefold() in " ".join(r.values()).casefold()]
        self.topics.clear()
        self.topics.addItems([r["Check"] for r in self.filtered])
        if self.filtered:
            self.topics.setCurrentRow(0)
        else:
            self.article.setPlainText("No matches. Try a shorter phrase.")

    def read(self, i):
        if i < 0:
            return
        import html

        r = self.filtered[i]
        self.article.setHtml(
            "<h2>"
            + r["Check"]
            + "</h2>"
            + "".join(
                '<p style="font-size:13px;font-weight:bold">'
                + title
                + '</p><p style="line-height:140%">'
                + html.escape(r[k])
                + "</p>"
                for title, k in [
                    ("WHEN TO REVIEW", "Rule"),
                    ("WHAT IT MEANS", "Context"),
                    ("NEXT ACTION", "Action"),
                    ("HOW TO VERIFY", "Verify"),
                ]
            )
        )

    def repairs(self, l):
        for title, desc, btn, action in [
            (
                "Restore printing",
                "Start the print spooler only if stopped and enabled. Queued documents may print. Confirm the destination and permission first. No jobs are deleted.",
                "Start spooler",
                self.spool,
            ),
            (
                "Recover disk space",
                "Inspect storage categories. Review files with the owner before selecting anything to remove. Return and scan again.",
                "Storage settings",
                lambda: self.settings("storagesense"),
            ),
            (
                "Check a failed update",
                "Review the latest result and pending restart. Save open work and agree on a maintenance window with the user.",
                "Windows Update",
                lambda: self.settings("windowsupdate"),
            ),
            (
                "Refresh DNS cache",
                "Clear cached lookups only after checking the connection. The next lookup will query DNS again.",
                "Clear DNS cache",
                self.flush,
            ),
            (
                "Restore connectivity",
                "Check the expected Wi-Fi, Ethernet or VPN connection. Retry the affected application after reconnecting.",
                "Network settings",
                lambda: self.settings("network-status"),
            ),
        ]:
            a = panel(l, True, 10)
            v = box(gap=4)
            a.addLayout(v, 1)
            v.addWidget(label(title, "sub"))
            v.addWidget(label(desc, "dim", True))
            b = button(btn, action)
            b.setEnabled(not self.preview)
            a.addWidget(b)
            if action == self.spool:
                self.service = b
            if action == self.flush:
                self.clear_dns = b
        self.outcome = label(
            "Retest the original task and record the result in Tickets.", "tag", True
        )
        l.addWidget(self.outcome)
        l.addStretch()

    def settings(self, area):
        if not self.preview and self.confirm(
            "Open Windows Settings? You control all changes there."
        ):
            if not QDesktopServices.openUrl(QUrl("ms-settings:" + area)):
                self.info("Open the corresponding page manually in Windows Settings.")

    def flush(self):
        if (
            self.preview
            or self.job
            or not self.confirm(
                "Clear the Windows DNS cache for all applications? Some names may take longer to resolve until the cache is rebuilt."
            )
        ):
            return
        self.outcome.setText("Refreshing DNS…")
        self.work(
            lambda: flush_cache(True),
            lambda text: self.outcome.setText(
                text or "Unable to confirm the refresh. Check Windows permissions."
            ),
        )

    def spool(self):
        if self.preview or not self.confirm(
            "Start the local Print Spooler if stopped? Waiting jobs may print immediately. Proceed only with authorization."
        ):
            return
        self.outcome.setText("Checking the spooler…")
        self.work(
            lambda: start_spooler(True),
            lambda result: self.outcome.setText(
                result
                or "Start could not be verified. Check service permissions and state before retrying."
            ),
        )


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    if "--uninstall" in sys.argv:
        return uninstall_ui.standalone()
    preview = "--preview" in sys.argv
    if "--self-test" in sys.argv:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            db = Vault(path)
            window = Desk(db, False)
            errors = []
            window.info = errors.append
            window.run.click()
            while window.job is not None:
                app.processEvents()
                QThread.msleep(20)
            rows = window.rows
            if errors or len(rows) != 15 or not render(rows, stamp()).startswith(b"%PDF"):
                return 2
            if window.grid.rowCount() != 15 or len(window.nav) != 5:
                return 3
            window.from_check()
            window.create()
            window.note.setPlainText("Test note")
            window.save_note()
            window.advance()
            window.advance()
            db.advance(window.tid, "Retest complete", True)
            window.list_tickets()
            window.advance()
            data = render(rows, stamp(), ("Test ticket", window.entries))
            window.close()
            db.close()
            db = Vault(path)
            ticket = db.all("SELECT * FROM tickets")[0]
            ok = (
                ticket["stage"] == 1
                and ticket["scan"] == 1
                and len(db.all("SELECT * FROM scans")) == 1
                and len(db.all("SELECT * FROM notes")) == 6
                and data.startswith(b"%PDF")
            )
            db.close()
            if errors or not ok:
                return 4
            return sum(r["Status"] == "Unknown" for r in rows) + 20
    try:
        if preview:
            db = Store(":memory:")
            for index in [3, 0]:
                db.record(sample_rows(index))
            db.create("Printer queue stalled", 2)
        else:
            folder = Path(os.environ["LOCALAPPDATA"]) / "Coastal Diagnostics" / "Data"
            folder.mkdir(parents=True, exist_ok=True)
            try:
                db = Vault(folder)
            except BlockingIOError:
                QMessageBox.information(
                    None,
                    "Coastal Diagnostics",
                    "The history is already in use. Close the other window first.",
                )
                return 1
            except Exception:
                if (
                    not (folder / "previous.vault").exists()
                    or QMessageBox.question(
                        None,
                        "Restore history",
                        "History could not be read. Restore the previous save for this Windows account? The unreadable file will be kept.",
                        QMessageBox.Yes | QMessageBox.No,
                        QMessageBox.No,
                    )
                    != QMessageBox.Yes
                ):
                    raise
                db = Vault(folder, True)
        window = Desk(db, preview)
    except Exception:
        QMessageBox.critical(
            None,
            "Coastal Diagnostics",
            "Could not start. Check the data folder and database access.",
        )
        return 1

    def error(kind, value, tb):
        QMessageBox.warning(
            window,
            "Coastal Diagnostics",
            "Operation failed. Check file access and available storage. Verify the last change before retrying.",
        )

    sys.excepthook = error
    area = app.primaryScreen().availableGeometry()
    window.resize(min(1210, area.width() - 20), min(790, area.height() - 50))
    window.show()
    return uninstall_ui.run_session(app, window, db)


if __name__ == "__main__":
    sys.exit(main())
