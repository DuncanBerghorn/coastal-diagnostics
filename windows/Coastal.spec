# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['coastal.py'],
    pathex=[],
    binaries=[],
    datas=[('SpaceGrotesk.ttf','.'), ('font-license.txt','.'), ('Coastal.ico', '.'), ('examples.json', '.'), ('guide.json', '.')],
    hiddenimports=['win32timezone', 'win32evtlog', 'win32serviceutil'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['PySide6.QtNetwork', 'PySide6.QtQml', 'PySide6.QtQuick', 'PySide6.QtOpenGL', 'PySide6.QtWebEngineCore'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Coastal',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    version='version.txt',
    icon=['Lighthouse.ico'],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='Coastal',
)
