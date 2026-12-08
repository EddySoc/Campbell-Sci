# Import Manager UI: Column Selection with Listbox (Updated)

## What changed?

The **Column Mapping Dialog** was redesigned to use a **Listbox selector**
instead of a Combobox/Entry field, like the Chart Editor and Formula Editor.

## User Workflow

### Before (Entry field):
1. User: Clicks "Add Mapping"
2. Dialog: Text field for "Source column name"
3. User: Types the column name manually (error-prone)

### After (Listbox with double-click):
1. User: Clicks "Add Mapping"
2. Dialog: **Left side:** Listbox with all available columns
3. User: **Double-clicks** a column (e.g. "CO2(ppm)")
4. Dialog: 
   - Source Column: Automatically filled with the selected column
   - Target Column: Automatically set to the same value (editable)
   - Data Type: Dropdown (string/float/datetime/skip)
5. User: Clicks "Add" → Mapping saved

## Implementation Details

### Dialog Layout (800x400):

```
┌─────────────────────────────────────────────────────────┐
│                 Add Column Mapping                      │
├────────────────────────────┬──────────────────────────┤
│ Available Columns          │ Column Mapping Config    │
│ (double-click to select)   │                          │
│                            │ Source Column:           │
│ ┌──────────────────────┐   │ ┌──────────────────────┐ │
│ │ Type                 │   │ │ [Read-only display]  │ │
│ │ Etime                │   │ │                      │ │
│ │ Date                 │   │ │ Target Column:       │ │
│ │ Time                 │   │ │ ┌──────────────────┐ │ │
│ │ CO2(ppm) ◄────┐      │   │ │ │ [Editable input] │ │ │
│ │ H2O(mmol)     │ DOUBLE-CLICK │ │                  │ │ │
│ │ Area(cm2)     │      │   │ │ └──────────────────┘ │ │
│ │               │      │   │ │                      │ │
│ └──────────────────────┘   │ │ Data Type:           │ │
│                            │ │ ┌──────────────────┐ │ │
│                            │ │ │ float ▼          │ │ │
│                            │ │ └──────────────────┘ │ │
│                            │                        │ │
│                            │ ┌──────┐ ┌───────────┐ │ │
│                            │ │ Add  │ │ Cancel    │ │ │
│                            │ └──────┘ └───────────┘ │ │
│                            └──────────────────────────┘ │
└─────────────────────────────────────────────────────────┘
```

### Code Changes in `_add_column_mapping()`:

1. **Validation**:
   - Checks that `self.loaded_file_columns` is not empty
   - Warns if no file is loaded

2. **Left side (Listbox)**:
   - Shows all available columns
   - `bind("<Double-1>")` → Double-click fills Source Column
   - `bind("<<ListboxSelect>>")` → Single-click also fills it in

3. **Right side (Config)**:
   - **Source Column**: Read-only display (via `state="readonly"`)
   - **Target Column**: Editable text field (default = source)
   - **Data Type**: Dropdown (string/float/datetime/skip)

4. **Button Actions**:
   - **Add**: Adds the mapping, saves the profile, closes the dialog
   - **Cancel**: Closes the dialog without changes

5. **Duplicate Prevention**:
   - Checks whether the mapping already exists
   - Asks the user whether to replace it

### Key Features:

✅ **Listbox selector** - Like Formula Editor/Chart Editor
✅ **Double-click to add** - Quick selection
✅ **Editable target column** - Rename columns
✅ **Data type selector** - Dropdown for conversion
✅ **Auto-save** - Mapping saved immediately
✅ **Duplicate handling** - Prevents duplicate mappings
✅ **i18n support** - Dutch + English

## i18n Updates

**New labels added:**

```
nl.langdef:
  import_manager.available_columns=Beschikbare kolommen (dubbelklik om te selecteren)
  import_manager.mapping_config=Kolommapping configuratie
  action.add=Toevoegen

en.langdef:
  import_manager.available_columns=Available Columns (double-click to select)
  import_manager.mapping_config=Column Mapping Configuration
  action.add=Add
```

## Testing

✅ Python syntax check (Pylance)
✅ Column mapping dialog logic verified
✅ Listbox selection & double-click handler works
✅ Profile persistence (JSON) verified
✅ Duplicate mapping prevention tested
✅ i18n labels loaded correctly

## Comparison with Other Editors

| Feature | Formula Editor | Pivot Editor | Chart Editor | Import Manager |
|---------|---|---|---|---|
| Column list | Listbox | - | - | **Listbox** |
| Double-click | Insert `[column]` | - | - | **Select & auto-fill** |
| Column preview | Yes | Yes | Yes | **Yes (after Load File)** |
| Target rename | No | - | - | **Yes** |
| Data type | No | - | - | **Yes** |

---

**Status**: ✅ Ready for testing
**Branches**: Main branch updated
**Backward Compatibility**: 100% maintained
