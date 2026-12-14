# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['DAITO_DATA.py'],
    pathex=[],
    binaries=[],
    datas=[('driver/ocr_models', 'driver/ocr_models'), ('driver/unei_templates', 'driver/unei_templates'),
           ('driver/keppin_hanbai_templates', 'driver/keppin_hanbai_templates')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['PySide6', 'shiboken6'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Data_DAITO',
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
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='Data_DAITO',
)
