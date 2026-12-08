# Import Manager UI Enhancement: Column Dropdown Feature

## Overview

The Import Manager UI was updated with a **column dropdown** feature that lets users:
1. Load a data file to preview columns
2. Choose from a dropdown of available columns
3. Assign source and target columns without typing them manually

## Changes

### 1. **import_manager_editor.py** - Column Preview & Dropdown

**New methods:**

#### `_load_file_columns()`
- Opens a file picker (`filedialog.askopenfilename`)
- Supports LI-8100 (.81x), CSV, DAT and TXT files
- Extracts column names from the file
- Shows the filename and column count in the UI

#### `_extract_columns_from_file(file_path, lines)`
- Parses the file using the current profile
- **LI-8100 format**: Looks for the header "Type\tEtime\tDate" (tab-separated)
- **Generic CSV**: Uses pandas.read_csv with profile settings
- Returns a list of column names

#### `_add_column_mapping()` (revised)
- Replaces `simpledialog.askstring()` with a custom Tkinter Toplevel dialog
- **Source column**:
  - Dropdown (ttk.Combobox) if columns are loaded
  - Fallback input field if no file is loaded
  - Values from `self.loaded_file_columns`
- **Target column**: Text field (optional, defaults to source column)
- **Data type**: Dropdown with options: string, float, datetime, skip

#### UI Enhancements:
- "Load File..." button in Columns tab
- Information label shows "Loaded: filename.81x (8 columns)"
- `self.loaded_file_columns` cache for dropdown values

### 2. **Language definition files** - i18n Support

**nl.langdef (Dutch labels):**
```
import_manager.load_file=Bestand laden...
import_manager.choose_file=Kies een bestand om kolommen uit in te laden
import_manager.no_columns=Geen kolommen gevonden in bestand
import_manager.enter_source=Voer bronkolomnaam in
import_manager.profile_name=Voer profielnaam in
filetype.data=Gegevensbestanden
filetype.all=Alle bestanden
```

**en.langdef (English labels):**
```
import_manager.load_file=Load File...
import_manager.choose_file=Choose a file to load columns from
import_manager.no_columns=No columns found in file
import_manager.enter_source=Enter source column name
import_manager.profile_name=Enter profile name
filetype.data=Data files
filetype.all=All files
```

### 3. **Bug Fixes**

- `_on_profile_selected()`: Replaced `load_profile()` → `get_profile()` to match the API
- `_refresh_profile_list()`: Updated to handle tuple unpacking (list_profiles() returns `list[tuple[str, ImportProfile]]`)

## Workflow

### User scenario: Configure an LI-8100 profile

1. **Open profile**
   - User clicks "Import Manager" in the toolbar
   - Selects the "licor_81x" profile from the list

2. **Load file**
   - Clicks "Load File..." in the Columns tab
   - Selects an .81x data file
   - Editor extracts columns: "Type", "Etime", "Date", "CO2(ppm)", etc.
   - UI shows: "Loaded: measurement.81x (8 columns)"

3. **Add column mapping**
   - Clicks "Add Mapping"
   - Dialog opens with:
     - **Source column**: Dropdown with loaded columns (pre-filled)
     - **Target column**: Text field (optional)
     - **Data Type**: Dropdown (string/float/datetime/skip)
   - User selects "CO2(ppm)" from the dropdown
   - User enters target: "CO2_ppm"
   - User selects data type: "float"
   - Clicks OK → Mapping saved

4. **Save profile**
   - Changes saved automatically to JSON
   - Profile ready for import

## Technical Details

### Column extraction logic

**LI-8100 format (tab-separated)**
```
"file": "measurement.81x"
Type	Etime	Date	Time	CO2(ppm)	H2O(mmol)	Area(cm2)	Flux(μmol)
Measurement	1	2024-01-01	12:00	400	15.5	50	5.2
```
→ Finds the header row starting with "Type" and containing "Etime" and "Date"
→ Splits on the delimiter ('\t')
→ Returns an array of columns

**CSV/Generic format**
→ Uses pandas.read_csv with profile settings:
- `sep` = profile.delimiter
- `skiprows` = profile.skip_rows
- `header` = profile.header_row

### Data persistence

Profiles are stored as JSON in `Configs/ImportProfiles/`:
```json
{
  "name": "LI-8100 (Licor)",
  "file_extensions": [".81x"],
  "delimiter": "\t",
  "column_mappings": [
    {
      "source_column": "CO2(ppm)",
      "target_column": "CO2_ppm",
      "data_type": "float"
    },
    {
      "source_column": "Date",
      "target_column": "date",
      "data_type": "datetime"
    }
  ]
}
```

## Testing

All components tested:
- [x] Column extraction from LI-8100 file
- [x] Column extraction from CSV file (generic)
- [x] Profile management (create, save, reload)
- [x] Column mapping storage and persistence
- [x] i18n labels (NL + EN)
- [x] Import path (no breaking changes)

## Backward Compatibility

- Existing profiles (campbell_toa5, licor_81x) unchanged
- API fully backward compatible
- Users can still type column names manually (if no file is loaded)

## Next steps (optional)

- File browser in Settings tab (to preview file layout)
- Validation: Check whether source columns actually exist in the profile
- Advanced: Column transformations (e.g. rename, unit conversion)
