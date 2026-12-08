# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path

project_dir = Path(SPECPATH).parent
source_dir = project_dir / "src"
configs_dir = source_dir / "Configs"
icon_path = project_dir / "screenshots" / "CampBell Icon.ico"
if not configs_dir.is_dir():
    raise FileNotFoundError(f"Configuration directory not found: {configs_dir}")

config_directories = ("ChtDefs", "Helpdefs", "ImportProfiles", "Langdefs", "Menudefs")
for directory in config_directories:
    if not (configs_dir / directory).is_dir():
        raise FileNotFoundError(f"Configuration directory not found: {configs_dir / directory}")
config_datas = [
    (str(path), str(Path("Configs") / path.relative_to(configs_dir).parent))
    for directory in config_directories
    for path in (configs_dir / directory).rglob("*")
    if path.is_file() and not path.name.endswith(".bak")
    and not (directory == "Helpdefs" and path.suffix == ".helpdef")
]
for name in ("ViewerOnly.helpdef", "ViewerOnly.en.helpdef"):
    path = project_dir / "vieweronly" / "Helpdefs" / name
    if not path.is_file():
        raise FileNotFoundError(f"Viewer-only help file not found: {path}")
    config_datas.append((str(path), str(Path("Configs") / "Helpdefs")))

a = Analysis(
    [str(project_dir / "vieweronly" / "run_viewer.py")],
    pathex=[str(source_dir)],
    binaries=[],
    datas=[*config_datas, (str(icon_path), ".")],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "torch", "tensorboard", "dask", "jax", "tensorflow", "IPython", "pytest",
        "addons", "scipy", "numba", "llvmlite", "sqlalchemy", "openpyxl", "lxml", "pygments",
    ],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name="Campbell Sci Viewer Only",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(icon_path),
)
