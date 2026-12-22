import datetime
import json
import sqlite3
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parent
VERSION = "4.2.0"
from system_readings import MAC, MONITOR, VOLUME

EXAMPLES = []
CAT = json.loads(
    (ROOT / "guide.json")
    .read_text("utf8")
    .replace("Task Manager", MONITOR)
    .replace("SYSTEMVERSION", "macOS version" if MAC else "Kernel version")
    .replace("REPORTS", "user .ips and .crash reports" if MAC else ".crash reports in /var/crash")
)
SYSTEM = VOLUME
STAGES = ["Open", "Investigating", "Awaiting verification", "Resolved"]
FLAGS = {
    "spoolerRunning": ("Stopped", "Running"),
    "adapterUp": ("Down", "Up"),
    "defaultRoute": ("Absent", "Present"),
    "dnsConfigured": ("None", "Configured"),
    "volumeWritable": ("Read-only", "Writable"),
}
# threshold, flag when high, unit, maximum
LIMIT = {
    "diskFreePercent": (15, False, "%", 100),
    "memoryFreePercent": (10, False, "%", 100),
    "cpuPercent": (90, True, "%", 100),
    "uptimeDays": (14, True, " days", 36500),
    "batteryCapacity": (80, False, "%", 150),
    "queuedJobs": (5, True, " jobs", 1000000),
    "recentReports": (1, True, " / 7d", 1000000),
    "batteryCharge": (15, False, "%", 100),
    "swapPercent": (80, True, "%", 100),
}


def evaluate(data):
    results = []
    for definition in CAT:
        r = definition.copy()
        k = r["Key"]
        x = data.get(k)
        status = "Unknown"
        value = "Unavailable"
        if (
            k == "osVersion"
            and isinstance(x, str)
            and 0 < len(x) <= 16
            and all(c in "0123456789." for c in x)
        ):
            value = x
            status = "Info"
        elif k in FLAGS and type(x) is bool:
            value = FLAGS[k][x]
            status = "OK" if x else "Review"
        elif k in LIMIT:
            t, high, suffix, maximum = LIMIT[k]
            if (
                type(x) in (float, int)
                and 0 <= x <= maximum
                and (k not in ("batteryCapacity") or x > 0)
                and (k not in ("queuedJobs", "recentReports") or int(x) == x)
            ):
                status = "Review" if (x >= t) == high else "OK"
                value = (f"<{t}" if x < t and round(x, 2) == t else f"{round(x, 2):g}") + suffix
        r.update(Status=status, Value=value, Reading=x if status != "Unknown" else None)
        results.append(r)
    return results


def safe(fn):
    try:
        return fn()
    except Exception:
        return None


def live():
    return [
        safe(psutil.cpu_percent),
        safe(lambda: psutil.virtual_memory().percent),
        safe(lambda: psutil.disk_usage(SYSTEM).percent),
    ]


def stamp():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS scans(id INTEGER PRIMARY KEY, created TEXT, results TEXT);
        CREATE TABLE IF NOT EXISTS tickets(id INTEGER PRIMARY KEY, title TEXT, stage INTEGER, updated TEXT, scan INTEGER, summary TEXT);
        CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY, ticket INTEGER, created TEXT, body TEXT);
        CREATE TABLE IF NOT EXISTS retests(ticket INTEGER PRIMARY KEY, scan INTEGER NOT NULL);
        PRAGMA user_version=1;
        """)

    def all(self, sql, *args):
        return self.db.execute(sql, args).fetchall()

    def record(self, rows):
        with self.db:
            return self.db.execute(
                "INSERT INTO scans(created,results) VALUES(?,?)", (stamp(), json.dumps(rows))
            ).lastrowid

    def create(self, title, scan=None):
        if not title.strip():
            raise ValueError("Enter a short issue title.")
        with self.db:
            i = self.db.execute(
                "INSERT INTO tickets(title,stage,updated,scan,summary) VALUES(?,0,?,?,'')",
                (title.strip(), stamp(), scan),
            ).lastrowid
            self._log(i, "Ticket opened")
            return i

    def _log(self, i, body):
        self.db.execute("INSERT INTO notes(ticket,created,body) VALUES(?,?,?)", (i, stamp(), body))
        self.db.execute("UPDATE tickets SET updated=? WHERE id=?", (stamp(), i))

    def note(self, i, body):
        if not body.strip():
            raise ValueError("Enter a note first.")
        with self.db:
            self._log(i, body.strip())

    def retest(self, i, scan):
        ticket = self.all("SELECT scan FROM tickets WHERE id=?", i)[0]
        if (
            not ticket["scan"]
            or scan <= ticket["scan"]
            or not self.all("SELECT id FROM scans WHERE id=?", scan)
        ):
            raise ValueError("Choose a scan newer than the original.")
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO retests VALUES(?,?)", (i, scan))
            self._log(i, "Retest linked to scan #" + str(scan))

    def advance(self, i, summary="", verified=False):
        with self.db:
            stage = self.all("SELECT stage FROM tickets WHERE id=?", i)[0][0]
            if stage == 2 and (not verified or not summary.strip()):
                raise ValueError(
                    "Retest and confirm the outcome with the user. Add a resolution summary."
                )
            new = 1 if stage == 3 else stage + 1
            self.db.execute(
                "UPDATE tickets SET stage=?,summary=? WHERE id=?",
                (new, summary.strip() if new == 3 else "", i),
            )
            self._log(
                i,
                ("Reopened" if stage == 3 else STAGES[new])
                + (" · User confirmed after retest. " + summary.strip() if new == 3 else ""),
            )
