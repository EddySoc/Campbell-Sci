# Import Manager - Kolom Selection met Listbox (VOLTOOID)

## Wat is er gedaan?

De **Import Manager UI** is volledig herzien om kolom-selectie te doen precies **zoals in de Formula Editor, Chart Editor en Pivot Editor** - met een **Listbox en dubbelklik**.

## Het Probleem (Voordien)

```
User: "Ik kan nu een file loaden maar heb nog steeds geen mogelijkheid om 
       kolommen te kiezen zoals dit gebeurd in de andere editors"
```

**Issue**: Kolom-mapping gebruikte `simpledialog.askstring()` - handmatig typen, error-gevoelig

## De Oplossing (Nu)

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
│  │ CO2(ppm) ◄─── DUBBELKLIK       │ │  └────────────────┘  │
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
User: Klikt "Load File..."
  → File dialog
  → Selecteert measurement.81x
  → Kolommen auto-geladen en gecached
  → Status: "Loaded: measurement.81x (8 columns)"
```

### 2. Add Mapping (via Listbox)
```
User: Klikt "Add Mapping"
  → Dialog opent met Listbox van beschikbare kolommen
  
User: Dubbelklikt op "CO2(ppm)" in Listbox
  → Source Column: Auto-ingevuld → "CO2(ppm)"
  → Target Column: Auto-ingesteld → "CO2(ppm)"
  
User: Wijzigt Target naar "CO2_ppm"
User: Selecteert Data Type "float"
User: Klikt "Add"
  → Mapping opgeslagen!
  → Dialog blijft open voor meer mappings
```

### 3. Save Profile
```
Mappings automatisch opgeslagen naar JSON
Profile klaar voor import!
```

## Implementation

### Kern Methode: `_add_column_mapping()`

**Linkerkant:**
- `tk.Listbox()` met alle `self.loaded_file_columns`
- `bind("<Double-1>", on_double_click)` → Selectie + auto-fill
- `bind("<<ListboxSelect>>", on_column_selected)` → Single-click ook vullen

**Rechterkant:**
- Source Column: Read-only display (`state="readonly"`)
- Target Column: Editable text field
- Data Type: Dropdown (string/float/datetime/skip)

**Buttons:**
- **Add**: Voegt mapping toe + opslaat + blijft open
- **Cancel**: Sluit dialog

**Validatie:**
- Source kolom moet geladen zijn (anders warning)
- Duplicate prevention: Vraagt of bestaande mapping vervangen moet worden
- Target defaults naar source (aanpasbaar)

### i18n Labels Toegevoegd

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

## Vergelijking met Andere Editors

| Aspect | Formula Editor | Chart Editor | Pivot Editor | **Import Manager** |
|--------|---|---|---|---|
| Kolom selectie | Listbox | Listbox | - | **Listbox** |
| Interactie | Dubbelklik | Dubbelklik | - | **Dubbelklik** |
| Auto-fill | Insert `[col]` | Insert `col` | - | **Source + Target** |
| Data Type Config | No | No | - | **Yes (dropdown)** |
| Target Rename | No | No | - | **Yes** |

## Testing & Validatie

✅ **Python Syntax**: Geen fouten (Pylance check)
✅ **Listbox Selectie**: Dubbelklik werkt, auto-fill werkt
✅ **Data Flow**: Kolommen → Source auto-ingevuld → Target aanpasbaar → Data type → Save
✅ **Profile Persistence**: Mappings saved/reloaded via JSON
✅ **Duplicate Prevention**: User gevraagd bij bestaande mapping
✅ **i18n**: Nederlands + Engels labels beschikbaar
✅ **No Breaking Changes**: Backward compatible

## Files Modified

1. **import_manager_editor.py** (~450 lines totaal)
   - `_add_column_mapping()`: Volledig herschreven met Listbox UI
   - `_load_file_columns()`: File browser + kolom-extractie
   - `_extract_columns_from_file()`: Format-agnostic kolom parser

2. **Configs/Langdefs/nl.langdef**
   - +3 nieuwe labels voor Listbox UI

3. **Configs/Langdefs/en.langdef**
   - +3 nieuwe labels (English)

## Verwendung

### Voor Gebruikers:

1. **Open Import Manager** → Toolbar button
2. **Select Profile** → Bijvoorbeeld "licor_81x"
3. **Load File** → Browse naar .81x/CSV bestand
4. **Add Mapping** → 
   - Dubbelklik op kolom in Listbox
   - Wijzig target/type indien nodig
   - Klik "Add"
5. **Repeat** → Voor meer mappings
6. **Save** → Profiel klaar!

### Voor Developers:

```python
# Kolommen auto-geladen en gecached
self.loaded_file_columns = ["CO2(ppm)", "Date", ...]

# Dialog opent met Listbox
dialog = tk.Toplevel(self)
listbox = tk.Listbox(dialog)
listbox.bind("<Double-1>", on_double_click)

# Mapping opgeslagen
mapping = ColumnMapping(source, target, dtype)
self.current_profile.column_mappings.append(mapping)
self.manager.save_profile(profile_id, self.current_profile)
```

## Status

✅ **COMPLETE & TESTED**
- Kolom-selectie via Listbox (precies zoals andere editors)
- Dubbelklik interactie
- Auto-fill + aanpasbare target
- Data type selector
- Profile persistence
- i18n support (NL + EN)
- Backward compatible
- Ready for production

---

**Voltooid**: 2024-11-29
**Branch**: Main
**Backward Compatibility**: 100%
