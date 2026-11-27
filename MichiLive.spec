# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all
from PyInstaller.utils.win32.versioninfo import (VSVersionInfo, FixedFileInfo, StringFileInfo, StringTable, StringStruct, VarFileInfo, VarStruct)
from pathlib import Path
import runpy
v = runpy.run_path(str(Path(SPECPATH) / 'version.py'))
version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=v['WINDOWS_VERSION'], prodvers=v['WINDOWS_VERSION'], mask=0x3f, flags=0x2 if '-rc.' in v['APP_VERSION'] else 0, OS=0x40004, fileType=1, subtype=0, date=(0, 0)),
    kids=[StringFileInfo([StringTable('040904B0', [
        StringStruct('CompanyName', v['COMPANY_NAME']),
        StringStruct('FileDescription', v['FILE_DESCRIPTION']),
        StringStruct('FileVersion', '.'.join(map(str, v['WINDOWS_VERSION']))),
        StringStruct('InternalName', 'MichiLive'),
        StringStruct('LegalCopyright', v['COPYRIGHT']),
        StringStruct('OriginalFilename', 'MichiLive.exe'),
        StringStruct('ProductName', v['PRODUCT_NAME']),
        StringStruct('ProductVersion', v['APP_VERSION']),
    ])]), VarFileInfo([VarStruct('Translation', [1033, 1200])])],
)

# Only runtime resources; Python theme modules are collected by Analysis.
root = Path(SPECPATH)
datas = [('assets', 'assets'), ('lang', 'lang'), (str(root / 'legal'), 'legal')]
datas += [(str(root / 'themes' / name), 'themes') for name in (
    'gold.qss', 'sakura.qss', 'cyan.qss', 'typography.qss', 'red.qss', 'purple.qss'
)]
binaries = []
hiddenimports = []
tmp_ret = collect_all('keyring')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('obsws_python')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('websocket', exclude_datas=['tests', 'tests/**', 'tests/**/*'], filter_submodules=lambda name: not (name == 'websocket.tests' or name.startswith('websocket.tests.')))
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('certifi', exclude_datas=['tests', 'tests/**', 'tests/**/*'], filter_submodules=lambda name: not (name == 'certifi.tests' or name.startswith('certifi.tests.')))
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]


# Defensive filter for package test data returned by collect_all.
def is_test_data(entry):
    dest = entry[1].replace(chr(92), '/').strip('/')
    return any(dest == prefix or dest.startswith(prefix + '/')
               for prefix in ('certifi/tests', 'websocket/tests'))

datas = [entry for entry in datas if not is_test_data(entry)]

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['certifi.tests', 'websocket.tests'],
    noarchive=False,
    optimize=0,
)
# PATCH08-B: remove only the audited destination paths.
excluded_paths = {
    'vcruntime140.dll',
    'vcruntime140_1.dll',
    'pyside6/msvcp140.dll',
    'pyside6/msvcp140_1.dll',
    'pyside6/msvcp140_2.dll',
    'pyside6/opengl32sw.dll',
    'pyside6/qt6pdf.dll',
    'pyside6/qt6virtualkeyboard.dll',
    'pyside6/vcruntime140.dll',
    'pyside6/vcruntime140_1.dll',
    'pyside6/plugins/imageformats/qpdf.dll',
    'pyside6/plugins/platforminputcontexts/qtvirtualkeyboardplugin.dll',
    'shiboken6/msvcp140.dll',
    'shiboken6/vcruntime140.dll',
    'shiboken6/vcruntime140_1.dll',
}
def keep_entry(entry):
    return entry[0].replace(chr(92), '/').lower() not in excluded_paths

a.binaries = [entry for entry in a.binaries if keep_entry(entry)]
a.datas = [entry for entry in a.datas if keep_entry(entry)]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='MichiLive',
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
    icon=['assets/michilive_app.ico'],
    version=version_info,
    contents_directory='.',
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='MichiLive',
)
