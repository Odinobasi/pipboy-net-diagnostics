# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all

datas = [
    ("assets", "assets"),
    ("tests/fixtures", "tests/fixtures"),
]
binaries = []
hiddenimports = ["dns", "dns.resolver", "PySide6.QtMultimedia", "certifi", "truststore"]
tmp_ret = collect_all("PySide6")
datas += tmp_ret[0]
binaries += tmp_ret[1]
hiddenimports += tmp_ret[2]
certifi_ret = collect_all("certifi")
datas += certifi_ret[0]
binaries += certifi_ret[1]
hiddenimports += certifi_ret[2]

a = Analysis(
    ["run_shelterlink.py"],
    pathex=["src"],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="ShelterLink-portable",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="assets/shelterlink.ico",
    uac_admin=True,
)
