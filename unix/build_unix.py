"""Rebuild the two bundles from the verified 4.1 uv launcher assets."""
import ast
import hashlib
import io
import json
import plistlib
import tarfile
import zipfile
from pathlib import Path


BASE = Path(__file__).resolve().parents[1]
SOURCE = BASE / "unix"
OUT = BASE / "release"
VERSION = "4.2.0"
PLATFORMS = {
    "Linux-x86_64.tar.gz": "dbce06363f482113f017af1e7385a9d8c0edd6a7c01ecf8aa430a9bb72cec281",
    "macOS-arm64.zip": "0ee4a481fe92b57cd2d8d1fa98fdb2ea5d3d2dae64475c5e90f298758f66e15b",
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def source(name):
    data = (SOURCE / name).read_bytes()
    if name.endswith((".py", ".sh")):
        data = data.replace(b"\r\n", b"\n")
    if name.endswith(".py"):
        compile(data, name, "exec")
    return data


def build(target):
    old = BASE.parent / "release17" / ("Coastal-Diagnostics-4.1.0-" + target)
    if digest(old.read_bytes()) != PLATFORMS[target]:
        raise ValueError("The 4.1 release fixture failed checksum verification.")
    mac = target.endswith(".zip")
    folder = "Coastal Diagnostics.app/" if mac else "Coastal Diagnostics/"
    binary = "Contents/MacOS/" if mac else ""
    assets = "Contents/Resources/" if mac else ""
    launch = binary + ("Coastal" if mac else "Coastal-Diagnostics")
    executable = {binary + "uv", launch}
    if mac:
        with zipfile.ZipFile(old) as archive:
            backup = {name[len(folder):]: archive.read(name) for name in archive.namelist()
                      if name.startswith(folder)}
            backup[assets + "README.txt"] = archive.read("README.txt")
    else:
        with tarfile.open(old) as archive:
            backup = {entry.name[len(folder):]: archive.extractfile(entry).read()
                      for entry in archive if entry.isfile()}

    # Whitelist assets. All executable Python code comes from this checkout.
    files = {assets + name: backup[assets + name] for name in (
        "uv-LICENSE-APACHE", "uv-LICENSE-MIT", "locked.txt")}
    files[binary + "uv"] = backup[binary + "uv"]
    files[launch] = source("launcher.sh")
    if mac:
        info = plistlib.loads(backup["Contents/Info.plist"])
        info.update(CFBundleVersion=VERSION, CFBundleShortVersionString=VERSION)
        files["Contents/Info.plist"] = plistlib.dumps(info)
        files[assets + "Coastal.icns"] = backup[assets + "Coastal.icns"]

    tree = ast.parse(source("removal.py"))
    modules = next(ast.literal_eval(x.value) for x in tree.body
                   if isinstance(x, ast.Assign) and x.targets[0].id == "MODULES")
    for name in modules:
        files[assets + name] = source(name)
    header = backup[assets + "README.txt"].decode().split("First use")[0]
    header = header.replace("4.1.0", VERSION).replace(
        "This preview is unsigned and has not been notarized or tested on a Mac.",
        "This preview is unsigned and unnotarized. Physical Mac verification is pending.")
    command = ("./Coastal\\ Diagnostics.app/Contents/MacOS/Coastal" if mac
               else "./Coastal-Diagnostics")
    readme = header + f"""First use
Use a dedicated folder for this copy. First launch installs a private Python
3.12.16 and locked dependencies through Astral uv 0.13.15 and PyPI. Allow 1 GB
and internet access. You can work offline after setup. Do not run as root.
If setup stops unexpectedly, close the app and move only the incomplete
runtime-{VERSION} folder aside before retrying. Preserve History during repair.

Uninstall
Select Uninstall in the sidebar or on the passphrase screen. You can also
open the same interactive review from a terminal beside the app with
{command} --uninstall

Close other copies first. Review the displayed paths. Uninstall removes this
bundle and its private {VERSION} runtime. Keep your history to reopen it after
reinstalling with the same passphrase. Selecting the deletion option also
removes the local encrypted records and recovery copies shared by versions.
That choice cannot be undone. There is no passphrase recovery.

Modified files, unrelated documents, saved PDF reports, the original download
and other versions are kept. A 4.1.0 runtime has no receipt and may be in use
by an older copy. Review any reported leftovers separately. If the app cannot
launch at all, the app folder and private runtime are separate from History.

Using the toolkit
Run a scan and select a reading. Open a ticket, record the action, run another
scan and link the retest. Review outcomes with the user before closing.
Guided repairs open system tools after confirmation. The optional connection
test contacts example.com after confirmation. Exported PDFs are unencrypted.
Bundled license notices are in the program folder. Installed dependencies
include their own notices in the private runtime.
"""
    files[assets + "README.txt"] = readme.encode()
    files["installed-files.json"] = json.dumps(dict(
        product="Coastal Diagnostics", version=VERSION, kind="app",
        files={name: digest(data) for name, data in files.items()}
    ), sort_keys=True, indent=2).encode()
    target_path = OUT / (f"Coastal-Diagnostics-{VERSION}-" + target)
    if mac:
        with zipfile.ZipFile(target_path, "w") as archive:
            for name, data in files.items():
                info = zipfile.ZipInfo(folder + name, (2026, 12, 22, 0, 0, 0))
                info.create_system = 3
                info.external_attr = (0o100755 if name in executable else 0o100644) << 16
                archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
        with zipfile.ZipFile(target_path) as archive:
            assert archive.testzip() is None
            for name, data in files.items():
                assert archive.read(folder + name) == data
                assert bool(archive.getinfo(folder + name).external_attr >> 16 & 0o111) == (name in executable)
    else:
        import gzip
        with target_path.open("wb") as dst, gzip.GzipFile(fileobj=dst, mode="wb", mtime=0) as stream:
            with tarfile.open(fileobj=stream, mode="w") as archive:
                for name, data in files.items():
                    info = tarfile.TarInfo(folder + name)
                    info.mode = 0o755 if name in executable else 0o644
                    info.size = len(data)
                    archive.addfile(info, io.BytesIO(data))
        with tarfile.open(target_path) as archive:
            for name, data in files.items():
                assert archive.extractfile(folder + name).read() == data
                assert bool(archive.getmember(folder + name).mode & 0o111) == (name in executable)
    print(digest(target_path.read_bytes()), target_path.name)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for platform in PLATFORMS:
        build(platform)
