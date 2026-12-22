# Coastal Diagnostics

[![Desktop tests](https://github.com/DuncanBerghorn/coastal-diagnostics/actions/workflows/tests.yml/badge.svg)](https://github.com/DuncanBerghorn/coastal-diagnostics/actions/workflows/tests.yml) · [Release notes](CHANGELOG.md) · [Packages and checksums](https://github.com/DuncanBerghorn/coastal-diagnostics/releases/tag/v4.2.0)

I built Coastal Diagnostics to keep the first scan, my troubleshooting notes and the retest together in one support ticket. When someone says their computer is slow and they can’t print, I want a record of what changed for each problem.

[Try a case in your browser](https://duncan.coastalritechhelp.com/demo) · [Desktop downloads](https://duncan.coastalritechhelp.com/#diagnostics) · [Sample report](https://duncan.coastalritechhelp.com/sample-report.pdf)

## Try the printing case

The browser uses fictional data. Select **Printing & slow PC**. Seven jobs are waiting, the spooler is stopped and the system drive has 8% free space.

1. Check the destination before resuming printing. Queued documents could print immediately.
2. Switch to **Printing follow-up** and compare the readings in **Scan history**.
3. Check whether the user received the right document. A running service alone can’t tell me that.
4. Treat the slowdown separately. Repeat the original task and review free space before closing that part of the case.

![Windows overview showing seven queued jobs, a stopped spooler and eight percent free space](overview.png)

## How the ticket works

Each scan stores a timestamp and a snapshot of the readings. Creating a ticket from a check attaches the selected scan. If I run a second scan while drafting the ticket, the original stays attached. I can link a newer scan as the retest and see the changed values alongside my notes.

| Decision | Behavior | Reason |
| --- | --- | --- |
| A reading is missing | Show **Unavailable** | A missing sensor should never produce a clean bill of health. |
| A repair could release queued jobs | Ask for confirmation on Windows | The printer destination matters. |
| A ticket is ready to close | Require a summary and confirmation that the user retested | A successful scan can still miss the original symptom. |
| A save fails | Restore the in-memory snapshot and report the error | The screen should reflect what was actually saved. |

![Example support ticket with its baseline scan, progress notes and retest control](ticket.png)

## How a scan becomes a ticket

```mermaid
flowchart LR
    OS[Platform readings] --> Rules[15 checks]
    Rules --> Scan[Timestamped scan]
    Scan -->|Baseline| Ticket[Ticket and notes]
    Scan -->|Later scan| Compare[Retest]
    Ticket --> Compare
    Ticket --> Store[In-memory SQLite]
    Store --> Win[Windows DPAPI]
    Store --> Other[Linux and macOS encrypted vault]
    Compare --> PDF[Unencrypted PDF export]
```

## What runs where

Both desktop editions use Python 3.12, PySide6, SQLite and ReportLab. The five screens share the same workflow. Each edition has 15 checks.

| Platform | Evidence and limits |
| --- | --- |
| [Windows](windows/) | 54 automated tests and 21 additional checks of setup, removal and reinstall. The packaged app returned all 15 readings on the Windows test machine. Both downloads are unsigned. |
| [Linux](unix/) | 32 tests on Ubuntu under WSL. I tested both history choices on fresh installations and checked that an exported document survived. |
| [macOS preview](unix/) | Apple silicon, macOS 14 or later. I verified the bundle and simulated both uninstall choices on Linux. The app is unsigned and unnotarized. Installation, hardware readings and removal still need testing on a physical Mac. |

## Uninstalling after a support visit

I wanted to be able to leave a computer without leaving a copy of my ticket notes behind. In the desktop app, finish any running checks, save your work and select **Uninstall** in the sidebar. The review shows where the app and history live.

- **Keep my history** is the default. Use it if you plan to reinstall. Keep your passphrase on Mac and Linux.
- **Also erase my local history** deletes the recognized scans, tickets, notes and recovery copies shared by versions on this account. Check the acknowledgement and choose **Erase and uninstall**. This is permanent.

![Uninstall review with the optional erase choice selected and example Windows paths](uninstall.png)

Exported PDFs, personal documents, downloaded installers and operating system records stay on the computer. Review any files the app couldn’t verify or remove. Older Linux and Mac 4.1 runtimes have no file receipt, so they stay in place.

On Windows you can also open `Uninstall.exe` next to `Coastal.exe`. On Mac and Linux, you can open the review from the passphrase screen. The packaged desktop preview can uninstall the real app. The browser demo only uses fictional data.

[Release checks](TEST-RESULTS.md) · [Windows removal](windows/WindowsRemoval.cs) · [Linux and macOS removal](unix/removal.py) · [Package checksums](SHA256SUMS.txt)

## Run the source

From the repository root, choose the commands for your platform. The downloads on my portfolio include separate launchers. The commands below run the desktop source directly. Uninstall requires a packaged copy. See [packaging notes](PACKAGING.md) for build inputs.

**Windows · PowerShell**

```powershell
cd windows
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe coastal.py --preview
```

Omit `--preview` for live checks. The preview uses four fictional cases in memory.

**Linux or macOS · Terminal**

```sh
cd unix
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest -v
.venv/bin/python coastal.py
```

Linux needs a graphical session and the Qt platform libraries. The desktop editions open system utilities for manual changes on macOS and Linux.

## Data and permissions

- **Storage.** The active database lives in memory. Windows protects snapshots with the current account’s DPAPI keys. Linux and macOS use a passphrase, scrypt and AES-GCM. Keep your passphrase safe. There is no recovery service.
- **Reports.** Exported PDFs are unencrypted and can include ticket notes. Earlier Windows databases may also remain unencrypted. Review files before sharing.
- **Network.** After confirmation, the optional test contacts example.com for DNS, HTTPS and up to four pings. A failed ping alone does not establish that the internet connection is down.
- **Scope.** The desktop app is a local troubleshooting aid. The browser demo reads fictional data. This repository contains source, tests and examples, with no client records or saved histories.

### Code to review

[Check thresholds](windows/core.py) · [Connection logic](windows/insights.py) · [Windows storage and recovery](windows/vault.py) · [Linux and macOS readings](unix/system_readings.py) · [Recovery tests](windows/test_release.py)
