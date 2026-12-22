"""Start the packaged Windows uninstaller after the active vault closes."""
import os
from pathlib import Path
import stat
import subprocess
import sys
import uuid

import win32api
import win32event
from win32com.shell import shell, shellcon


def location():
    if not getattr(sys, "frozen", False):
        raise OSError("Uninstall is available in the packaged desktop edition.")
    app = Path(sys.executable)
    root = app.parent
    tool = root / "Uninstall.exe"
    if app.name.casefold() != "coastal.exe" or not (root / "_internal").is_dir():
        raise OSError("This folder is missing part of the desktop package.")
    for path in (tool, root, *root.parents):
        if path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise OSError("Open the original, non-linked app folder to uninstall.")
    try:
        block = r"\StringFileInfo\040904b0"
        name = win32api.GetFileVersionInfo(str(tool), block + r"\ProductName")
        version = win32api.GetFileVersionInfo(str(tool), block + r"\ProductVersion")
    except Exception as exc:
        raise OSError("Uninstall.exe is missing or damaged. Restore the 4.2.0 package first.") from exc
    if (name, version) != ("Coastal Diagnostics", "4.2.0"):
        raise OSError("This copy needs the matching Coastal Diagnostics 4.2.0 uninstaller.")
    return tool


def describe():
    tool = location()
    local = Path(shell.SHGetFolderPath(0, shellcon.CSIDL_LOCAL_APPDATA, None, 0))
    env = Path(os.environ["LOCALAPPDATA"])
    if not local.is_absolute() or local != env:
        raise OSError("Open the app from the same Windows account that saved the history.")
    return str(tool.parent), str(local / "Coastal Diagnostics" / "Data")


def finish(erase):
    root, _ = describe()
    tool = Path(root) / "Uninstall.exe"
    env = os.environ.copy()
    env["COASTAL_REMOVE_PID"] = str(os.getpid())
    env["COASTAL_REMOVE_CHOICE"] = "erase" if erase else "keep"
    env["COASTAL_REMOVE_ROOT"] = root
    # Windows cannot replace a running image. The NSIS uninstaller waits for
    # this instance and presents the final result from outside the package.
    token = uuid.uuid4().hex
    env["COASTAL_REMOVE_SESSION"] = token
    ready = win32event.CreateEvent(None, True, False, "Local\\Coastal-Review-" + token)
    try:
        subprocess.Popen([str(tool)], cwd=str(Path(os.environ["SystemRoot"])), env=env,
                         close_fds=True)
        if win32event.WaitForSingleObject(ready, 15000) != win32event.WAIT_OBJECT_0:
            raise OSError("The uninstaller did not respond. Close this window and open Uninstall.exe from the app folder.")
    finally:
        ready.Close()
    return "HANDOFF"
