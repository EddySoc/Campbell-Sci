# Import Manager UI Enhancement: Column Dropdown Feature

## Overzicht

De Import Manager UI is vernieuwd met een **kolom-dropdown** functie, waarmee gebruikers:
1. Een databestand kunnen laden om kolommen te preview
2. Uit een dropdown van beschikbare kolommen kunnen kiezen
3. Source- en target-kolommen kunnen toewijzen zonder handmatig te typen

## Wijzigingen

### 1. **import_manager_editor.py** - Kolom Preview & Dropdown

**Nieuwe methoden:**

#### `_load_file_columns()`
- Opent een bestandskeuzer (`filedialog.askopenfilename`)
- Ondersteunt LI-8100 (.81x), CSV, DAT, TXT bestanden
- Extraheert kolomnamen uit het bestand
- Toont bestandsnaam en kolomcount in UI-info

#### `_extract_columns_from_file(file_path, lines)`
- Parseert bestand op basis van hutig profiel
- **LI-8100 format**: Zoekt naar header "Type\tEtime\tDate" (tab-separated)
- **Generieke CSV**: Gebruikt pandas.read_csv met profiel-instellingen
- Retourneert lijst van kolomnamen

#### `_add_column_mapping()` (herzien)
- Vervangt `simpledialog.askstring()` met custom Tkinter Toplevel dialog
- **Bronkolom**: 
  - Dropdown (ttk.Combobox) als kolommen geladen zijn
  - Invoerveld als fallback (geen bestand geladen)
  - Waarden uit `self.loaded_file_columns`
- **Doelkolom**: Tekstveld (optioneel, default = bronkolom)
- **Datatype**: Dropdown met opties: string, float, datetime, skip

#### UI Enhancements:
- "Load File..." button in Columns tab
- Informatielabel toont "Loaded: filename.81x (8 columns)"
- `self.loaded_file_columns` cache voor dropdown-waarden

### 2. **Langdef-bestanden** - i18n Support

**nl.langdef (Nederlandse labels):**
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

- `_on_profile_selected()`: Vervangen `load_profile()` → `get_profile()` (match API)
- `_refresh_profile_list()`: Aangepast om tuple unpacking af te handelen (list_profiles() retourneert `list[tuple[str, ImportProfile]]`)

## Workflow

### Gebruiker-scenario: LI-8100 profiel configureren

1. **Profiel openen**
   - User klikt op "Import Manager" in toolbar
   - Selecteert "licor_81x" profiel uit lijst

2. **Bestand laden**
   - Klikt "Load File..." in Columns tab
   - Selecteert een .81x databestand
   - Editor extraheert kolomen: "Type", "Etime", "Date", "CO2(ppm)", etc.
   - UI toont: "Loaded: measurement.81x (8 columns)"

3. **Kolommapping toevoegen**
   - Klikt "Add Mapping"
   - Dialog opent met:
     - **Source column**: Dropdown met geladen kolomen (pre-filled)
     - **Target column**: Tekstveld (optioneel)
     - **Data Type**: Dropdown (string/float/datetime/skip)
   - User selecteert "CO2(ppm)" uit dropdown
   - User voert target in: "CO2_ppm"
   - User selecteert datatype: "float"
   - Klikt OK → Mapping opgeslagen

4. **Profile opslaan**
   - Wijzigingen automatisch opgeslagen naar JSON
   - Profiel gereed voor import

## Technische Details

### Kolom-extractie logica

**LI-8100 formaat (tab-separated)**
```
"file": "measurement.81x"
Type	Etime	Date	Time	CO2(ppm)	H2O(mmol)	Area(cm2)	Flux(μmol)
Measurement	1	2024-01-01	12:00	400	15.5	50	5.2
```
→ Zoekt naar header-rij die begint met "Type" en bevat "Etime" en "Date"
→ Split op delimiter ('\t')
→ Retourneert kolom-array

**CSV/Generiek formaat**
→ Gebrukt pandas.read_csv met profiel-instellingen:
- `sep` = profiel.delimiter
- `skiprows` = profiel.skip_rows
- `header` = profiel.header_row

### Data-persistentie

Profile worden opgeslagen als JSON in `Configs/ImportProfiles/`:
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

Alle componenten getest:
- [x] Kolom-extractie uit LI-8100 bestand
- [x] Kolom-extractie uit CSV bestand (generiek)
- [x] Profile-beheer (create, save, reload)
- [x] Column mapping opslag en persistentie
- [x] i18n labels (NL + EN)
- [x] Import-pad (geen breaking changes)

## Backward Compatibility

- Bestaande profielen (campbell_toa5, licor_81x) ongewijzigd
- API volledig backward compatible
- Gebruikers kunnen nog steeds handmatig kolomnamen typen (als no file loaded)

## Volgende stappen (optioneel)

- File browser in Settings tab (voor preview van bestandsindeling)
- Validatie: Controleren of source kolomen echt bestaan in profiel
- Advanced: Kolom-transformaties (bijv. rename, unit conversion)
