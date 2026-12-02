from __future__ import annotations

from pathlib import Path
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox, simpledialog, ttk
from typing import Callable

from column_sort import ColumnListSort
from formulas import backup_original
from i18n import t
from listbox_selection import replace_item, select_item, update_buttons
from chart_format import (
    format_chart_columns,
    migrate_legacy_line_color,
    parse_chart_columns,
    parse_chart_fields,
    parse_chart_options,
    parse_configured_column,
    set_configured_column_color,
    validate_chart_path,
)

CHART_TYPES = ["line", "bar", "bar_grouped", "bar_range", "bar_grouped_range", "scatter", "xy_line", "windroos"]
TIME_CHART_TYPES = {"line", "bar", "bar_grouped", "bar_range", "bar_grouped_range"}
XY_CHART_TYPES = {"scatter", "xy_line"}
COLORS = ["", "red", "blue", "cyan", "yellow", "green", "orange", "purple", "gray", "black"]
HEADER = (
    "# name;type;columns;minimum;maximum;number format;tab color\n"
    "# type=windroos: first column = wind direction; optional extra columns = concentrations (mean per direction); omit the line for loggers without a windrose.\n"
    "# tab color: hex code or a readable color name\n"
    "# line columns may end with @secondary and/or @color=#RRGGBB; no color uses automatic colors\n"
    "# optional eighth field: linear (scatter trendline); legacy chart colors are migrated to columns\n"
    "# optional ninth field: legacy line color after a scatter trendline\n"
    "# scatter: separate alternative column names for each axis with |, in preference order\n"
    "# xy_line: connects Y/X points in measurement order\n"
    "# column names containing commas are quoted; quotes inside names are doubled\n"
)


def new_chart(index: int) -> dict:
    return {"name": t("chart.default_name", number=index), "type": "line", "columns": [], "minimum": "", "maximum": "", "format": "0.0", "color": ""}


def chart_to_line(chart: dict, time_column: str) -> str:
    columns = list(chart["columns"])
    # Lijn- en staafgrafieken gebruiken de tijdkolom als x-as.
    if chart["type"] in TIME_CHART_TYPES and not any(parse_configured_column(c)[0] == time_column for c in columns):
        columns.insert(0, time_column)
    fields = [chart["name"], chart["type"], format_chart_columns(columns), chart["minimum"], chart["maximum"], chart["format"], chart["color"]]
    if chart["type"] == "scatter" and chart.get("trend") == "linear":
        fields.append("linear")
    return ";".join(str(f).replace(";", ",").strip() for f in fields)


class ChartEditor(tk.Toplevel):
    def __init__(
        self,
        parent: tk.Misc,
        headers: list[str],
        logger: str,
        config_dir: Path,
        location: str | None = None,
        on_saved: Callable[[Path], None] | None = None,
        initial_path: Path | None = None,
        on_opened: Callable[[Path], list[str] | None] | None = None,
        on_write: Callable[[Path, str], bool] | None = None,
        find_existing: bool = True,
    ):
        super().__init__(parent)
        self.title(t("chart_editor.title_new"))
        self.geometry("980x600")
        self.headers = headers
        self.time_column = headers[0] if headers else "TIMESTAMP"
        self.logger = logger
        self.location = location
        self.config_dir = Path(config_dir)
        self.on_saved = on_saved
        self.on_opened = on_opened
        self.on_write = on_write
        self.charts: list[dict] = []
        self.current: int | None = None
        self.loaded_path = initial_path if initial_path is not None else (self._find_existing() if find_existing else None)
        self._build()
        charts = self._read_charts(self.loaded_path) if self.loaded_path else None
        if charts:
            self._set_charts(charts)
            if self.loaded_path is not None:
                self.title(t("chart_editor.title_edit", name=self.loaded_path.name))
        else:
            self.loaded_path = None
            self._add_chart()

    def _find_existing(self) -> Path | None:
        names = []
        if self.location:
            names.append(f"{self.logger.upper()}_{self.location.upper()}")
        names.append(self.logger.upper())
        if self.logger.upper() == "BRAS":
            names.append("BM")
        candidates = [
            self.config_dir / f"{name}.chtdef"
            for name in names
        ]
        return next((path for path in candidates if path.is_file()), None)

    def _build(self) -> None:
        left = ttk.Frame(self, padding=8)
        left.pack(side="left", fill="y")
        ttk.Label(left, text=t("chart_editor.charts")).pack(anchor="w")
        self.chart_list = tk.Listbox(left, width=24, selectmode="extended", exportselection=False)
        self.chart_list.pack(fill="y", expand=True)
        self.chart_list.bind("<<ListboxSelect>>", self._on_select)
        ttk.Button(left, text=t("button.add"), command=self._add_chart).pack(fill="x", pady=1)
        self.remove_button = ttk.Button(left, text=t("button.remove"), command=self._remove_chart)
        self.remove_button.pack(fill="x", pady=1)
        self.move_buttons = [
            ttk.Button(left, text=t("button.up"), command=lambda: self._move(-1)),
            ttk.Button(left, text=t("button.down"), command=lambda: self._move(1)),
        ]
        for button in self.move_buttons:
            button.pack(fill="x", pady=1)

        right = ttk.Frame(self, padding=8)
        right.pack(side="left", fill="both", expand=True)
        form = ttk.Frame(right)
        form.pack(fill="x")
        self.name_var = tk.StringVar()
        self.type_var = tk.StringVar(value="line")
        self.type_labels = {kind: t(f"chart_editor.type.{kind}", default=kind) for kind in CHART_TYPES}
        self.min_var = tk.StringVar()
        self.max_var = tk.StringVar()
        self.format_var = tk.StringVar(value="0.0")
        self.color_var = tk.StringVar()
        self.trend_var = tk.BooleanVar(value=False)
        self.name_entry = ttk.Entry(form, textvariable=self.name_var)
        rows = [(t("chart_editor.name"), self.name_entry),
                (t("chart_editor.type"), ttk.Combobox(form, textvariable=self.type_var, values=list(self.type_labels.values()), state="readonly")),
                (t("chart_editor.minimum"), ttk.Entry(form, textvariable=self.min_var)),
                (t("chart_editor.maximum"), ttk.Entry(form, textvariable=self.max_var)),
                (t("chart_editor.number_format"), ttk.Entry(form, textvariable=self.format_var)),
                (t("chart_editor.tab_color"), ttk.Combobox(form, textvariable=self.color_var, values=COLORS))]
        for row, (label, widget) in enumerate(rows):
            ttk.Label(form, text=label).grid(row=row, column=0, sticky="w", pady=2)
            widget.grid(row=row, column=1, sticky="ew", padx=6, pady=2)
        self.trend_button = ttk.Checkbutton(form, text=t("chart_editor.trend_linear"), variable=self.trend_var)
        self.trend_button.grid(row=len(rows), column=1, sticky="w", padx=6, pady=2)
        form.columnconfigure(1, weight=1)
        rows[1][1].bind("<<ComboboxSelected>>", lambda _e: self._update_hint())

        pick = ttk.Frame(right)
        pick.pack(fill="both", expand=True, pady=(10, 0))
        avail = ttk.Frame(pick)
        avail.pack(side="left", fill="both", expand=True)
        ttk.Label(avail, text=t("chart_editor.dat_columns")).pack(anchor="w")
        self.available = tk.Listbox(avail, selectmode="extended", exportselection=False)
        self.column_sort = ColumnListSort(avail, self.available, self.headers)
        self.column_sort.button.pack(anchor="w")
        self.available.pack(fill="both", expand=True)

        buttons = ttk.Frame(pick, padding=6)
        buttons.pack(side="left")
        self.primary_button = ttk.Button(buttons, text=t("chart_editor.primary"), command=lambda: self._assign(False))
        self.primary_button.pack(fill="x", pady=2)
        self.secondary_button = ttk.Button(buttons, text=t("chart_editor.secondary"), command=lambda: self._assign(True))
        self.secondary_button.pack(fill="x", pady=2)
        self.alternative_button = ttk.Button(buttons, text=t("chart_editor.scatter_add_alternative"), command=self._add_scatter_alternatives)
        self.alternative_button.pack(fill="x", pady=2)
        self.edit_alternatives_button = ttk.Button(buttons, text=t("chart_editor.scatter_edit_alternatives"), command=self._edit_scatter_alternatives)
        self.edit_alternatives_button.pack(fill="x", pady=2)
        ttk.Button(buttons, text=t("chart_editor.unassign"), command=self._unassign).pack(fill="x", pady=2)

        chosen = ttk.Frame(pick)
        chosen.pack(side="left", fill="both", expand=True)
        self.hint = tk.StringVar()
        ttk.Label(chosen, textvariable=self.hint).pack(anchor="w")
        self.color_hint = ttk.Label(chosen, text=t("chart_editor.column_color_hint"))
        self.color_hint.pack(anchor="w")
        self.selected = tk.Listbox(chosen, selectmode="extended", exportselection=False)
        self.selected.pack(fill="both", expand=True)
        self.selected.bind("<Double-Button-1>", self._choose_selected_column_color)
        reorder = ttk.Frame(chosen)
        reorder.pack(fill="x")
        ttk.Button(reorder, text=t("button.up"), command=lambda: self._move_selected(-1)).pack(side="left")
        ttk.Button(reorder, text=t("button.down"), command=lambda: self._move_selected(1)).pack(side="left", padx=(4, 0))
        self.auto_color_button = ttk.Button(
            reorder, text=t("chart_editor.auto_color"), command=self._use_automatic_column_color,
        )
        self.auto_color_button.pack(side="right")

        bottom = ttk.Frame(right)
        bottom.pack(fill="x", pady=(10, 0))
        ttk.Button(bottom, text=t("chart_editor.load"), command=self._open).pack(side="left")
        ttk.Button(bottom, text=t("chart_editor.save_as"), command=lambda: self._save(save_as=True)).pack(side="right")
        ttk.Button(bottom, text=t("button.save"), command=self._save).pack(side="right", padx=(0, 8))

    def _update_hint(self) -> None:
        kind = self._chart_type()
        self.secondary_button.configure(state="disabled" if kind in XY_CHART_TYPES else "normal")
        self.alternative_button.configure(state="normal" if kind in XY_CHART_TYPES else "disabled")
        self.edit_alternatives_button.configure(state="normal" if kind in XY_CHART_TYPES else "disabled")
        self.primary_button.configure(text=t("chart_editor.assign") if kind in XY_CHART_TYPES else t("chart_editor.primary"))
        self.trend_button.configure(state="normal" if kind == "scatter" else "disabled")
        self.auto_color_button.configure(state="normal" if kind == "line" else "disabled")
        self.color_hint.configure(state="normal" if kind == "line" else "disabled")
        self.hint.set(t({
            "line": "chart_editor.hint_time",
            "bar": "chart_editor.hint_time",
            "bar_grouped": "chart_editor.hint_grouped",
            "bar_range": "chart_editor.hint_range",
            "bar_grouped_range": "chart_editor.hint_grouped_range",
            "scatter": "chart_editor.hint_scatter",
            "xy_line": "chart_editor.hint_xy_line",
            "windroos": "chart_editor.hint_windrose",
        }[kind]))

    def _choose_selected_column_color(self, event: tk.Event) -> str:
        if self._chart_type() != "line":
            return "break"
        index = self.selected.nearest(event.y)
        bounds = self.selected.bbox(index)
        if bounds is None or not bounds[1] <= event.y < bounds[1] + bounds[3]:
            return "break"
        self.selected.selection_clear(0, "end")
        self.selected.selection_set(index)
        configured = self.selected.get(index)
        _, _, existing_color = parse_configured_column(configured)
        if existing_color:
            try:
                self.winfo_rgb(existing_color)
            except tk.TclError:
                existing_color = None
        _, selected_color = colorchooser.askcolor(
            color=existing_color,
            title=t("chart_editor.choose_column_color"),
            parent=self,
        )
        if selected_color:
            replace_item(
                self.selected, index,
                set_configured_column_color(configured, selected_color),
            )
            select_item(self.selected, index)
        return "break"

    def _use_automatic_column_color(self) -> None:
        if self._chart_type() != "line":
            return
        for index in self.selected.curselection():
            configured = self.selected.get(index)
            self.selected.delete(index)
            self.selected.insert(index, set_configured_column_color(configured, None))
            self.selected.selection_set(index)

    def _chart_type(self) -> str:
        return next((kind for kind, label in self.type_labels.items() if label == self.type_var.get()), self.type_var.get())

    def _commit(self) -> None:
        if self.current is None:
            return
        chart = self.charts[self.current]
        chart.update(name=self.name_var.get().strip() or t("chart.default_name", number=self.current + 1), type=self._chart_type(),
                     minimum=self.min_var.get().strip(), maximum=self.max_var.get().strip(),
                     format=self.format_var.get().strip(), color=self.color_var.get().strip(),
                     columns=list(self.selected.get(0, "end")),
                     trend="linear" if self._chart_type() == "scatter" and self.trend_var.get() else "")
        replace_item(self.chart_list, self.current, chart["name"])

    def _load(self, index: int) -> None:
        self.current = index
        chart = self.charts[index]
        self.name_var.set(chart["name"])
        kind = str(chart["type"])
        self.type_var.set(self.type_labels.get(kind, kind))
        self.trend_var.set(chart.get("trend") == "linear")
        self.min_var.set(chart["minimum"])
        self.max_var.set(chart["maximum"])
        self.format_var.set(chart["format"])
        self.color_var.set(chart["color"])
        self.selected.delete(0, "end")
        for column in chart["columns"]:
            self.selected.insert("end", column)
        self._update_hint()
        select_item(self.chart_list, index)
        update_buttons(self.chart_list, self.remove_button, self.move_buttons)

    def _on_select(self, _event: object) -> None:
        selection = self.chart_list.curselection()
        if len(selection) == 1 and selection[0] != self.current:
            self._commit()
            self._load(selection[0])
        else:
            update_buttons(self.chart_list, self.remove_button, self.move_buttons)

    def _add_chart(self) -> None:
        self._commit()
        self.charts.append(new_chart(len(self.charts) + 1))
        self.chart_list.insert("end", self.charts[-1]["name"])
        self._load(len(self.charts) - 1)
        self.after_idle(self._focus_name)

    def _focus_name(self) -> None:
        self.name_entry.focus_set()
        self.name_entry.select_range(0, "end")
        self.name_entry.icursor("end")

    def _remove_chart(self) -> None:
        selection = self.chart_list.curselection()
        if not selection:
            return
        self._commit()
        for index in reversed(selection):
            del self.charts[index]
            self.chart_list.delete(index)
        self.current = None
        if self.charts:
            self._load(min(selection[0], len(self.charts) - 1))
        else:
            self._add_chart()

    def _move(self, step: int) -> None:
        if self.current is None or self.chart_list.curselection() != (self.current,):
            return
        self._commit()
        target = self.current + step
        if not 0 <= target < len(self.charts):
            return
        self.charts[self.current], self.charts[target] = self.charts[target], self.charts[self.current]
        names = [chart["name"] for chart in self.charts]
        self.chart_list.delete(0, "end")
        for name in names:
            self.chart_list.insert("end", name)
        self._load(target)

    def _assign(self, secondary: bool) -> None:
        if secondary and self._chart_type() in XY_CHART_TYPES:
            return
        existing = {
            name.split("@")[0]
            for c in self.selected.get(0, "end")
            for name in (c.split("|") if self._chart_type() in XY_CHART_TYPES else [c])
        }
        selected = {self.available.get(index) for index in self.available.curselection()}
        for header in self.headers:
            if header not in selected:
                continue
            if header in existing:
                continue
            self.selected.insert("end", f"{header}@secondary" if secondary and self._chart_type() == "line" else header)
            existing.add(header)

    def _scatter_axis_selection(self) -> int | None:
        selection = self.selected.curselection()
        if self._chart_type() not in XY_CHART_TYPES or len(selection) != 1:
            messagebox.showwarning(t("chart_editor.title_new"), t("chart_editor.scatter_select_axis"), parent=self)
            return None
        return selection[0]

    def _add_scatter_alternatives(self) -> None:
        index = self._scatter_axis_selection()
        if index is None:
            return
        selected = {self.available.get(i) for i in self.available.curselection()}
        if not selected:
            messagebox.showwarning(t("chart_editor.title_new"), t("chart_editor.scatter_select_alternative"), parent=self)
            return
        names = self.selected.get(index).split("|")
        existing = {name.strip().casefold() for name in names}
        for header in self.headers:
            if header in selected and header.strip().casefold() not in existing:
                if any(char in header for char in "|;"):
                    messagebox.showwarning(t("chart_editor.title_new"), t("chart_editor.scatter_invalid_names"), parent=self)
                    return
                names.append(header)
                existing.add(header.strip().casefold())
        replace_item(self.selected, index, "|".join(names))
        select_item(self.selected, index)

    def _edit_scatter_alternatives(self) -> None:
        index = self._scatter_axis_selection()
        if index is None:
            return
        value = simpledialog.askstring(
            t("chart_editor.scatter_edit_alternatives"), t("chart_editor.scatter_names_prompt"),
            initialvalue=format_chart_columns(self.selected.get(index).split("|")), parent=self,
        )
        if value is None:
            return
        try:
            names = parse_chart_columns(value)
        except ValueError:
            messagebox.showwarning(t("chart_editor.title_new"), t("chart_editor.scatter_invalid_names"), parent=self)
            return
        if any(not name or "|" in name or ";" in name for name in names):
            messagebox.showwarning(t("chart_editor.title_new"), t("chart_editor.scatter_invalid_names"), parent=self)
            return
        replace_item(self.selected, index, "|".join(names))
        select_item(self.selected, index)

    def _unassign(self) -> None:
        selection = self.selected.curselection()
        for index in reversed(selection):
            self.selected.delete(index)
        if selection and self.selected.size():
            select_item(self.selected, min(selection[0], self.selected.size() - 1))

    def _move_selected(self, step: int) -> None:
        selected = set(self.selected.curselection())
        if not selected:
            return
        columns = list(self.selected.get(0, "end"))
        for index in sorted(selected, reverse=step > 0):
            target = index + step
            if 0 <= target < len(columns) and target not in selected:
                columns[index], columns[target] = columns[target], columns[index]
                selected.remove(index)
                selected.add(target)
        self.selected.delete(0, "end")
        for column in columns:
            self.selected.insert("end", column)
        for index in sorted(selected):
            self.selected.selection_set(index)
        self.selected.see(min(selected) if step < 0 else max(selected))

    def _open(self) -> None:
        config_name = f"{self.logger}_{self.location}" if self.location else self.logger
        path = filedialog.askopenfilename(
            parent=self, title=t("chart_editor.open_title"), initialdir=self.config_dir,
            initialfile=f"{config_name}.chtdef", filetypes=[("Chart definitions", "*.chtdef")])
        if not path:
            return
        try:
            validate_chart_path(Path(path))
            charts = self._read_charts(Path(path))
        except (OSError, ValueError) as exc:
            messagebox.showerror(t("chart_editor.title_new"), str(exc), parent=self)
            return
        if charts is None:
            return
        if not charts:
            messagebox.showwarning(t("chart_editor.title_new"), t("chart_editor.no_charts"), parent=self)
            return
        if self.on_opened:
            headers = self.on_opened(Path(path))
            if headers is None:
                return
            self.headers = headers
            self.time_column = headers[0] if headers else "TIMESTAMP"
            self.column_sort.set_values(headers)
        self.loaded_path = Path(path)
        self.title(t("chart_editor.title_edit", name=self.loaded_path.name))
        self._set_charts(charts)

    def _read_charts(self, path: Path) -> list[dict] | None:
        validate_chart_path(path)
        charts = []
        for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            try:
                fields = parse_chart_fields(line, path.name, number)
                cols = [c for c in parse_chart_columns(fields[2]) if c]
            except ValueError:
                messagebox.showerror(t("chart_editor.title_new"), t("chart_editor.invalid_line", number=number, name=path.name), parent=self)
                return None
            name, kind, _columns, minimum, maximum, fmt, color = fields[:7]
            trend, line_color = parse_chart_options(fields)
            # De tijdkolom wordt bij opslaan weer automatisch toegevoegd.
            if kind.lower() in TIME_CHART_TYPES and cols and cols[0].upper() == self.time_column.upper():
                cols = cols[1:]
            cols = migrate_legacy_line_color(kind, cols, line_color)
            charts.append({"name": name, "type": kind.lower(), "columns": cols, "minimum": minimum,
                           "maximum": maximum, "format": fmt, "color": color, "trend": trend})
        return charts

    def _set_charts(self, charts: list[dict]) -> None:
        self.charts = charts
        self.current = None
        self.chart_list.delete(0, "end")
        for chart in charts:
            self.chart_list.insert("end", chart["name"])
        self._load(0)

    def _save(self, save_as: bool = False) -> None:
        self._commit()
        problems = []
        charts = []
        for chart in self.charts:
            if not chart["columns"]:
                continue
            needed = 2 if chart["type"] in XY_CHART_TYPES else 1
            if len(chart["columns"]) < needed:
                problems.append(t("chart_editor.min_columns", name=chart["name"], needed=needed))
            if chart["type"] in XY_CHART_TYPES and len(chart["columns"]) != 2:
                problems.append(t("chart_editor.xy_columns", name=chart["name"]))
            if chart["type"] in XY_CHART_TYPES and any(
                not name.strip() for column in chart["columns"] for name in column.split("|")
            ):
                problems.append(t("chart_editor.scatter_invalid_names"))
            for column in chart["columns"]:
                _, _, column_color = parse_configured_column(column)
                if column_color:
                    try:
                        self.winfo_rgb(column_color)
                    except tk.TclError:
                        problems.append(t(
                            "chart_editor.invalid_column_color",
                            column=column,
                            color=column_color,
                        ))
            if chart["type"] == "bar_range" and len(chart["columns"]) != 3:
                problems.append(t("chart_editor.range_columns", name=chart["name"]))
            if chart["type"] == "bar_grouped_range" and (
                len(chart["columns"]) < 6 or len(chart["columns"]) % 3
            ):
                problems.append(t("chart_editor.grouped_range_columns", name=chart["name"]))
            if chart["type"] in {"bar_range", "bar_grouped", "bar_grouped_range"} and any(
                column.split("@")[0].strip().upper() == self.time_column.upper()
                for column in chart["columns"]
            ):
                problems.append(t("chart_editor.auto_time", name=chart["name"]))
            charts.append(chart)
        if problems:
            messagebox.showwarning(t("chart_editor.title_new"), "\n".join(problems), parent=self)
            return
        if not charts:
            messagebox.showwarning(t("chart_editor.title_new"), t("chart_editor.choose_columns"), parent=self)
            return
        path = self.loaded_path
        if save_as or path is None:
            config_name = path.stem if path else (f"{self.logger}_{self.location}" if self.location else self.logger)
            selected = filedialog.asksaveasfilename(
                parent=self, title=t("chart_editor.save_title"), defaultextension=".chtdef", initialdir=self.config_dir,
                initialfile=f"{config_name}.chtdef", filetypes=[("Chart definitions", "*.chtdef")])
            if not selected:
                return
            path = Path(selected)
        lines = [chart_to_line(chart, self.time_column) for chart in charts]
        try:
            validate_chart_path(path)
            content = HEADER + "\n".join(lines) + "\n"
            if self.on_write:
                if not self.on_write(path, content):
                    return
            else:
                backup_original(path)
                path.write_text(content, encoding="utf-8")
        except (OSError, ValueError) as exc:
            messagebox.showerror(t("dialog.save_failed"), str(exc), parent=self)
            return
        self.destroy()
        if self.on_saved:
            self.on_saved(path)
