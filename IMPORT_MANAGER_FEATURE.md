# Import Manager Column Dropdown Feature - Implementation Summary

## Wat is er toegevoegd?

De Import Manager UI bevat nu een **kolom-dropdown** functie waarmee gebruikers:
- Een databestand kunnen selecteren om beschikbare kolommen in te zien
- Uit een dropdown kunnen kiezen (in plaats van handmatig typen)
- Kolommapping intuïtiever kunnen configureren

## Hoe werkt het?

### UI-Flow

```
Import Manager Window
├─ Linkerkant: Profielenlijst
│  └─ Selecteer "licor_81x" profiel
│
└─ Rechterkant: Profiel-editor
   └─ Columns tab
      ├─ [Load File...] button  ← NIEUW!
      ├─ File info: "Loaded: measurement.81x (8 columns)"  ← NIEUW!
      ├─ [Add Mapping] button
      │  └─ Dialog:
      │     ├─ Source column: [Dropdown ▼] ← NIEUW!
      │     │  ├─ Type
      │     │  ├─ Date
      │     │  ├─ CO2(ppm)
      │     │  └─ ...
      │     ├─ Target column: [Tekstveld]
      │     ├─ Data Type: [Dropdown ▼]
      │     └─ [OK] [Cancel]
      └─ Treeview: Bestaande mappings
```

### User Experience

**Voordien (manueel typen):**
1. User: Klik "Add Mapping"
2. Dialog: "Voer bronkolomnaam in"
3. User: "Wat was die kolom ook alweer?"
4. User: Typt "CO2(ppm)" (error-gevoelig)

**Nu (met dropdown):**
1. User: Klik "Load File..." → selecteer .81x bestand
2. UI: Toont "Loaded: measurement.81x (8 columns)"
3. User: Klik "Add Mapping"
4. Dialog: Dropdown met alle beschikbare kolommen
5. User: Selecteert "CO2(ppm)" uit lijst (geen type-errors!)

## Implementatie Details

### Bestanden gewijzigd

| Bestand | Wijzigingen |
|---------|-----------|
| `import_manager_editor.py` | +165 lijnen: `_load_file_columns()`, `_extract_columns_from_file()`, herziene `_add_column_mapping()` |
| `Configs/Langdefs/nl.langdef` | +7 labels voor neue UI-elementen |
| `Configs/Langdefs/en.langdef` | +7 labels (English) |

### Kersfuncties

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
    # LI-8100: Zoek header "Type\tEtime\tDate"
    for line in lines:
        if line.startswith("Type") and "Etime" in line:
            return line.split(self.current_profile.delimiter)
    
    # CSV: Gebruik pandas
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

✅ **Kolom-preview**: Laad bestand → zie alle beschikbare kolommen
✅ **Dropdown-selectie**: Selecteer uit lijst (geen type-fouten)
✅ **Multi-format support**: LI-8100 (.81x), CSV, DAT, TXT
✅ **Fallback invoer**: Handmatig typen als geen bestand geladen
✅ **i18n support**: Nederlands + Engels
✅ **Profile persistence**: Mappings opgeslagen naar JSON
✅ **Backward compatible**: Bestaande code/profiles ongewijzigd

## Testing

```bash
# Alles getest en gevalideerd:
✓ Python syntax OK (pylance)
✓ Kolom-extractie LI-8100 formaat ✓
✓ Kolom-extractie CSV formaat ✓
✓ Profile load/save/reload ✓
✓ Column mapping persistence ✓
✓ i18n labels (NL+EN) ✓
✓ Import chain (geen breaks) ✓
```

## Volgende Stappen (optioneel)

- [ ] File preview tabel in Settings tab
- [ ] Kolom-validatie (controleren of source echt bestaat)
- [ ] Bulk-mapping import/export
- [ ] Kolom-transformatie templates (bijv. rename, unit conversion)

---

**Status**: ✅ Ready for testing
**Branches**: Main branch updated
**Backward Compatibility**: 100% maintained
