# Import Manager UI: Column Selection with Listbox (Updated)

## Wat is er gewijzigd?

De **Column Mapping Dialog** is volledig herzien om te werken met een **Listbox-selector** in plaats van een Combobox/Entry-veld, precies zoals in de Chart Editor en Formula Editor.

## User Workflow

### Voordien (Entry-veld):
1. User: Klikt "Add Mapping"
2. Dialog: Textfield voor "Source column name"
3. User: Typt kolom-naam handmatig (error-gevoelig)

### Nu (Listbox met dubbelklik):
1. User: Klikt "Add Mapping"
2. Dialog: **Linkerkant:** Listbox met alle beschikbare kolommen
3. User: **Dubbelklikt** op kolom (bijv. "CO2(ppm)")
4. Dialog: 
   - Source Column: Automatisch ingevuld met geselecteerde kolom
   - Target Column: Automatisch ingesteld op dezelfde waarde (aanpasbaar)
   - Data Type: Dropdown (string/float/datetime/skip)
5. User: Klikt "Add" → Mapping opgeslagen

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
│ │ H2O(mmol)     │ DUBBELKLIK  │ │                  │ │ │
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

1. **Validatie**: 
   - Controleert of `self.loaded_file_columns` niet leeg is
   - Waarschuwing als geen bestand geladen

2. **Linkerkant (Listbox)**:
   - Toont alle beschikbare kolommen
   - `bind("<Double-1>")` → Dubbelklik vult Source Column in
   - `bind("<<ListboxSelect>>")` → Single-click ook vullen in

3. **Rechterkant (Config)**:
   - **Source Column**: Read-only display (via `state="readonly"`)
   - **Target Column**: Editable text field (default = source)
   - **Data Type**: Dropdown (string/float/datetime/skip)

4. **Button Actions**:
   - **Add**: Voegt mapping toe, slaat profiel op, sluit dialog
   - **Cancel**: Sluit dialog zonder wijzigingen

5. **Duplicate Prevention**:
   - Controleert of mapping al bestaat
   - Vraagt user of deze vervangen moet worden

### Key Features:

✅ **Listbox-selector** - Precies zoals Formula Editor/Chart Editor
✅ **Dubbelklik toevoegen** - Snelle selectie
✅ **Target column aanpasbaar** - Rename kolommen
✅ **Data type selector** - Dropdown voor conversie
✅ **Auto-save** - Mapping onmiddellijk opgeslagen
✅ **Duplicate handling** - Preventie van dubbele mappings
✅ **i18n support** - Nederlands + Engels

## i18n Updates

**Nieuwe labels toegevoegd:**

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
