# -*- mode: python ; coding: utf-8 -*-
# All paths below are resolved relative to this spec file (SPECPATH), so the
# repository can be cloned to any directory and built from any working directory.
import os

ROOT = SPECPATH


a = Analysis(
    [os.path.join(ROOT, 'desktop.py')],
    pathex=[],
    binaries=[],
    datas=[(os.path.join(ROOT, 'web'), 'web'),
           (os.path.join(ROOT, 'data', 'cards'), 'cards'),
           (os.path.join(ROOT, 'data', 'detail'), 'detail'),
           (os.path.join(ROOT, 'dist', 'ParamCard_AI_Kit.zip'), 'AI_Kit')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter', 'unittest'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='ParamCard3D',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    version=os.path.join(ROOT, 'assets', 'version_info.txt'),
    icon=[os.path.join(ROOT, 'assets', 'app.ico')],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='ParamCard3D',
)
