# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules

project_dir = Path(SPECPATH)
icon_path = project_dir.parent / 'screenshots' / 'CampBell Icon.ico'
configs_dir = project_dir / 'Configs'
config_directories = ('Menudefs', 'Helpdefs', 'Langdefs')
config_files = (
    Path('Functiedefs') / 'Functies.funcdef',
    Path('Functiedefs') / 'Functieoverzicht.def',
    Path('ConstDefs') / 'General.constdef',
)

config_datas = []
for directory in config_directories:
    source = configs_dir / directory
    if not source.is_dir():
        raise FileNotFoundError(f'Configuration directory not found: {source}')
    config_datas.append((str(source), str(Path('Configs') / directory)))
for relative in config_files:
    source = configs_dir / relative
    if not source.is_file():
        raise FileNotFoundError(f'Configuration file not found: {source}')
    config_datas.append((str(source), str(Path('Configs') / relative.parent)))

a = Analysis(
    [str(project_dir / 'main.py')],
    pathex=[str(project_dir)],
    binaries=[],
    datas=[*config_datas, (str(icon_path), '.')],
    hiddenimports=collect_submodules('addons'),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['torch', 'tensorboard', 'dask', 'jax', 'tensorflow', 'IPython', 'pytest'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='Campbel Sci Viewer',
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
    icon=str(icon_path),
)
