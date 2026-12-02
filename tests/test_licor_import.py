from __future__ import annotations

import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from import_manager import DataImporter, parse_licor_blocks
from import_profiles import ImportProfile, ImportProfileManager
from import_manager_editor import ImportManagerEditor
from i18n import t
import viewer


def block(port: str, date: str, value: str, footer: str = "ok") -> str:
    return (
        f"LI-8100:\t0\nPort#:\t{port}\nObs#:\t1\n"
        f"Type\tEtime\tDate\tCO2\tAnnotation\n"
        f"1\t0\t{date}\t{value}\n"
        f"2\t1\t{date}\t{value}\n"
        f"Result:\t{footer}\n\n"
    )


class LicorImportTests(unittest.TestCase):
    def test_blocks_group_by_selected_metadata_field_and_keep_all_rows(self) -> None:
        text = block("1", "2020-01-01", "10") + block("2", "2020-01-02", "20") + block("1", "2020-01-03", "30")
        blocks = parse_licor_blocks(text.splitlines())
        self.assertEqual(blocks[0][0]["Result"], "ok")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.81x"
            path.write_text(text, encoding="utf-8")
            profile = ImportProfile(name="renamed", file_extensions=[".81x"], timestamp_column="Date", sensor_id_field="Port#")
            importer = DataImporter(ImportProfileManager(Path(directory) / "profiles"))
            frames = importer.import_sensor_file(path, profile)
            combined = importer.import_file(path, profile)
            profile.sensor_id_field = "Result"
            by_footer = importer.import_sensor_file(path, profile)
        self.assertEqual(list(frames), ["1", "2"])
        self.assertEqual(len(by_footer["ok"]), 6)
        self.assertEqual(list(frames["1"]["CO2"]), ["10", "10", "30", "30"])
        self.assertEqual(list(frames["1"]["Type"]), ["1", "2", "1", "2"])
        self.assertEqual(frames["1"].columns[0], "Date")
        self.assertEqual(len(frames["2"]), 2)
        self.assertEqual(list(combined["CO2"]), ["10", "10", "20", "20", "30", "30"])

    def test_missing_sensor_or_timestamp_is_an_error(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.81x"
            path.write_text(block("", "2020-01-01", "10"), encoding="utf-8")
            importer = DataImporter(ImportProfileManager(Path(directory) / "profiles"))
            profile = ImportProfile(name="LI", file_extensions=[".81x"], timestamp_column="Date", sensor_id_field="Port#")
            with self.assertRaisesRegex(ValueError, "Port#"):
                importer.import_sensor_file(path, profile)
            path.write_text(block("1", "2020-01-01", "10"), encoding="utf-8")
            profile.timestamp_column = "Missing"
            with self.assertRaisesRegex(ValueError, "Missing"):
                importer.import_sensor_file(path, profile)

    def test_short_error_event_preserves_annotation(self) -> None:
        text = block("1", "2020-01-01", "10").replace(
            "Result:\tok", '-1\t0\t2020-01-01\t"Chamber close not detected"\nResult:\tok'
        )
        _, columns, rows = parse_licor_blocks(text.splitlines())[0]
        self.assertEqual(rows[-1][columns.index("Annotation")], "Chamber close not detected")
        self.assertEqual(rows[-1][columns.index("CO2")], "")

    def test_single_timestamp_is_used_as_chart_axis(self) -> None:
        values, is_date = viewer._sensor_x_values(pd.Series(["2020-01-01 10:00:00"]))
        self.assertTrue(is_date)
        self.assertEqual(values.iloc[0], pd.Timestamp("2020-01-01 10:00:00"))
        with self.assertRaises(ValueError):
            viewer._sensor_x_values(pd.Series(["not a time"]))

    def test_legacy_profile_defaults_to_port(self) -> None:
        profile = ImportProfile.from_dict({"name": "LI", "file_extensions": ["81X"]})
        self.assertEqual(profile.sensor_id_field, "Port#")
        self.assertEqual(ImportProfile.from_dict(profile.to_dict()), profile)
        with tempfile.TemporaryDirectory() as directory:
            manager = ImportProfileManager(Path(directory))
            manager.save_profile("licor_81x", profile)
            self.assertEqual(manager.get_profile_for_file(Path("file.81x")), profile)

    def test_metadata_options_include_footer_fields_and_are_saved(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            source = path / "sample.81x"
            source.write_text(block("1", "2020-01-01", "10"), encoding="utf-8")
            root = tk.Tk()
            root.withdraw()
            try:
                editor = ImportManagerEditor(root, path / "profiles", source_file=source)
                ids = [profile_id for profile_id, _ in editor.manager.list_profiles()]
                self.assertEqual(editor.profile_listbox.curselection(), (ids.index("licor_81x"),))
                self.assertIn("Port#", editor.metadata_fields)
                self.assertIn("Result", editor.metadata_fields)
                self.assertNotIn("CO2", editor.metadata_fields)
                self.assertEqual(len(editor.notebook.tabs()), 1)
                self.assertIn("Date", editor.timestamp_column_combo.cget("values"))
                self.assertNotIn("Port#", editor.timestamp_column_combo.cget("values"))
                editor.sensor_field_var.set("Result")
                editor._on_settings_changed()
                editor.sensor_field_var.set(t("import_manager.no_sensor", default="(None)"))
                editor._on_settings_changed()
                editor.destroy()
                reloaded = ImportProfileManager(path / "profiles").get_profile("licor_81x")
                assert reloaded is not None
                self.assertEqual(reloaded.sensor_id_field, "")
            finally:
                root.destroy()

    def test_selectors_load_example_and_remember_it_when_switching_profiles(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            source = path / "sample.81x"
            source.write_text(block("1", "2020-01-01", "10") + block("2", "2020-01-02", "20"), encoding="utf-8")
            root = tk.Tk()
            root.withdraw()
            try:
                editor = ImportManagerEditor(root, path / "profiles")
                ids = [profile_id for profile_id, _ in editor.manager.list_profiles()]
                editor.profile_listbox.selection_set(ids.index("licor_81x"))
                editor._on_profile_selected()
                self.assertEqual(editor.timestamp_column_combo.cget("values"), "")
                with patch("tkinter.filedialog.askopenfilename", return_value=str(source)):
                    editor.sensor_file_button.invoke()
                root.update()
                timestamps = editor.timestamp_column_combo.cget("values")
                metadata = editor.sensor_field_combo.cget("values")
                self.assertIn("Date", timestamps)
                self.assertIn("Port#", metadata)
                self.assertIn("Result", metadata)
                self.assertNotIn("Date", metadata)
                editor.timestamp_column_combo.current(timestamps.index("Etime"))
                editor.timestamp_column_combo.event_generate("<<ComboboxSelected>>")
                editor.sensor_field_combo.current(metadata.index("Result"))
                editor.sensor_field_combo.event_generate("<<ComboboxSelected>>")
                root.update()
                editor.profile_listbox.selection_clear(0, tk.END)
                editor.profile_listbox.selection_set(ids.index("campbell_toa5"))
                editor._on_profile_selected()
                self.assertEqual(editor.sensor_field_combo.winfo_manager(), "")
                editor.profile_listbox.selection_clear(0, tk.END)
                editor.profile_listbox.selection_set(ids.index("licor_81x"))
                editor._on_profile_selected()
                self.assertIn("Date", editor.timestamp_column_combo.cget("values"))
                self.assertIn("Port#", editor.sensor_field_combo.cget("values"))
                self.assertEqual(editor.timestamp_column_var.get(), "Etime")
                self.assertEqual(editor.sensor_field_var.get(), "Result")
                profile = ImportProfileManager(path / "profiles").get_profile("licor_81x")
                assert profile is not None
                self.assertEqual((profile.timestamp_column, profile.sensor_id_field), ("Etime", "Result"))
            finally:
                root.destroy()

    def test_import_without_sensor_field_keeps_all_observations(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.81x"
            path.write_text(block("1", "2020-01-01", "10") + block("2", "2020-01-02", "20"), encoding="utf-8")
            profile = ImportProfile(name="LI", file_extensions=[".81x"], timestamp_column="Date")
            frame = DataImporter(ImportProfileManager(Path(directory) / "profiles")).import_file(path, profile)
            self.assertEqual(len(frame), 4)
            self.assertEqual(frame.columns[0], "Date")
            self.assertEqual(frame.attrs["header_row_count"], 0)

    def test_unset_sensor_field_uses_ports_when_available(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            source = path / "sample.81x"
            source.write_text(block("1", "2020-01-01", "10") + block("2", "2020-01-02", "20")
                              + block("1", "2020-01-03", "30"), encoding="utf-8")
            manager = ImportProfileManager(path / "ImportProfiles")
            profile = manager.get_profile("licor_81x")
            assert profile is not None
            profile.sensor_id_field = ""
            manager.save_profile("licor_81x", profile)
            with patch.object(viewer, "CONFIGS_DIR", path):
                data, frames = viewer.read_profiled_file(source)
                self.assertEqual(list(frames), ["1", "2"])
                self.assertEqual(list(data["CO2"]), ["10", "10", "20", "20", "30", "30"])
                source.write_text(block("1", "2020-01-01", "10").replace("Port#:\t1\n", ""), encoding="utf-8")
                data, frames = viewer.read_profiled_file(source)
                self.assertFalse(frames)
                self.assertEqual(len(data), 2)

    def test_sensor_selection_switches_data_and_graph_and_preserves_edits(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            source = path / "sample.81x"
            source.write_text(
                block("1", "2020-01-01", "10") + block("2", "2020-01-02", "20")
                + block("1", "2020-01-03", "30"), encoding="utf-8",
            )
            manager = ImportProfileManager(path / "ImportProfiles")
            profile = manager.get_profile("licor_81x")
            assert profile is not None
            frames = DataImporter(manager).import_sensor_file(source, profile)
            root = tk.Tk()
            root.withdraw()
            try:
                def no_definitions(app: viewer.CampbellViewer) -> None:
                    app.no_definition_set = True
                    app.definition_path = None

                with patch.object(viewer, "CONFIGS_DIR", path), \
                     patch.object(viewer, "load_color_rules", return_value={}), \
                     patch.object(viewer.CampbellViewer, "_configure_window"), \
                     patch.object(viewer.CampbellViewer, "_apply_window_icon"), \
                     patch.object(viewer.CampbellViewer, "_activate_window"), \
                     patch.object(viewer.CampbellViewer, "_restore_definition_choice", no_definitions):
                    app = viewer.CampbellViewer(root, frames["1"], source, "TEST", sensor_frames=frames)
                    self.assertEqual(app.sensor_id, "1")
                    self.assertEqual(len(app.data), 4)
                    axes = app.chart_axes[0][1][0]
                    co2 = next(line for line in axes.get_lines() if line.get_label() == "CO2")
                    self.assertEqual(list(co2.get_ydata()), [10, 10, 30, 30])
                    app.data.loc[0, "CO2"] = "11"
                    app.sensor_choice.set("2")
                    app._change_sensor()
                    self.assertEqual(len(app.data), 2)
                    axes = app.chart_axes[0][1][0]
                    co2 = next(line for line in axes.get_lines() if line.get_label() == "CO2")
                    self.assertEqual(list(co2.get_ydata()), [20, 20])
                    app.sensor_choice.set("1")
                    app._change_sensor()
                    self.assertEqual(app.data.loc[0, "CO2"], "11")
                    all_label = t("import_manager.all_sensors", default="All")
                    self.assertEqual(list(app.sensor_choice.cget("values")), [all_label, "1", "2"])
                    app.sensor_choice.current(0)
                    app._change_sensor()
                    self.assertIsNone(app.sensor_id)
                    self.assertEqual(list(app.data["CO2"]), ["11", "10", "20", "20", "30", "30"])
                    app.data.loc[2, "CO2"] = "21"
                    app.data.loc[4, "CO2"] = ""
                    app.sensor_choice.set("2")
                    app._change_sensor()
                    self.assertEqual(list(app.data["CO2"]), ["21", "20"])
                    app.sensor_choice.set("1")
                    app._change_sensor()
                    self.assertEqual(app.data.loc[4, "CO2"], "")
                    app.sensor_choice.current(0)
                    app._change_sensor()
                    axes = app.chart_axes[0][1][0]
                    co2 = next(line for line in axes.get_lines() if line.get_label() == "CO2")
                    self.assertEqual(list(co2.get_ydata())[:4], [11, 10, 21, 20])
                    invalid_chart = {
                        "name": "Old", "type": "line", "columns": ["LI-8100:", "CO2"],
                        "minimum": None, "maximum": None, "number_format": "0.0", "tab_color": "",
                    }
                    app.no_definition_set = False
                    app.definition_path = path / "old.chtdef"
                    with patch.object(viewer, "load_chart_config_file", return_value=[invalid_chart]), \
                         patch.object(app, "_compute_calc", side_effect=lambda: setattr(app, "chart_data", app.data)), \
                         patch.object(app, "_compute_pivots"):
                        app._populate_tabs()
                        self.assertEqual(len(app.chart_axes), 1)
                        self.assertTrue(any(line.get_label() == "CO2" for line in app.chart_axes[0][1][0].get_lines()))
                    app.no_definition_set = True
                    app.definition_path = None
                    with patch.object(viewer.filedialog, "asksaveasfilename", return_value=str(source)), \
                         patch.object(viewer.messagebox, "showerror") as error:
                        app._save_data()
                        error.assert_called_once()
                    self.assertTrue(source.read_text(encoding="utf-8").startswith("LI-8100:"))
                    with patch.object(viewer.filedialog, "askopenfilename", return_value=str(source)), \
                         patch.object(viewer, "set_last_dir"), \
                         patch.object(viewer, "read_sensor_file", return_value=frames) as read_sensors:
                        app._choose_another_file()
                        read_sensors.assert_called_once_with(source)
                        self.assertEqual(list(app.sensor_frames), ["1", "2"])
                    other = path / "OTHER.csv"
                    ordinary = pd.DataFrame({"Date": ["2020-01-01", "2020-01-02"], "Value": [1, 2]})
                    ordinary.attrs["header_row_count"] = 0
                    with patch.object(viewer.filedialog, "askopenfilename", return_value=str(other)), \
                         patch.object(viewer, "set_last_dir"), \
                         patch.object(viewer, "read_dat_file", return_value=ordinary):
                        app._choose_another_file()
                        self.assertFalse(app.sensor_frames)
                        self.assertEqual(app.sensor_bar.winfo_manager(), "")
                    app._clear_tabs()
            finally:
                root.destroy()


if __name__ == "__main__":
    unittest.main()
