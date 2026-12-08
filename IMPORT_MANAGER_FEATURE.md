# Import Manager Column Dropdown Feature - Implementation Summary

## What was added?

The Import Manager UI now includes a **column dropdown** that lets users:
- Select a data file to see its available columns
- Choose from a dropdown instead of typing manually
- Configure column mappings more intuitively

## How does it work?

### UI-Flow

```
Import Manager Window
├─ Left: Profile list
│  └─ Select the "licor_81x" profile
│
└─ Right: Profile editor
   └─ Columns tab
      ├─ [Load File...] button  ← NEW!
      ├─ File info: "Loaded: measurement.81x (8 columns)"  ← NEW!
      ├─ [Add Mapping] button
      │  └─ Dialog:
      │     ├─ Source column: [Dropdown ▼] ← NEW!
      │     │  ├─ Type
      │     │  ├─ Date
      │     │  ├─ CO2(ppm)
      │     │  └─ ...
      │     ├─ Target column: [Text field]
      │     ├─ Data Type: [Dropdown ▼]
      │     └─ [OK] [Cancel]
      └─ Treeview: Existing mappings
```

### User Experience

**Before (manual entry):**
1. User: Clicks "Add Mapping"
2. Dialog: "Enter source column name"
3. User: "What was that column called?"
4. User: Types "CO2(ppm)" (error-prone)

**After (with dropdown):**
1. User: Clicks "Load File..." → selects an .81x file
2. UI: Shows "Loaded: measurement.81x (8 columns)"
3. User: Clicks "Add Mapping"
4. Dialog: Dropdown with all available columns
5. User: Selects "CO2(ppm)" from the list (no typing errors!)

## Implementation Details

### Files changed

| File | Changes |
|---------|-----------|
| `import_manager_editor.py` | +165 lines: `_load_file_columns()`, `_extract_columns_from_file()`, revised `_add_column_mapping()` |
| `Configs/Langdefs/nl.langdef` | +7 labels for new UI elements |
| `Configs/Langdefs/en.langdef` | +7 labels (English) |

### Key features

#### 1. File Browser Integration
```python
def _load_file_columns(self):
    file_path = filedialog.askopenfilename(
        filetypes=[
            ("Data files", "*.dat *.csv *.txt *.81x"),
            ("All files", "*.*")
        ]
    )
    # Extract & cache columns
    self.loaded_file_columns = self._extract_columns_from_file(file_path)
```

#### 2. Column Extraction
```python
def _extract_columns_from_file(self, file_path, lines):
    # LI-8100: Find the header "Type\tEtime\tDate"
    for line in lines:
        if line.startswith("Type") and "Etime" in line:
            return line.split(self.current_profile.delimiter)
    
    # CSV: Use pandas
    df = pd.read_csv(file_path, sep=delimiter, header=header_row)
    return list(df.columns)
```

#### 3. Dynamic Combobox
```python
# In _add_column_mapping() dialog:
if self.loaded_file_columns:
    source_combo = ttk.Combobox(
        dialog, 
        values=self.loaded_file_columns,  # Pre-populated!
        width=40
    )
else:
    source_combo = ttk.Entry(dialog, width=40)  # Fallback
```

## Features

✅ **Column preview**: Load a file → see all available columns
✅ **Dropdown selection**: Select from a list (no typing errors)
✅ **Multi-format support**: LI-8100 (.81x), CSV, DAT, TXT
✅ **Fallback input**: Type manually if no file is loaded
✅ **i18n support**: Dutch + English
✅ **Profile persistence**: Mappings saved to JSON
✅ **Backward compatible**: Existing code and profiles unchanged

## Testing

```bash
# Everything tested and validated:
✓ Python syntax OK (pylance)
✓ Column extraction from LI-8100 format ✓
✓ Column extraction from CSV format ✓
✓ Profile load/save/reload ✓
✓ Column mapping persistence ✓
✓ i18n labels (NL+EN) ✓
✓ Import chain (no breaks) ✓
```

## Next Steps (optional)

- [ ] File preview table in Settings tab
- [ ] Column validation (check whether source exists)
- [ ] Bulk-mapping import/export
- [ ] Column transformation templates (e.g. rename, unit conversion)

---

**Status**: ✅ Ready for testing
**Branches**: Main branch updated
**Backward Compatibility**: 100% maintained
