# Import Manager - Column Selection with Listbox (COMPLETE)

## What was done?

The **Import Manager UI** was redesigned to select columns **like the Formula
Editor, Chart Editor and Pivot Editor** - with a **Listbox and double-click**.

## The Problem (Before)

Users could load files, but could not select columns as in the other editors.

**Issue**: Column mapping used `simpledialog.askstring()` - manual typing was error-prone.

## The Solution (After)

### New Dialog Layout (800x400 pixels):

```
┌──────────────────────────────────────────────────────────────┐
│                   Add Column Mapping                         │
├─────────────────────────────────────┬──────────────────────┤
│                                     │                      │
│  AVAILABLE COLUMNS                  │  SOURCE COLUMN       │
│  (double-click to select)           │  ┌────────────────┐  │
│                                     │  │ [Read-only]    │  │
│  ┌────────────────────────────────┐ │  └────────────────┘  │
│  │ Type                           │ │                      │
│  │ Etime                          │ │  TARGET COLUMN       │
│  │ Date                           │ │  ┌────────────────┐  │
│  │ Time                           │ │  │ [Editable]     │  │
│  │ CO2(ppm) ◄─── DOUBLE-CLICK     │ │  └────────────────┘  │
│  │ H2O(mmol)     (Auto-fills)     │ │                      │
│  │ Area(cm2)                      │ │  DATA TYPE           │
│  │ Flux(μmol)                     │ │  ┌────────────────┐  │
│  │                                │ │  │ float ▼        │  │
│  │                                │ │  └────────────────┘  │
│  │                                │ │                      │
│  │                                │ │  [Add] [Cancel]      │
│  └────────────────────────────────┘ │                      │
│                                     │                      │
└─────────────────────────────────────┴──────────────────────┘
```

## Workflow

### 1. Load File
```
User: Clicks "Load File..."
  → File dialog
  → Selects measurement.81x
  → Columns loaded and cached automatically
  → Status: "Loaded: measurement.81x (8 columns)"
```

### 2. Add Mapping (via Listbox)
```
User: Clicks "Add Mapping"
  → Dialog opens with a Listbox of available columns
  
User: Double-clicks "CO2(ppm)" in the Listbox
  → Source Column: Filled automatically → "CO2(ppm)"
  → Target Column: Set automatically → "CO2(ppm)"
  
User: Changes Target to "CO2_ppm"
User: Selects Data Type "float"
User: Clicks "Add"
  → Mapping saved!
  → Dialog remains open for more mappings
```

### 3. Save Profile
```
Mappings saved automatically to JSON
Profile ready for import!
```

## Implementation

### Core Method: `_add_column_mapping()`

**Left side:**
- `tk.Listbox()` with all `self.loaded_file_columns`
- `bind("<Double-1>", on_double_click)` → Selection + auto-fill
- `bind("<<ListboxSelect>>", on_column_selected)` → Single-click also fills fields

**Right side:**
- Source Column: Read-only display (`state="readonly"`)
- Target Column: Editable text field
- Data Type: Dropdown (string/float/datetime/skip)

**Buttons:**
- **Add**: Adds and saves mapping; dialog remains open
- **Cancel**: Closes dialog

**Validation:**
- Source column must be loaded (otherwise a warning is shown)
- Duplicate prevention: Asks whether to replace an existing mapping
- Target defaults to source (editable)

### i18n Labels Added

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

## Comparison with Other Editors

| Aspect | Formula Editor | Chart Editor | Pivot Editor | **Import Manager** |
|--------|---|---|---|---|
| Column selection | Listbox | Listbox | - | **Listbox** |
| Interaction | Double-click | Double-click | - | **Double-click** |
| Auto-fill | Insert `[col]` | Insert `col` | - | **Source + Target** |
| Data Type Config | No | No | - | **Yes (dropdown)** |
| Target Rename | No | No | - | **Yes** |

## Testing & Validation

✅ **Python Syntax**: No errors (Pylance check)
✅ **Listbox Selection**: Double-click and auto-fill work
✅ **Data Flow**: Columns → Source auto-filled → Target editable → Data type → Save
✅ **Profile Persistence**: Mappings saved/reloaded via JSON
✅ **Duplicate Prevention**: User is prompted for an existing mapping
✅ **i18n**: Dutch + English labels available
✅ **No Breaking Changes**: Backward compatible

## Files Modified

1. **import_manager_editor.py** (~450 lines total)
   - `_add_column_mapping()`: Fully rewritten with Listbox UI
   - `_load_file_columns()`: File browser + column extraction
   - `_extract_columns_from_file()`: Format-agnostic column parser

2. **Configs/Langdefs/nl.langdef**
   - +3 new labels for Listbox UI

3. **Configs/Langdefs/en.langdef**
   - +3 new labels (English)

## Usage

### For Users:

1. **Open Import Manager** → Toolbar button
2. **Select Profile** → For example, "licor_81x"
3. **Load File** → Browse to an .81x/CSV file
4. **Add Mapping** → 
   - Double-click a column in the Listbox
   - Change the target/type if needed
   - Click "Add"
5. **Repeat** → For more mappings
6. **Save** → Profile ready!

### For Developers:

```python
# Columns automatically loaded and cached
self.loaded_file_columns = ["CO2(ppm)", "Date", ...]

# Dialog opens with Listbox
dialog = tk.Toplevel(self)
listbox = tk.Listbox(dialog)
listbox.bind("<Double-1>", on_double_click)

# Mapping saved
mapping = ColumnMapping(source, target, dtype)
self.current_profile.column_mappings.append(mapping)
self.manager.save_profile(profile_id, self.current_profile)
```

## Status

✅ **COMPLETE & TESTED**
- Column selection via Listbox (like other editors)
- Double-click interaction
- Auto-fill + editable target
- Data type selector
- Profile persistence
- i18n support (NL + EN)
- Backward compatible
- Ready for production

---

**Completed**: 2024-11-29
**Branch**: Main
**Backward Compatibility**: 100%
