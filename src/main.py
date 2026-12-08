from __future__ import annotations

from pathlib import Path
import sys
import tkinter as tk
from tkinter import messagebox
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import pandas as pd

from app_config import CONFIGS_DIR, prepare_external_configs
from file_dialogs import choose_data_file
from i18n import init_language, t
from settings import get_last_dir, set_last_dir


def set_windows_app_user_model_id() -> None:
    if sys.platform != "win32":
        return

    import ctypes

    set_app_id = ctypes.WinDLL("shell32", use_last_error=True).SetCurrentProcessExplicitAppUserModelID
    set_app_id.argtypes = [ctypes.c_wchar_p]
    set_app_id.restype = ctypes.c_long
    result = set_app_id("EddySoc.CampbellSciViewer.2")
    if result < 0:
        raise OSError(t("err.app_id", code=f"{result & 0xFFFFFFFF:08X}"))


def choose_dat_file(parent: tk.Misc | None = None) -> str:
    return choose_data_file(parent, t("dialog.choose_dat"), get_last_dir())


def read_with_profile_setup(source: Path) -> tuple[pd.DataFrame, dict[str, pd.DataFrame]] | None:
    from viewer import read_profiled_file

    while True:
        try:
            return read_profiled_file(source)
        except (OSError, ValueError) as exc:
            root = tk.Tk()
            root.withdraw()
            try:
                if not messagebox.askyesno(
                    t("import_manager.title", default="Import Manager"),
                    t("import_manager.open_after_error",
                      default="Could not open the file: {error}\n\nOpen Import Profiles to adjust the configuration?",
                      error=exc),
                    parent=root,
                ):
                    return None
                from import_manager_editor import ImportManagerEditor
                editor = ImportManagerEditor(root, CONFIGS_DIR / "ImportProfiles")
                root.wait_window(editor)
            finally:
                root.destroy()


def main(*, viewer_only: bool = False) -> None:
    set_windows_app_user_model_id()

    try:
        prepare_external_configs(viewer_only=viewer_only)
    except (OSError, ValueError) as exc:
        messagebox.showerror(
            "Campbell Sci",
            t("err.config_dir", error=exc),
        )
        return
    init_language()

    chooser = tk.Tk()
    chooser.withdraw()
    file_path = choose_dat_file(chooser)
    chooser.destroy()
    if not file_path:
        return

    try:
        from viewer import CampbellViewer, combine_sensor_frames, logger_from_filename

        source = Path(file_path)
        set_last_dir(source.parent)
        
        result = read_with_profile_setup(source)
        if result is None:
            return
        data, sensor_frames = result
        
        logger = logger_from_filename(source)
        if logger in {"BM", "BRAS"}:
            missing = ["6999", "-6999", "7999", "-7999", "NAN", "INF"]
            if sensor_frames:
                sensor_frames = {key: frame.replace(missing, float("nan")) for key, frame in sensor_frames.items()}
                data = combine_sensor_frames(sensor_frames)
            else:
                data = data.replace(missing, float("nan"))
        root = tk.Tk()
        CampbellViewer(root, data, source, logger, sensor_frames=sensor_frames, viewer_only=viewer_only)
        root.mainloop()
    except Exception as exc:
        error_root = tk.Tk()
        error_root.withdraw()
        messagebox.showerror("Campbell Sci", str(exc), parent=error_root)
        error_root.destroy()


if __name__ == "__main__":
    main()
