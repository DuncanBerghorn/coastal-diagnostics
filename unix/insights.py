"""Supplemental diagnostics. Never save identifiers, startup commands or event messages."""

import http.client
import ipaddress
import socket
import statistics
import time


def attempt(fn):
    try:
        return fn()
    except Exception:
        return None


def summarize(rows):
    flags = {r["Key"] for r in rows if r["Status"] == "Review"}
    val = {r["Key"]: r["Reading"] for r in rows}
    if "volumeWritable" in flags:
        return (
            "Check storage first",
            "The data volume is mounted read-only. Verify the expected mount mode and backup status before changing settings.",
        )
    if "spoolerRunning" in flags and val.get("queuedJobs"):
        jobs = int(val["queuedJobs"])
        return (
            "Printing is blocked",
            f"{jobs} job"
            + ("s" if jobs != 1 else "")
            + " waiting with the CUPS scheduler stopped. Confirm the destination before starting it. Retest printing separately from any slowdown.",
        )
    if "adapterUp" in flags and "defaultRoute" in flags:
        return (
            "Check the connection first",
            "No active interface or default route. Check the intended adapter or VPN before changing DNS.",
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
    if {"memoryFreePercent", "cpuPercent"} <= flags:
        return (
            "Check the workload",
            "CPU and memory are both under pressure. Repeat the slow task and watch for sustained demand in "
            + MONITOR
            + ".",
        )
    if flags:
        item = next(r for r in rows if r["Status"] == "Review")
        return (item["Check"], item["Action"])
    if any(r["Status"] == "Unknown" for r in rows):
        return (
            "Some readings are unavailable",
            "Check the missing readings manually if they relate to the issue.",
        )
    return (
        "No core checks flagged",
        "Repeat the original task with the user. A clean scan alone cannot confirm a fix.",
    )


from system_readings import MONITOR, echo
from system_readings import detail_sections as detail_sections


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
