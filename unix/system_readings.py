"""Local read-only checks. Only counts and non-identifying labels leave this module."""

import ipaddress
import os
import platform
import plistlib
import re
import subprocess
import sys
import time
from pathlib import Path

import psutil

MAC = sys.platform == "darwin"
OS = "macOS" if MAC else "Linux"
MONITOR = "Activity Monitor" if MAC else "System Monitor"
DATA = (
    Path.home() / ("Library/Application Support" if MAC else ".local/share") / "Coastal Diagnostics"
)
VOLUME = Path("/System/Volumes/Data") if MAC else Path.home()


def maybe(fn):
    try:
        return fn()
    except Exception:
        return None


def cmd(*args, timeout=4):
    return subprocess.run(
        args,
        capture_output=True,
        timeout=timeout,
        check=True,
        env=dict(PATH="/usr/bin:/bin:/usr/sbin:/sbin", LC_ALL="C", HOME=str(Path.home())),
    ).stdout


def text(p):
    return Path(p).read_text(errors="replace").strip()


def printer():
    sock = "/var/run/cups/cups.sock"
    if not Path(sock).is_socket():
        return None, None
    status = maybe(lambda: cmd("/usr/bin/lpstat", "-h", sock, "-r"))
    if not status:
        return None, None
    if b"not running" in status:
        return False, None
    if b"is running" not in status:
        return None, None
    jobs = maybe(lambda: len(cmd("/usr/bin/lpstat", "-h", sock, "-o").splitlines()))
    return True, jobs


def battery():
    if MAC:
        entries = plistlib.loads(cmd("/usr/sbin/ioreg", "-arc", "AppleSmartBattery"))
        ratios = [
            100 * b.get("AppleRawMaxCapacity", b.get("MaxCapacity", 0)) / b["DesignCapacity"]
            for b in entries
            if b.get("DesignCapacity")
            and b.get("AppleRawMaxCapacity", b.get("MaxCapacity", 0)) > 100
        ]
    else:
        ratios = []
        for b in Path("/sys/class/power_supply").glob("BAT*"):
            for k in ("energy", "charge"):
                full = b / (k + "_full")
                design = b / (k + "_full_design")
                if full.exists() and design.exists() and int(text(design)) > 0:
                    ratios.append(100 * int(text(full)) / int(text(design)))
                    break
    return min(ratios) if ratios else None


def route():
    if MAC:
        tables = [
            maybe(lambda: cmd("/usr/sbin/netstat", "-rn", "-f", af)) for af in ("inet", "inet6")
        ]
        if any(re.search(rb"(?m)^default\s+\S+\s+U(?![A-Za-z]*[RB])", x or b"") for x in tables):
            return True
        return False if all(tables) else None
    v4 = maybe(lambda: text("/proc/net/route"))
    v6 = maybe(lambda: text("/proc/net/ipv6_route"))
    for line in (v4 or "").splitlines()[1:]:
        f = line.split()
        if len(f) >= 8 and f[1] == f[7] == "00000000" and int(f[3], 16) & 0x201 == 1:
            return True
    for line in (v6 or "").splitlines():
        f = line.split()
        if (
            len(f) >= 10
            and f[0] == "0" * 32
            and f[1] == "00"
            and int(f[8], 16) & 0x201 == 1
            and f[-1] != "lo"
        ):
            return True
    return False if v4 or v6 else None


def dns():
    if MAC:
        conf = cmd("/usr/sbin/scutil", "--dns").decode()
        servers = re.findall(r"nameserver\[\d+\]\s*:\s*(\S+)", conf)
    else:
        servers = re.findall(r"(?m)^\s*nameserver\s+(\S+)", text("/etc/resolv.conf"))
    return any(
        maybe(lambda: not ipaddress.ip_address(s.split("%")[0]).is_unspecified) for s in servers
    )


def startups():
    base = Path.home()
    paths = (
        [
            Path("/Library/LaunchAgents"),
            base / "Library/LaunchAgents",
            Path("/Library/LaunchDaemons"),
        ]
        if MAC
        else [Path("/etc/xdg/autostart"), base / ".config/autostart"]
    )
    sets = [
        {f.name for f in d.iterdir() if f.suffix == (".plist" if MAC else ".desktop")}
        if d.is_dir()
        else set()
        for d in paths
    ]
    total = sum(map(len, sets))
    return [
        len(sets[0]),
        len(sets[1]),
        len(sets[2]) if MAC else None,
        total - len(set.union(*sets)),
    ]


def reports():
    d = Path.home() / "Library/Logs/DiagnosticReports" if MAC else Path("/var/crash")
    return sum(
        p.suffix in (".ips", ".crash") and p.stat().st_mtime > time.time() - 604800
        for p in d.iterdir()
    )


def model():
    if MAC:
        return cmd("/usr/sbin/sysctl", "-n", "machdep.cpu.brand_string").decode().strip()[:90]
    return re.search(r"(?m)^model name\s*:\s*(.*)$", text("/proc/cpuinfo")).group(1)[:90]


def disks():
    if MAC:
        items = plistlib.loads(cmd("/usr/sbin/diskutil", "list", "-plist", "physical"))
        return [
            (round(x["Size"] / 2**30), None)
            for x in items["AllDisksAndPartitions"]
            if x.get("Size")
        ]
    found = []
    for dev in sorted(Path("/sys/block").iterdir()):
        if not re.fullmatch(r"(sd[a-z]+|vd[a-z]+|nvme\d+n\d+|mmcblk\d+)", dev.name):
            continue
        size = int(text(dev / "size")) * 512
        if not size:
            continue

        def thermal():
            for t in sorted((dev / "device").glob("hwmon/hwmon*/temp1_input")):
                n = int(text(t)) / 1000
                if 0 < n < 151:
                    return round(n, 1)

        found.append((round(size / 2**30), maybe(thermal)))
    return found


def collect():
    from core import evaluate

    service, queue = maybe(printer) or (None, None)
    details = dict(
        cpu=maybe(model),
        cores=maybe(lambda: psutil.cpu_count(logical=False)),
        threads=maybe(psutil.cpu_count),
        ram=maybe(lambda: round(psutil.virtual_memory().total / 2**30, 1)),
        disks=maybe(disks),
        startup=maybe(startups),
        os=OS,
        release=maybe(
            lambda: (
                platform.mac_ver()[0] if MAC else platform.freedesktop_os_release()["PRETTY_NAME"]
            )
        ),
        arch=platform.machine(),
        swap=maybe(lambda: round(psutil.swap_memory().total / 2**30, 1)),
        power=maybe(
            lambda: "Connected" if psutil.sensors_battery().power_plugged else "On battery"
        ),
    )
    data = dict(
        cpuPercent=maybe(lambda: psutil.cpu_percent(0.5)),
        diskFreePercent=maybe(lambda: 100 - psutil.disk_usage(VOLUME).percent),
        memoryFreePercent=maybe(
            lambda: 100 * psutil.virtual_memory().available / psutil.virtual_memory().total
        ),
        uptimeDays=maybe(lambda: (time.time() - psutil.boot_time()) / 86400),
        spoolerRunning=service,
        queuedJobs=queue,
        adapterUp=maybe(
            lambda: any(
                s.isup and not name.startswith(("lo", "awdl", "llw"))
                for name, s in psutil.net_if_stats().items()
            )
        ),
        defaultRoute=maybe(route),
        dnsConfigured=maybe(dns),
        batteryCapacity=maybe(battery),
        volumeWritable=maybe(lambda: not bool(os.statvfs(VOLUME).f_flag & os.ST_RDONLY)),
        swapPercent=maybe(
            lambda: psutil.swap_memory().percent if psutil.swap_memory().total else None
        ),
        batteryCharge=maybe(lambda: psutil.sensors_battery().percent),
        recentReports=maybe(reports),
        osVersion=maybe(lambda: platform.mac_ver()[0] if MAC else platform.release().split("-")[0]),
    )
    rows = evaluate(data)
    rows[0]["Details"] = details
    return rows


def echo(address):
    tool = "/sbin/ping" if MAC else "/usr/bin/ping"
    if not Path(tool).exists():
        tool = "/bin/ping"
    p = subprocess.run(
        [tool, "-n", "-c", "4", "-W", "1100" if MAC else "2", str(ipaddress.IPv4Address(address))],
        capture_output=True,
        timeout=12,
        env={"LC_ALL": "C"},
    )
    if not re.search(rb"\b4 packets transmitted", p.stdout):
        return None
    return [float(n) for n in re.findall(rb"time[=<]([\d.]+)\s*ms", p.stdout)][:4]


def detail_sections(rows):
    d = rows[0].get("Details", {})

    def val(k):
        return next((r["Value"] for r in rows if r["Key"] == k), "Unavailable")

    def fmt(v, unit=""):
        return "Unavailable" if v is None else str(v) + unit

    hw = [
        ("System", fmt(d.get("release"))),
        ("Architecture", fmt(d.get("arch"))),
        ("Processor", fmt(d.get("cpu"))),
        ("Cores / threads", fmt(d.get("cores")) + " / " + fmt(d.get("threads"))),
        ("Memory", fmt(d.get("ram"), " GiB")),
        ("Battery capacity", val("batteryCapacity")),
        ("Charge", val("batteryCharge")),
        ("Power", fmt(d.get("power"))),
    ]
    disk = [
        ("Data volume free", val("diskFreePercent")),
        ("Mount mode", val("volumeWritable")),
        ("Swap size", fmt(d.get("swap"), " GiB")),
    ]
    for i, (size, temp) in enumerate(d.get("disks") or [], 1):
        disk.append((f"Drive {i}   /   {size} GiB", fmt(temp, " °C")))
    st = d.get("startup") or [None] * 4
    boot = [
        ("Uptime", val("uptimeDays")),
        ("System entries", fmt(st[0])),
        ("User entries", fmt(st[1])),
        ("Repeated names", fmt(st[3])),
    ]
    if MAC:
        boot.append(("Launch daemons", fmt(st[2])))
    return [
        (
            "Hardware",
            hw,
            "Compare power state and available resources with the workload. No serial numbers are saved.",
        ),
        (
            "Storage",
            disk,
            "Temperature appears only for supported Linux sensors. Check drive health separately with your disk utility.",
        ),
        (
            "Startup",
            boot,
            ("LaunchAgents and LaunchDaemons" if MAC else "Desktop autostart files")
            + " can include disabled items. No commands are saved.",
        ),
        (
            "Events",
            [("Recent reports   /   7 days", val("recentReports"))],
            next(r["Context"] for r in rows if r["Key"] == "recentReports"),
        ),
        (
            "Connection",
            [
                ("Network interface", val("adapterUp")),
                ("Default route", val("defaultRoute")),
                ("DNS servers", val("dnsConfigured")),
            ],
            "Configuration alone cannot confirm internet access. The optional test contacts example.com and sends no ticket data.",
        ),
    ]
