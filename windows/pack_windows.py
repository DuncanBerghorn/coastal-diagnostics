"""Build the hash manifests first. Add the generated NSIS uninstaller in a second pass."""
import hashlib
from pathlib import Path
import shutil
import sys
from zipfile import ZipFile, ZIP_DEFLATED

base = Path(__file__).resolve().parents[1]
build = base / 'build'
app = build / 'win' / 'Coastal'
release = base / 'release'
archives = [
    ("4.0.0", base.parent / "output/Coastal-Portable-4.0.0.zip", "3b0da0e1ec117e8740a6e3bec29f24398dbdff9b9419998936e136eeaa620419"),
    ("4.1.0", base.parent / "release17/Coastal-Diagnostics-4.1.0-Windows.zip", "4809a8acf7cffa9af85b487e9c32817cb4566f5c2c0f348bd568cbe99a222db2")
]


def digest(b):
    return hashlib.sha256(b).hexdigest()


def manifest(version, entries):
    assert "Coastal.exe" in entries
    lines = [f"{entries[name]} {name}\n" for name in sorted(entries)]
    (build / (version + ".lst")).write_text("".join(lines), "utf-8", newline="\n")


def prepare():
    assert (app / 'Coastal.exe').is_file()
    for version, archive, expected in archives:
        assert digest(archive.read_bytes()) == expected
        with ZipFile(archive) as z:
            entries = {}
            for name in z.namelist():
                if name.endswith('/'):
                    continue
                b = z.read(name)
                key = name.removeprefix('Coastal/') if version == "4.1.0" else name
                assert key and '\\' not in key and not key.startswith('/') and '..' not in key.split('/')
                entries[key] = digest(b)
                if version == '4.1.0' and (key.startswith('Notices/') or key=="Open preview.cmd"):
                    dest = app / key
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(b)
        manifest(version, entries)
    shutil.copyfile(build / 'nsis/usr/share/doc/nsis/copyright', app / 'Notices/NSIS-copyright.txt')
    (app/'Start here.txt').write_text("""Coastal Diagnostics 4.2.0    /    Duncan Berghorn
Windows x64 • unsigned desktop application

Keep the entire Coastal folder together. Start Coastal.exe for live checks,
or Open preview.cmd for four fictional cases. The optional connection test
contacts example.com only after confirmation. Repairs require confirmation.

Uninstall
Choose Uninstall in the sidebar when no jobs or unsaved notes are pending.
Keep my history is the default. Also erase my local history removes scans,
tickets, notes, recognized vault backups and the older SQLite history for
this Windows account. This action cannot be undone. All versions share
%LOCALAPPDATA%\\Coastal Diagnostics\\Data. You may be asked separately about
previous versions installed by the 4.0.0 and 4.1.0 setup programs.

If the app cannot start, run Uninstall.exe from the same folder, or use
Settings > Apps > Installed apps for the installed edition. The portable
copy has no Installed apps entry. A protected, changed or locked file can
cause a partial uninstall. Close other copies first. Restore a missing
uninstaller from the same 4.2.0 ZIP if needed.

PDFs you export are not encrypted. Personal files, downloaded archives,
other portable copies, operating system records and external backups remain.
""", encoding='utf-8', newline='\r\n')
    manifest("4.2.0", {f.relative_to(app).as_posix():digest(f.read_bytes()) for f in app.rglob('*')
                       if f.is_file() and f!=app/'Uninstall.exe'})


def package():
    dest = release / 'Coastal-Diagnostics-4.2.0-Windows.zip'
    shutil.copyfile(build / 'Uninstall.exe', app/'Uninstall.exe')
    with ZipFile(dest,'w', ZIP_DEFLATED, compresslevel=4) as z:
        for f in sorted(app.rglob('*')):
            if f.is_file():
                assert f.suffix.lower() not in ('.sqlite','.sqlite3','.vault','.lock','.log','.pdf','.pdb','.env')
                z.write(f, f.relative_to(app.parent))
    with ZipFile(dest) as z:
        assert z.testzip() is None
        assert 'Coastal/Uninstall.exe' in z.namelist()
        actual={n.removeprefix('Coastal/'):digest(z.read(n)) for n in z.namelist() if n!='Coastal/Uninstall.exe'}
        assert actual == {line[65:]:line[:64] for line in (build/'4.2.0.lst').read_text('utf8').splitlines()}
        print(len(z.namelist()),"package files verified",dest.stat().st_size,digest(dest.read_bytes()))


if __name__ == '__main__':
    {'prepare':prepare, 'package':package}[sys.argv[1]]()
