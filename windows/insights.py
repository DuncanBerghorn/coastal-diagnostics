"""Supplemental diagnostics. Never save identifiers, startup commands or event messages."""

import ctypes as ct
import http.client
import ipaddress
import os
import socket
import statistics
import subprocess
import time
from pathlib import Path

import psutil


def attempt(fn):
    try:
        return fn()
    except Exception:
        return None


def summarize(rows):
    flags = {r["Key"] for r in rows if r["Status"] == "Review"}
    val = {r["Key"]: r["Reading"] for r in rows}
    extra = rows[0].get("Details", {})
    if "drivesHealthy" in flags or extra.get("diskEvents"):
        return (
            "Check storage first",
            "Review backup status and disk events before making changes. A warning alone cannot identify a failed drive.",
        )
    if "spoolerRunning" in flags and val.get("queuedJobs"):
        jobs = int(val["queuedJobs"])
        return (
            "Printing is blocked",
            f"{jobs} job"
            + ("s" if jobs != 1 else "")
            + " waiting with the spooler stopped. Confirm the destination before starting it. Retest printing separately from any slowdown.",
        )
    if "adapterUp" in flags and "defaultRoute" in flags:
        return (
            "Check the connection first",
            "Windows reports no physical link or default route. Check the intended adapter or VPN before changing DNS.",
        )
    if "defaultRoute" in flags:
        return (
            "Check the default route",
            "Confirm the expected network or VPN, then test a connection in Scan details.",
        )
    if "dnsConfigured" in flags:
        return (
            "Check name resolution",
            "An active connection may lack a DNS server. Test name resolution before changing settings.",
        )
    if "restartPending" in flags and "lastUpdateSucceeded" in flags:
        return (
            "Verify the update",
            "Windows requested a restart after an incomplete update. Agree on a restart window, then review update history.",
        )
    if {"memoryFreePercent", "cpuPercent"} <= flags:
        return (
            "Check the workload",
            "CPU and memory are both under pressure. Repeat the slow task and watch for sustained demand in Task Manager.",
        )
    if flags:
        item = next(r for r in rows if r["Status"] == "Review")
        return (item["Check"], item["Action"])
    if extra.get("slowStarts"):
        return (
            "Check startup impact",
            "Windows logged slow app launches. Compare Startup in Scan details with the sign-in delay reported by the user.",
        )
    if extra.get("appEvents"):
        return (
            "Review application crashes",
            "Compare recent crash times with the reported issue in Event Viewer.",
        )
    if any(r["Status"] == "Unknown" for r in rows):
        return (
            "Some readings are unavailable",
            "Check the missing readings manually if they relate to the issue.",
        )
    return (
        "No core checks flagged",
        "Repeat the original task with the user. A clean scan alone cannot confirm a fix.",
    )


def events(evt, channel, expr):
    q = evt.EvtQuery(
        channel,
        evt.EvtQueryChannelPath,
        "*[System[(" + expr + ") and TimeCreated[timediff(@SystemTime) <= 604800000]]]",
    )
    count = 0
    while count < 1000:
        items = evt.EvtNext(q, 32)
        if not items:
            break
        count += len(items)
    return min(1000, count)


def inspect_pc(query, evt):
    ns = r"root\Microsoft\Windows\Storage"

    def disks():
        data = query("MSFT_PhysicalDisk", "DeviceId,HealthStatus,Size", namespace=ns)
        counters = (
            attempt(
                lambda: query(
                    "MSFT_StorageReliabilityCounter", "DeviceId,Temperature", namespace=ns
                )
            )
            or []
        )
        temps = {str(k): int(t) for k, t in counters if t and 0 < int(t) < 151}
        return [
            [
                round(int(size) / 2**30),
                {0: "Healthy", 1: "Warning", 2: "Unhealthy"}.get(state, "Unavailable"),
                temps.get(str(k)),
            ]
            for k, state, size in data
            if size
        ]

    def startups():
        items = query("Win32_StartupCommand", "Name,Location")
        counts = [0, 0, 0]
        for _, loc in items:
            scope = str(loc).lower()
            counts[
                0
                if "hklm" in scope or "machine" in scope or "common" in scope
                else 1
                if "hku" in scope or "hkcu" in scope or "startup" in scope
                else 2
            ] += 1
        return counts + [len(items) - len(set(str(x[0]).strip().casefold() for x in items))]

    return dict(
        cpu=attempt(lambda: query("Win32_Processor", "Name")[0][0].strip()),
        cores=attempt(lambda: psutil.cpu_count(logical=False)),
        threads=attempt(psutil.cpu_count),
        ram=attempt(lambda: round(psutil.virtual_memory().total / 2**30, 1)),
        disks=attempt(disks),
        startup=attempt(startups),
        slowStarts=attempt(
            lambda: events(
                evt, "Microsoft-Windows-Diagnostics-Performance/Operational", "EventID=101"
            )
        ),
        diskEvents=attempt(
            lambda: events(
                evt, "System", "Provider[@Name='disk'] and (EventID=7 or EventID=51 or EventID=153)"
            )
        ),
        appEvents=attempt(
            lambda: events(
                evt, "Application", "Provider[@Name='Application Error'] and EventID=1000"
            )
        ),
    )


def detail_sections(rows):
    d = rows[0].get("Details", {})

    def fmt(x, end=""):
        return "Unavailable" if x is None else str(x) + end

    def field(k):
        return next((r["Value"] for r in rows if r["Key"] == k), "Unavailable")

    cpu, ram, drives, st = (d.get(k) for k in ("cpu", "ram", "disks", "startup"))

    def count(k):
        return "1,000+" if d.get(k) == 1000 else fmt(d.get(k))

    hw = [
        ("Processor", fmt(cpu)),
        ("Physical cores / threads", fmt(d.get("cores")) + " / " + fmt(d.get("threads"))),
        ("Usable memory", fmt(ram, " GiB")),
        ("Windows build", field("osBuild")),
        ("Battery capacity", field("batteryCapacity")),
    ]
    disk = [("Free on system drive", field("diskFreePercent"))]
    for i, (size, state, t) in enumerate(drives or [], 1):
        disk.append((f"Drive {i}   /   {size} GiB", state + "   ·   " + fmt(t, " °C")))
    if not drives:
        disk.extend([("Drive health", field("drivesHealthy")), ("Temperature", "Unavailable")])
    boot = [("Startup entries", fmt(sum(st[:3]) if st else None))]
    if st:
        boot += list(
            zip(
                ["Machine-wide", "User locations", "Other locations", "Repeated names"],
                map(str, st),
            )
        )
    boot.append(("Slow app starts   /   7 days", count("slowStarts")))
    logs = [
        ("Unexpected shutdowns   /   6008", field("unexpectedShutdowns")),
        ("Application crashes   /   1000", count("appEvents")),
        ("Disk errors and retries   /   7, 51, 153", count("diskEvents")),
    ]
    net = [
        ("Physical link", field("adapterUp")),
        ("Default route", field("defaultRoute")),
        ("DNS servers", field("dnsConfigured")),
    ]
    startup_advice = "Startup entries can include disabled items. Check their measured impact before changing anything."
    if d.get("slowStarts"):
        startup_advice = "Windows logged slow launches (event 101). Compare the timing with the reported delay. Review high-impact entries in Task Manager before disabling anything."
    elif st and st[-1]:
        startup_advice = "Repeated names can belong to different users. Compare their startup locations in Task Manager before disabling anything."
    if d.get("diskEvents"):
        event_advice = "Disk errors or retries appeared in the last seven days. Verify backup status, then check the affected disk and event times in Event Viewer."
    elif d.get("appEvents"):
        event_advice = "Windows recorded app crashes in the last seven days. Match event 1000 times to the failing app before changing its settings."
    else:
        event_advice = "Counts cover seven days of available logs. Check the event times against the symptom in Event Viewer. No event messages are collected."
    return [
        (
            "Hardware",
            hw,
            "Compare available resources with the application requirements. CPU model and capacity are saved without serial numbers.",
        ),
        (
            "Storage",
            disk,
            "Temperatures depend on drive support and permissions. Check the manufacturer’s limits. Verify backups before acting on a health warning.",
        ),
        ("Startup", boot, startup_advice),
        ("Events", logs, event_advice),
        (
            "Connection",
            net,
            "Connection settings alone cannot confirm internet access. The optional test contacts example.com. It sends no ticket data.",
        ),
    ]


def echo(address):
    lib = ct.WinDLL("iphlpapi.dll", winmode=0x800)
    lib.IcmpCreateFile.restype = ct.c_void_p
    h = lib.IcmpCreateFile()
    if h in (None, ct.c_void_p(-1).value):
        return None
    try:
        lib.IcmpSendEcho.argtypes = [
            ct.c_void_p,
            ct.c_uint32,
            ct.c_void_p,
            ct.c_uint16,
            ct.c_void_p,
            ct.c_void_p,
            ct.c_uint32,
            ct.c_uint32,
        ]
        times = []
        for i in range(4):
            buf = ct.create_string_buffer(1024)
            n = lib.IcmpSendEcho(
                h,
                int.from_bytes(socket.inet_aton(address), "little"),
                b"Coastal",
                7,
                None,
                buf,
                len(buf),
                1100,
            )
            if n and int.from_bytes(buf.raw[4:8], "little") == 0:
                times.append(int.from_bytes(buf.raw[8:12], "little"))
            if i != 3:
                time.sleep(0.25)
        return times
    finally:
        lib.IcmpCloseHandle(ct.c_void_p(h))


def connection():
    host = "example.com"
    start = time.monotonic()
    targets = attempt(lambda: socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM))
    if not targets:
        return [
            ["DNS lookup", "Failed or unavailable"],
            ["HTTPS and ping", "Skipped until DNS works"],
        ]
    dns = round(1000 * (time.monotonic() - start))
    result = [["DNS lookup", f"Resolved in {dns} ms"]]
    valid = [a[4][0] for a in targets if ipaddress.ip_address(a[4][0]).is_global]
    if not valid:
        return result + [["HTTPS and ping", "Skipped for non-public address"]]

    def check():
        c = http.client.HTTPSConnection(host, timeout=4)
        try:
            c._create_connection = lambda *a, **kw: socket.create_connection(
                (valid[0], 443), timeout=4
            )
            c.request("GET", "/")
            response = c.getresponse()
            return response.status == 200 and b"Example Domain" in response.read(8192)
        finally:
            c.close()

    result.append(["HTTPS page", "Verified" if attempt(check) else "Could not verify"])
    ip = next((x for x in valid if ":" not in x), None)
    times = attempt(lambda: echo(ip)) if ip else None
    result.extend(
        [
            [
                "Median ping",
                f"{statistics.median(times):g} ms"
                if times
                else "No replies"
                if times == []
                else "Unavailable",
            ],
            [
                "Packet loss",
                f"{(4 - len(times)) * 25}%   ({len(times)} of 4 replies)"
                if times is not None
                else "Unavailable",
            ],
        ]
    )
    return result


def flush_cache(approved):
    if approved is not True:
        return "Cancelled"
    p = subprocess.run(
        [str(Path(os.environ["SystemRoot"]) / "System32" / "ipconfig.exe"), "/flushdns"],
        creationflags=subprocess.CREATE_NO_WINDOW,
        timeout=12,
        capture_output=True,
    )
    return (
        "Cache cleared. Repeat the connection test and retry the affected app."
        if p.returncode == 0
        else "Cache could not be cleared. Check Windows permissions."
    )


def changes(a, b):
    base = {r["Key"]: r for r in a}
    return [
        (r["Check"], base[r["Key"]]["Value"], r["Value"])
        for r in b
        if r["Key"] in base and r["Value"] != base[r["Key"]]["Value"]
    ]


def next_connection(values):
    v = dict(values or [])
    if "DNS lookup" not in v:
        return "Test unavailable. Confirm the intended network and try again."
    if "HTTPS page" not in v:
        return "Check the current connection, VPN and DNS settings before retrying. HTTPS and ping were skipped."
    if v.get("HTTPS page") != "Verified":
        return "DNS worked, but the test page could not be verified. Check for a sign-in page or required proxy and retry the affected application."
    if v.get("Median ping") in ("No replies", "Unavailable"):
        return (
            "HTTPS worked. Ping can be blocked or unavailable. Check the affected service directly."
        )
    if not v.get("Packet loss", "").startswith("0%"):
        return "HTTPS worked, but some pings went unanswered. Repeat the short sample before drawing conclusions."
    return "DNS, HTTPS and four pings succeeded. If the problem continues, check the affected service or application."
