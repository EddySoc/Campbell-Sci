from __future__ import annotations

import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from tkinter import ttk
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from import_manager_editor import ImportManagerEditor
from import_profiles import ColumnMapping, ImportProfile, ImportProfileManager
from i18n import t
import viewer
import main


TOA5_SAMPLE = (
    '"TOA5","Station A","CR1000","123","OS","program","42","Table"\n'
    '"TIMESTAMP","OtherTime","Value"\n'
    '"TS","TS","m"\n'
    '"","","Avg"\n'
    '"2025-01-01","2025-01-02","10"\n'
)


class ImportProfileTests(unittest.TestCase):
    def test_failed_first_open_can_configure_profiles_and_retry(self) -> None:
        source = Path("test.dat")
        expected = (Mock(), {})
        root = Mock()
        editor = Mock()
        with patch.object(viewer, "read_profiled_file", side_effect=[ValueError("bad format"), expected]) as read, \
             patch.object(main.tk, "Tk", return_value=root), \
             patch.object(main.messagebox, "askyesno", return_value=True) as question, \
             patch("import_manager_editor.ImportManagerEditor", return_value=editor) as open_editor:
            self.assertEqual(main.read_with_profile_setup(source), expected)
        self.assertEqual(read.call_count, 2)
        self.assertIn("bad format", question.call_args.args[1])
        open_editor.assert_called_once_with(root, main.CONFIGS_DIR / "ImportProfiles")
        root.wait_window.assert_called_once_with(editor)
        root.destroy.assert_called_once()

    def test_deleted_default_stays_deleted_and_custom_dat_is_used(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            profiles = path / "ImportProfiles"
            manager = ImportProfileManager(profiles)
            manager.delete_profile("campbell_toa5")
            source = path / "example.dat"
            source.write_text("metadata\nValue;Date\n1;2025-01-01\n", encoding="utf-8")
            with patch.object(viewer, "CONFIGS_DIR", path):
                with self.assertRaises(ValueError):
                    viewer.read_profiled_file(source)
            custom = ImportProfile(name="Other datalogger", file_extensions=["DAT"],
                                   delimiter=";", skip_rows=1, timestamp_column="Date")
            manager.save_profile("other", custom)
            # A packaged installation may copy the bundled file back on startup.
            (profiles / "campbell_toa5.importdef").write_text(
                '{"name":"Campbell TOA5","file_extensions":[".dat"]}', encoding="utf-8"
            )
            reloaded = ImportProfileManager(profiles)
            self.assertIsNone(reloaded.get_profile("campbell_toa5"))
            self.assertEqual(reloaded.get_profile_for_file(path / "example.dat"), custom)
            with patch.object(viewer, "CONFIGS_DIR", path):
                data, sensors = viewer.read_profiled_file(source)
            self.assertEqual(list(data.columns), ["Date", "Value"])
            self.assertEqual(data.iloc[0]["Value"], 1)
            self.assertEqual(sensors, {})
            source.write_text('"TOA5","metadata"\nValue;Date\n2;2025-01-02\n', encoding="utf-8")
            with patch.object(viewer, "CONFIGS_DIR", path):
                data, _ = viewer.read_profiled_file(source)
            self.assertEqual(data.iloc[0]["Value"], 2)
            self.assertEqual(data.attrs["header_row_count"], 0)
            self.assertIn("Campbell TOA5", reloaded.restore_defaults())
            self.assertIsNone(reloaded.get_profile("campbell_toa5"))
            reloaded.delete_profile("other")
            self.assertEqual(reloaded.restore_defaults(), [])
            restored = ImportProfileManager(profiles).get_profile_for_file(source)
            assert restored is not None
            self.assertEqual(restored.name, "Campbell TOA5")

    def test_extension_conflicts_are_rejected_and_legacy_duplicates_reported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            manager = ImportProfileManager(path)
            profile = ImportProfile(name="Duplicate", file_extensions=["DAT"])
            with self.assertRaisesRegex(ValueError, r"\.dat"):
                manager.save_profile("duplicate", profile)
            self.assertIsNone(manager.get_profile("duplicate"))
            default = manager.get_profile("campbell_toa5")
            assert default is not None
            manager.save_profile("campbell_toa5", default)
            (path / "duplicate.importdef").write_text(
                '{"name":"Duplicate","file_extensions":[".DAT"]}', encoding="utf-8"
            )
            reloaded = ImportProfileManager(path)
            with self.assertRaisesRegex(ValueError, r"\.dat"):
                reloaded.get_profile_for_file(path / "sample.dat")

    def test_editor_can_delete_and_restore_defaults_and_reject_duplicate_extensions(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            root = tk.Tk()
            root.withdraw()
            try:
                editor = ImportManagerEditor(root, path)
                ids = [profile_id for profile_id, _ in editor.manager.list_profiles()]
                editor.profile_listbox.selection_set(ids.index("campbell_toa5"))
                editor._on_profile_selected()
                self.assertEqual(str(editor.delete_button.cget("state")), "normal")
                with patch("import_manager_editor.messagebox.askyesno", return_value=True):
                    editor._delete_profile()
                self.assertIsNone(ImportProfileManager(path).get_profile("campbell_toa5"))
                editor.manager.save_profile("custom", ImportProfile(name="Custom", file_extensions=[".dat"]))
                editor._refresh_profile_list()
                with patch("import_manager_editor.messagebox.showwarning") as warning:
                    editor._restore_defaults()
                warning.assert_called_once()
                ids = [profile_id for profile_id, _ in editor.manager.list_profiles()]
                editor.profile_listbox.selection_set(ids.index("licor_81x"))
                editor._on_profile_selected()
                with patch("import_manager_editor.messagebox.showerror") as error:
                    editor.extensions_var.set(".DAT")
                error.assert_called_once()
                self.assertEqual(editor.current_profile.file_extensions, [".81x"])
                self.assertEqual(editor.extensions_var.get(), ".81x")
                editor.manager.delete_profile("custom")
                with patch("import_manager_editor.messagebox.showinfo") as info:
                    editor._restore_defaults()
                info.assert_called_once()
                self.assertIsNotNone(ImportProfileManager(path).get_profile("campbell_toa5"))
            finally:
                root.destroy()

    def test_duplicated_profile_does_not_claim_existing_extension(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            root = tk.Tk()
            root.withdraw()
            try:
                editor = ImportManagerEditor(root, path)
                ids = [profile_id for profile_id, _ in editor.manager.list_profiles()]
                editor.profile_listbox.selection_set(ids.index("campbell_toa5"))
                editor._on_profile_selected()
                with patch("import_manager_editor.simpledialog.askstring", return_value="Test"), \
                     patch("import_manager_editor.messagebox.showinfo"):
                    editor._duplicate_profile()
                duplicate = ImportProfileManager(path).get_profile("test")
                assert duplicate is not None
                self.assertEqual(duplicate.file_extensions, [])
                self.assertEqual(duplicate.timestamp_column, "TIMESTAMP")
            finally:
                root.destroy()

    def test_toa5_timestamp_is_selectable_without_sensor_id(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            source = path / "sample.dat"
            source.write_text(TOA5_SAMPLE, encoding="utf-8")
            profiles = path / "ImportProfiles"
            manager = ImportProfileManager(profiles)
            profile = manager.get_profile("campbell_toa5")
            assert profile is not None
            profile.timestamp_column = "OtherTime"
            profile.sensor_id_field = "Logger serial number"
            manager.save_profile("campbell_toa5", profile)
            with patch.object(viewer, "CONFIGS_DIR", path):
                data, sensors = viewer.read_profiled_file(source)
                profile.timestamp_column = "Missing"
                manager.save_profile("campbell_toa5", profile)
                with self.assertRaisesRegex(ValueError, "Missing"):
                    viewer.read_profiled_file(source)
                profile.timestamp_column = "OtherTime"
                manager.save_profile("campbell_toa5", profile)
            self.assertEqual(sensors, {})
            self.assertEqual(data.columns[0], "OtherTime")
            self.assertEqual(data.attrs["header_row_count"], 2)
            self.assertEqual(data.iloc[2]["Value"], "10")
            saved = path / "saved.dat"
            saved.write_text(TOA5_SAMPLE.splitlines()[0] + "\n" + data.to_csv(index=False), encoding="utf-8")
            reopened = viewer.read_dat_file(saved)
            self.assertEqual(reopened.columns[0], "OtherTime")
            self.assertEqual(reopened.attrs["header_row_count"], 2)
            self.assertEqual(viewer._read_preamble_lines(saved), [TOA5_SAMPLE.splitlines()[0]])
            root = tk.Tk()
            root.withdraw()
            try:
                editor = ImportManagerEditor(root, profiles, source_file=source)
                ids = [profile_id for profile_id, _ in editor.manager.list_profiles()]
                self.assertEqual(editor.profile_listbox.curselection(), (ids.index("campbell_toa5"),))
                self.assertEqual(len(editor.notebook.tabs()), 1)
                self.assertIn("OtherTime", editor.timestamp_column_combo.cget("values"))
                self.assertEqual(editor.metadata_fields, [])
                self.assertEqual(editor.sensor_field_combo.winfo_manager(), "")
            finally:
                root.destroy()

    def test_generic_profile_applies_selected_timestamp(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            source = path / "sample.xyz"
            source.write_text("ignore\nValue;Date\n1;2025-01-01\n", encoding="utf-8")
            manager = ImportProfileManager(path / "ImportProfiles")
            manager.save_profile("custom", ImportProfile(name="Custom", file_extensions=[".xyz"],
                                 delimiter=";", skip_rows=1, timestamp_column="Date"))
            with patch.object(viewer, "CONFIGS_DIR", path):
                data, sensors = viewer.read_profiled_file(source)
            self.assertEqual(data.columns[0], "Date")
            self.assertEqual(data.iloc[0]["Value"], 1)
            self.assertEqual(sensors, {})

    def test_csv_profile_selects_timestamp_without_sensor_id(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            source = path / "sample.csv"
            source.write_text("Value;First;Second\n1;2025-01-01;2025-02-01\n2;2025-01-02;2025-02-02\n", encoding="utf-8")
            root = tk.Tk()
            root.withdraw()
            try:
                editor = ImportManagerEditor(root, path / "ImportProfiles", source_file=source)
                self.assertEqual(editor.current_profile_id, "generic_csv")
                columns = editor.timestamp_column_combo.cget("values")
                self.assertIn("Second", columns)
                self.assertEqual(editor.sensor_field_combo.winfo_manager(), "")
                root.update()
                editor.timestamp_column_combo.current(columns.index("Second"))
                editor.timestamp_column_combo.event_generate("<<ComboboxSelected>>")
                root.update()
                with patch.object(viewer, "CONFIGS_DIR", path):
                    data, sensors = viewer.read_profiled_file(source)
                self.assertEqual(data.columns[0], "Second")
                self.assertEqual(sensors, {})
                self.assertEqual(data.attrs["generic_csv"], ";")
            finally:
                root.destroy()

    def test_generic_file_without_metadata_opens_with_sensor_field_configured(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            source = path / "sample.dat"
            source.write_text("Date,Value\n2025-01-01,1\n", encoding="utf-8")
            manager = ImportProfileManager(path / "ImportProfiles")
            profile = manager.get_profile("campbell_toa5")
            assert profile is not None
            profile.sensor_id_field = "Station name"
            manager.save_profile("campbell_toa5", profile)
            with patch.object(viewer, "CONFIGS_DIR", path):
                data, sensors = viewer.read_profiled_file(source)
            self.assertEqual(list(data.columns), ["Date", "Value"])
            self.assertEqual(sensors, {})

    def test_default_profile_changes_survive_manager_restart(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            manager = ImportProfileManager(path)
            profile = manager.get_profile("licor_81x")
            self.assertIsNotNone(profile)
            assert profile is not None
            profile.timestamp_column = "Custom Date"
            profile.column_mappings.append(ColumnMapping("Flux", "flux", "float"))
            manager.save_profile("licor_81x", profile)

            reloaded = ImportProfileManager(path).get_profile("licor_81x")
            self.assertEqual(reloaded, profile)

    def test_select_switch_and_reopen_preserve_profile_settings(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            manager = ImportProfileManager(path)
            profile = ImportProfile(
                name="Custom",
                file_extensions=[".custom"],
                delimiter=";",
                skip_rows=2,
                header_row=3,
                timestamp_column="Date",
                metadata_prefix="Meta",
                column_mappings=[ColumnMapping("Flux", "flux", "float")],
            )
            manager.save_profile("custom", profile)
            root = tk.Tk()
            root.withdraw()
            try:
                on_changed = Mock()
                editor = ImportManagerEditor(root, path, on_changed=on_changed)
                ids = [profile_id for profile_id, _ in editor.manager.list_profiles()]
                editor.profile_listbox.selection_set(ids.index("custom"))
                editor._on_profile_selected()
                self.assertEqual(editor.manager.get_profile("custom"), profile)
                on_changed.assert_not_called()
                editor.name_var.set("Updated")
                on_changed.assert_called_once()
                editor.profile_listbox.selection_clear(0, tk.END)
                editor.profile_listbox.selection_set(ids.index("campbell_toa5"))
                editor._on_profile_selected()
                on_changed.assert_called_once()
                close_frame = next(
                    child for child in editor.winfo_children()[0].winfo_children()
                    if any(
                        isinstance(button, ttk.Button) and button.cget("text") == t("action.close", default="Close")
                        for button in child.winfo_children()
                    )
                )
                close_button = next(button for button in close_frame.winfo_children() if isinstance(button, ttk.Button))
                close_button.invoke()

                profile.name = "Updated"
                reloaded = ImportProfileManager(path).get_profile("custom")
                self.assertEqual(reloaded, profile)
                reopened = ImportManagerEditor(root, path)
                reopened.profile_listbox.selection_set(ids.index("custom"))
                reopened._on_profile_selected()
                self.assertEqual(reopened.current_profile, profile)
            finally:
                root.destroy()


if __name__ == "__main__":
    unittest.main()
