import datetime
import json
import os
import sqlite3
import sys
import time
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parent
VERSION = "4.1.0"
EXAMPLES = json.loads((ROOT / "examples.json").read_text("utf8"))
CAT = json.loads((ROOT / "guide.json").read_text("utf8"))
SYSTEM = os.environ.get("SystemDrive", "C:") + "\\"
STAGES = ["Open", "Investigating", "Awaiting verification", "Resolved"]
FLAGS = {
    "spoolerRunning": ("Stopped", "Running"),
    "adapterUp": ("Down", "Up"),
    "defaultRoute": ("Absent", "Present"),
    "dnsConfigured": ("None", "Configured"),
    "lastUpdateSucceeded": ("Incomplete", "Succeeded"),
    "restartPending": ("No", "Yes"),
    "drivesHealthy": ("Warning", "Healthy"),
}
# threshold, flag when high, unit, maximum
LIMIT = {
    "diskFreePercent": (15, False, "%", 100),
    "memoryFreePercent": (10, False, "%", 100),
    "cpuPercent": (90, True, "%", 100),
    "uptimeDays": (14, True, " days", 36500),
    "batteryCapacity": (80, False, "%", 150),
    "queuedJobs": (5, True, " jobs", 1000000),
    "unexpectedShutdowns": (1, True, " / 7d", 1000000),
    "osBuild": (0, True, "", 999999),
}


def evaluate(data):
    results = []
    for definition in CAT:
        r = definition.copy()
        k = r["Key"]
        x = data.get(k)
        status = "Unknown"
        value = "Unavailable"
        if k in FLAGS and type(x) is bool:
            value = FLAGS[k][x]
            status = "Review" if x == (k == "restartPending") else "OK"
        elif k in LIMIT:
            t, high, suffix, maximum = LIMIT[k]
            if (
                type(x) in (float, int)
                and 0 <= x <= maximum
                and (k not in ("osBuild", "batteryCapacity") or x > 0)
                and (k not in ("osBuild", "queuedJobs", "unexpectedShutdowns") or int(x) == x)
            ):
                status = "Info" if k == "osBuild" else ("Review" if (x >= t) == high else "OK")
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


def collect():
    import pythoncom
    import win32com.client.dynamic as com
    import win32evtlog

    pythoncom.CoInitialize()
    try:
        return _measure(com, win32evtlog)
    finally:
        pythoncom.CoUninitialize()


def _measure(com, evt):
    def query(cls, fields, where="", namespace=r"root\cimv2"):
        srv = com.Dispatch("WbemScripting.SWbemLocator").ConnectServer(".", namespace)
        result = srv.ExecQuery("SELECT " + fields + " FROM " + cls + " " + where)
        return [tuple(row.Properties_.Item(f).Value for f in fields.split(",")) for row in result]

    def battery():
        def capacity(cls, field):
            return {
                name: int(v)
                for name, v in query(cls, "InstanceName," + field, namespace=r"root\wmi")
                if v and 0 < int(v) < 4294967295
            }

        design = capacity("BatteryStaticData", "DesignedCapacity")
        full = capacity("BatteryFullChargedCapacity", "FullChargedCapacity")
        if design and design.keys() == full.keys():
            return min(100 * full[key] / v for key, v in design.items())

    def health():
        states = [
            x
            for (x,) in query(
                "MSFT_PhysicalDisk", "HealthStatus", namespace=r"root\Microsoft\Windows\Storage"
            )
        ]
        if any(i in (1, 2) for i in states):
            return False
        if states and all(i == 0 for i in states):
            return True

    def update():
        search = com.Dispatch("Microsoft.Update.Session").CreateUpdateSearcher()
        search.Online = False
        total = min(50, search.GetTotalHistoryCount())
        if total:
            for event in search.QueryHistory(0, total):
                if event.Operation == 1 and event.ResultCode in (2, 3, 4, 5):
                    return event.ResultCode == 2

    def events():
        q = evt.EvtQuery(
            "System",
            evt.EvtQueryChannelPath,
            "*[System[Provider[@Name='EventLog'] and EventID=6008 and TimeCreated[timediff(@SystemTime) <= 604800000]]]",
        )
        n = 0
        while True:
            batch = evt.EvtNext(q, 64)
            if not batch:
                return n
            n += len(batch)

    def links():
        rows = query("Win32_NetworkAdapter", "NetConnectionStatus", "WHERE PhysicalAdapter = TRUE")
        if rows:
            return any(x == 2 for (x,) in rows)

    def route():
        rows = query("MSFT_NetRoute", "DestinationPrefix", namespace=r"root\StandardCimv2")
        if rows:
            return any(x in ("0.0.0.0/0", "::/0") for (x,) in rows)

    def dns():
        up = {
            i
            for i, s in query("Win32_NetworkAdapter", "InterfaceIndex,NetConnectionStatus")
            if s == 2
        }
        rows = [
            servers
            for i, servers in query(
                "MSFT_DNSClientServerAddress",
                "InterfaceIndex,ServerAddresses",
                namespace=r"root\StandardCimv2",
            )
            if i in up
        ]
        if rows:
            return any(rows)

    def spool():
        state = psutil.win_service_get("Spooler").status()
        if state in ("running", "stopped"):
            return state == "running"

    data = {
        "cpuPercent": safe(lambda: psutil.cpu_percent(0.45)),
        "diskFreePercent": safe(lambda: 100 - psutil.disk_usage(SYSTEM).percent),
        "memoryFreePercent": safe(lambda: 100 - psutil.virtual_memory().percent),
        "uptimeDays": safe(lambda: (time.time() - psutil.boot_time()) / 86400),
        "spoolerRunning": safe(spool),
        "adapterUp": safe(links),
        "dnsConfigured": safe(dns),
        "defaultRoute": safe(route),
        "batteryCapacity": safe(battery),
        "drivesHealthy": safe(health),
        "lastUpdateSucceeded": safe(update),
        "restartPending": safe(
            lambda: bool(com.Dispatch("Microsoft.Update.SystemInfo").RebootRequired)
        ),
        "queuedJobs": safe(
            lambda: int(
                query("Win32_PerfFormattedData_Spooler_PrintQueue", "Jobs", "WHERE Name='_Total'")[
                    0
                ][0]
            )
        ),
        "unexpectedShutdowns": safe(events),
        "osBuild": sys.getwindowsversion().build,
    }
    from insights import inspect_pc

    rows = evaluate(data)
    rows[0]["Details"] = safe(lambda: inspect_pc(query, evt)) or {}
    return rows


def start_spooler(approved):
    if approved is not True:
        return "Cancelled"
    import win32serviceutil

    svc = psutil.win_service_get("Spooler")
    if svc.status() != "stopped" or svc.start_type() == "disabled":
        return "Service state changed or disabled. No action taken."
    win32serviceutil.StartService("Spooler")
    win32serviceutil.WaitForServiceStatus("Spooler", 4, 6)
    return "Spooler running. Print a test page and repeat the scan."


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
