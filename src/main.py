from __future__ import annotations

from pathlib import Path
import sys
import tkinter as tk
from tkinter import filedialog, messagebox

from app_config import prepare_external_configs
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
    return filedialog.askopenfilename(
        parent=parent,
        title=t("dialog.choose_dat"),
        filetypes=[(t("filetype.data"), "*.dat *.csv *.txt"), (t("filetype.all"), "*.*")],
        initialdir=get_last_dir(),
    )


def main() -> None:
    set_windows_app_user_model_id()

    try:
        prepare_external_configs()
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
        from viewer import CampbellViewer, logger_from_filename, read_dat_file

        source = Path(file_path)
        set_last_dir(source.parent)
        logger = logger_from_filename(source)
        data = read_dat_file(source)
        if logger in {"BM", "BRAS"}:
            data = data.replace(["6999", "-6999", "7999", "-7999", "NAN", "INF"], float("nan"))
        root = tk.Tk()
        CampbellViewer(root, data, source, logger)
        root.mainloop()
    except Exception as exc:
        error_root = tk.Tk()
        error_root.withdraw()
        messagebox.showerror("Campbell Sci", str(exc), parent=error_root)
        error_root.destroy()


if __name__ == "__main__":
    main()
