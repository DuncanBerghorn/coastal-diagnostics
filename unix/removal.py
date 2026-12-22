"""Receipt-based removal for the two POSIX desktop bundles.

The launcher records the contents of a freshly installed, private runtime.
Package files are fixed at build time. Never follow a link when removing files.
"""

import errno
import fcntl
import hashlib
import json
import os
import socket
import stat
import sys
from contextlib import contextmanager
from pathlib import Path

MAC = sys.platform == "darwin"
VERSION = "4.2.0"
RUNTIME = f"runtime-{VERSION}"
RECEIPT = "installed-files.json"
PRODUCT = "Coastal Diagnostics"
HISTORY = ("history.vault", "previous.vault", "unreadable.vault")
MODULES = (
    "actions.py", "coastal.py", "core.py", "design.py", "insights.py",
    "report.py", "system_readings.py", "vault.py", "removal.py", "uninstall_ui.py",
    "guide.json", "SpaceGrotesk.ttf", "font-license.txt",
)
RESOURCES = MODULES + ("uv-LICENSE-APACHE", "uv-LICENSE-MIT", "locked.txt", "README.txt")
_guard = None


def _paths():
    assets = Path(os.path.abspath(__file__)).parent
    if MAC:
        if assets.name != "Resources" or assets.parent.name != "Contents":
            raise OSError("Run Uninstall from the downloaded Mac application.")
        root = assets.parent.parent
        if root.suffix != ".app":
            raise OSError("Open the original Coastal Diagnostics application.")
    else:
        root = assets
    home = Path.home()
    data = home / ("Library/Application Support" if MAC else ".local/share") / PRODUCT
    if root == home or root == data or data in root.parents or root == root.parent:
        raise OSError("Keep the application in its own extracted folder.")
    return root, data


@contextmanager
def _dir(path):
    """Open from /, refusing symlinks anywhere on the path, including the leaf."""
    if path.anchor != "/" or ".." in path.parts:
        raise OSError("An unsafe installation path was refused.")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open("/", flags)
    try:
        for part in path.parts[1:]:
            new = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = new
        yield fd
    finally:
        os.close(fd)


def _file(fd, name):
    stream = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    if not stat.S_ISREG(os.fstat(stream).st_mode):
        os.close(stream)
        raise OSError("Unexpected file type.")
    return os.fdopen(stream, "rb")


def _receipt(fd, kind):
    with _file(fd, RECEIPT) as stream:
        if os.fstat(stream.fileno()).st_size > 12 * 1024 * 1024:
            raise OSError("Unrecognized installation receipt.")
        try:
            payload = json.load(stream)
            files = payload["files"]
            if payload["product"] != PRODUCT or payload["version"] != VERSION:
                raise ValueError
            if payload["kind"] != kind or not isinstance(files, dict):
                raise ValueError
            for path, digest in files.items():
                if (not isinstance(digest, str) or not path or "\x00" in path or
                        any(part in ("", ".", "..") for part in path.split("/"))):
                    raise ValueError
            if kind == "app":
                if MAC:
                    names = {"Contents/Resources/" + item for item in RESOURCES}
                    names.update(("Contents/MacOS/uv", "Contents/MacOS/Coastal",
                                  "Contents/Resources/Coastal.icns", "Contents/Info.plist"))
                else:
                    names = set(RESOURCES) | {"uv", "Coastal-Diagnostics"}
                if set(files) != names:
                    raise ValueError
            elif (not {"ready", "env/pyvenv.cfg", "env/bin/python", "setup.log"} <= files.keys()
                  or any(k not in ("ready", "setup.log") and k.split("/")[0]
                         not in ("python", "cache", "env") for k in files)):
                raise ValueError
            return files
        except (KeyError, TypeError, ValueError, RecursionError) as exc:
            raise OSError("Installation receipt is invalid. No files were removed.") from exc


def _fingerprint(fd, name, mode):
    if stat.S_ISREG(mode):
        with _file(fd, name) as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest()
    if stat.S_ISLNK(mode):
        # The private venv links Python into its own runtime. Hash the link text.
        return "link:" + hashlib.sha256(os.fsencode(os.readlink(name, dir_fd=fd))).hexdigest()
    raise OSError("Unexpected object in the private runtime.")


def _inventory(fd, prefix, files):
    for name in os.listdir(fd):
        key = prefix + name
        info = os.stat(name, dir_fd=fd, follow_symlinks=False)
        if stat.S_ISDIR(info.st_mode):
            if info.st_dev != os.fstat(fd).st_dev:
                raise OSError("Unexpected mount in the private runtime.")
            sub = os.open(name, os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            try:
                files[key] = "directory"
                _inventory(sub, key + "/", files)
            finally:
                os.close(sub)
        else:
            files[key] = _fingerprint(fd, name, info.st_mode)


def _record():
    """Only called by the launcher while creating a new runtime."""
    root, data = _paths()
    with _dir(root) as fd:
        _receipt(fd, "app")
    runtime = data / RUNTIME
    if Path(sys.prefix) != runtime / "env":
        raise OSError("Setup must use the private runtime.")
    with _dir(runtime) as fd:
        if set(os.listdir(fd)) != {"env", "cache", "python", "ready", "setup.log"}:
            raise OSError("Unexpected files in the new runtime.")
        files = {}
        _inventory(fd, "", files)
        payload = dict(product=PRODUCT, version=VERSION, kind="runtime", files=files)
        out = os.open(RECEIPT, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=fd)
        with os.fdopen(out, "w", encoding="utf8") as stream:
            json.dump(payload, stream, separators=(",", ":"))
        _receipt(fd, "runtime")


def reserve():
    """Cover the passphrase prompt as well as the unlocked window."""
    global _guard
    if _guard is None and Path(__file__).parent.joinpath(
        "../.." if MAC else ".", RECEIPT
    ).is_file():
        with _dir(_paths()[1] / RUNTIME) as fd:
            _guard = _file(fd, RECEIPT)
            fcntl.flock(_guard, fcntl.LOCK_SH | fcntl.LOCK_NB)


def describe():
    root, data = _paths()
    with _dir(root) as fd:
        _receipt(fd, "app")
    with _dir(data / RUNTIME) as fd:
        _receipt(fd, "runtime")
    return str(root), str(data / "History")


def _plan(fd, files):
    """Check the receipt and nested directory permissions before deleting anything."""
    tree = {}
    for path, digest in files.items():
        node = tree
        parts = path.split("/")
        for part in parts[:-1]:
            node = node.setdefault(part, {})
            if not isinstance(node, dict):
                raise OSError("Conflicting installation paths.")
        if digest == "directory":
            node.setdefault(parts[-1], {})
        else:
            if parts[-1] in node:
                raise OSError("Conflicting installation paths.")
            node[parts[-1]] = digest

    def verify(parent, entries):
        if os.access in os.supports_dir_fd and not os.access(".", os.W_OK, dir_fd=parent):
            raise OSError("A folder is read-only. Check the app and runtime folder permissions.")
        for name, digest in entries.items():
            if not isinstance(digest, dict):
                continue
            try:
                st = os.stat(name, dir_fd=parent, follow_symlinks=False)
            except FileNotFoundError:
                continue
            if not stat.S_ISDIR(st.st_mode) or st.st_dev != os.fstat(parent).st_dev:
                raise OSError("A package folder was replaced or linked. No files were removed.")
            sub = os.open(name, os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
            try:
                verify(sub, digest)
            finally:
                os.close(sub)

    verify(fd, tree)
    return tree


def _drop_files(fd, tree):
    """Restrict descent to receipted names. Retain extra and changed entries."""
    def visit(parent, entries):
        for name, digest in entries.items():
            try:
                st = os.stat(name, dir_fd=parent, follow_symlinks=False)
                if st.st_dev != os.fstat(parent).st_dev:
                    continue
                if isinstance(digest, dict):
                    if not stat.S_ISDIR(st.st_mode):
                        continue
                    sub = os.open(name, os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
                    try:
                        visit(sub, digest)
                    finally:
                        os.close(sub)
                    _rmdir(parent, name)
                elif (stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode)):
                    if _fingerprint(parent, name, st.st_mode) == digest:
                        os.unlink(name, dir_fd=parent)
            except FileNotFoundError:
                continue

    visit(fd, tree)
    os.unlink(RECEIPT, dir_fd=fd)


def _rmdir(fd, name):
    try:
        os.rmdir(name, dir_fd=fd)
        return True
    except FileNotFoundError:
        return True
    except OSError as exc:
        if exc.errno not in (errno.ENOTEMPTY, errno.EEXIST):
            raise
        return False


@contextmanager
def _history(datafd):
    """Use an exclusive history lock while removing files, including from setup."""
    try:
        fd = os.open("History", os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=datafd)
    except FileNotFoundError:
        yield None
        return
    try:
        try:
            lock = os.open("history.lock", os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=fd)
        except FileExistsError as exc:
            raise OSError("Close all Coastal Diagnostics windows first.") from exc
        try:
            identity = f"{os.getpid()}\n{Path(sys.executable).name}\n{socket.gethostname()}\n"
            os.write(lock, identity.encode())
            yield fd
        finally:
            try:
                current = os.stat("history.lock", dir_fd=fd, follow_symlinks=False)
                if os.path.samestat(os.fstat(lock), current):
                    os.unlink("history.lock", dir_fd=fd)
            finally:
                os.close(lock)
    finally:
        os.close(fd)


def _erase(fd):
    for name in HISTORY:
        try:
            st = os.stat(name, dir_fd=fd, follow_symlinks=False)
            if stat.S_ISREG(st.st_mode) and st.st_nlink == 1:
                with _file(fd, name) as stream:
                    if stream.read(4) == b"CD41":
                        os.unlink(name, dir_fd=fd)
        except FileNotFoundError:
            continue


def finish(erase: bool):
    """Called only after confirmation and the active history database has closed."""
    global _guard
    if type(erase) is not bool:
        raise OSError("Choose whether to retain local history.")
    root, data = _paths()
    runtime = data / RUNTIME
    leftovers = []
    with _dir(root) as appfd, _dir(root.parent) as parent, _dir(data) as base:
        program = _receipt(appfd, "app")
        with _dir(runtime) as runt:
            files = _receipt(runt, "runtime")
            if not all(os.access(p, os.W_OK) for p in (root, root.parent, runtime, data)):
                raise OSError("This account needs write access to the app and its folders.")
            if _guard is None:
                _guard = _file(runt, RECEIPT)
            try:
                try:
                    fcntl.flock(_guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError as exc:
                    raise OSError("Close other Coastal Diagnostics windows first.") from exc
                app_plan = _plan(appfd, program)
                runtime_plan = _plan(runt, files)
                with _history(base) as hist:
                    _drop_files(appfd, app_plan)
                    _drop_files(runt, runtime_plan)
                    if erase and hist is not None:
                        _erase(hist)
            finally:
                _guard.close()
                _guard = None
        if not _rmdir(parent, root.name):
            leftovers.append(root)
        if not _rmdir(base, RUNTIME):
            leftovers.append(runtime)
        if not _rmdir(base, "History") and erase:
            leftovers.append(data / "History")
        if "runtime-4.1.0" in os.listdir(base):
            leftovers.append(data / "runtime-4.1.0")
    with _dir(data.parent) as parent:
        _rmdir(parent, data.name)
    if leftovers:
        return "Review files left in these folders. They may be modified, unrelated or from an older version.\n\n" + "\n".join(map(str, leftovers))


if __name__ == "__main__" and sys.argv[1:] == ["--record-install"]:
    _record()
