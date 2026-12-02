from __future__ import annotations

from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox

from app_config import CONFIGS_DIR
from i18n import t

EXTENSIONS_FILE = CONFIGS_DIR / "Menudefs" / "extensions.menudef"
DEFAULT_EXTENSIONS = (
    "# label or translation key;file patterns separated by spaces\n"
    "filetype.data;*.dat *.csv *.txt *.81x\n"
    "filetype.all;*.*\n"
)


def load_data_filetypes(path: Path | None = None) -> list[tuple[str, str]]:
    path = path if path is not None else EXTENSIONS_FILE
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with path.open("x", encoding="utf-8") as file:
                file.write(DEFAULT_EXTENSIONS)
        except FileExistsError:
            pass
    filetypes = []
    for line_number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        fields = [field.strip() for field in line.split(";")]
        if len(fields) != 2 or not all(fields):
            raise ValueError(t("err.invalid_menudef_line", name=path.name, line=line_number))
        label, patterns = fields
        filetypes.append((t(label, default=label), patterns))
    if not filetypes:
        raise ValueError(t("err.empty_filetypes", name=path.name))
    return filetypes


def choose_data_file(parent: tk.Misc | None, title: str, initialdir: str | None = None) -> str:
    try:
        filetypes = load_data_filetypes()
    except (OSError, ValueError) as exc:
        messagebox.showerror("Campbell Sci", t("err.filetypes", error=exc), parent=parent)
        return ""
    return filedialog.askopenfilename(
        parent=parent, title=title, filetypes=filetypes, initialdir=initialdir,
    )
