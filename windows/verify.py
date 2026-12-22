"""Final independent file and version checks. Run with the Windows build interpreter."""
import hashlib
import json
import marshal
import plistlib
import tarfile
import zipfile
from pathlib import Path, PurePosixPath
from PyInstaller.archive.readers import CArchiveReader

if not __debug__:
    raise RuntimeError('Verification requires assertions enabled.')

base = Path(__file__).resolve().parents[1]
build = base / 'build'
out = base / 'release'
ver = '4.2.0'
product = f'Coastal-Diagnostics-{ver}-'
sha = lambda data: hashlib.sha256(data).hexdigest()


def members(names, prefix):
    assert len(set(k.casefold() for k in names)) == len(names)
    for k in names:
        path = PurePosixPath(k)
        assert k.startswith(prefix) and k == str(path)
        assert '..' not in path.parts and '\\' not in k and ':' not in k
        assert path.suffix.lower() not in {'.sqlite','.sqlite3','.vault','.db','.lock','.log','.pdf','.pdb','.env'}


def windows():
    portable = out / (product + 'Windows.zip')
    setup = out / f'Coastal-Setup-{ver}.exe'
    assert setup.read_bytes().count(portable.read_bytes()) == 1
    expected = {l[65:]: l[:64] for l in (build / (ver+'.lst')).read_text('utf-8').splitlines()}
    expected['Uninstall.exe'] = sha((build / 'Uninstall.exe').read_bytes())
    with zipfile.ZipFile(portable) as z:
        members(z.namelist(), 'Coastal/')
        assert z.testzip() is None
        assert {n[8:]:sha(z.read(n)) for n in z.namelist()} == expected
        assert b'Uninstall.exe' in z.read('Coastal/Start here.txt')
    exe = build / 'win/Coastal/Coastal.exe'
    assert sha(exe.read_bytes()) == expected['Coastal.exe']
    archive = CArchiveReader(str(exe))
    pyz = archive.open_embedded_archive('PYZ.pyz')
    for module in ['removal', 'uninstall_ui', 'coastal']:
        code = marshal.loads(archive.extract(module)) if module == 'coastal' else pyz.extract(module)
        source = (base / 'windows' / (module+'.py')).read_bytes()
        assert compile(source,code.co_filename,'exec',dont_inherit=True,optimize=0) == code, module
    print('Windows installer, portable archive, uninstaller and compiled app sources verified:',len(expected),'files')


def unix(mac):
    prefix = 'Coastal Diagnostics.app/' if mac else 'Coastal Diagnostics/'
    if mac:
        with zipfile.ZipFile(out / (product + 'macOS-arm64.zip')) as z:
            members(z.namelist(),prefix)
            assert z.testzip() is None
            contents = {n[len(prefix):]:z.read(n) for n in z.namelist()}
            modes = {i.filename[len(prefix):]:i.external_attr>>16 for i in z.infolist()}
        info = plistlib.loads(contents['Contents/Info.plist'])
        assert info['CFBundleVersion'] == info['CFBundleShortVersionString'] == ver
        launcher,uv = 'Contents/MacOS/Coastal','Contents/MacOS/uv'
    else:
        with tarfile.open(out / (product + 'Linux-x86_64.tar.gz')) as tar:
            members(tar.getnames(),prefix)
            assert all(entry.isfile() for entry in tar)
            contents = {i.name[len(prefix):]:tar.extractfile(i).read() for i in tar}
            modes = {i.name[len(prefix):]:i.mode for i in tar}
        launcher,uv = 'Coastal-Diagnostics','uv'
    assert {f for f,m in modes.items() if m & 0o111} == {launcher,uv}
    receipt = json.loads(contents.pop('installed-files.json'))
    assert receipt['product']=='Coastal Diagnostics' and receipt['version']==ver and receipt['kind']=='app'
    assert {n:sha(b) for n,b in contents.items()} == receipt['files']
    assert {Path(n).name for n in contents} >= {'removal.py','uninstall_ui.py','coastal.py','README.txt'}
    for name,b in contents.items():
        if name.endswith('.py') or name == launcher:
            src = 'launcher.sh' if name==launcher else Path(name).name
            assert b == (base/'unix'/src).read_bytes().replace(b'\r\n',b'\n'), name
    print('macOS' if mac else 'Linux','archive, receipt, executable permissions and sources verified:',len(contents),'files plus receipt')


windows()
unix(False)
unix(True)
sums = {l[66:]:l[:64] for l in (out/'SHA256SUMS.txt').read_text('utf8').splitlines()}
assert len(sums) == 4
assert {p.name:sha(p.read_bytes()) for p in out.iterdir() if p.suffix in {'.gz','.zip','.exe'}} == sums
print('All four release checksums verified.')
