# Campbell Sci Viewer Only

De aparte Windows-app bevat de datasheet, grafieken, charteditor en
importprofiel-editor. De knop voor kolombeheer, de Calc- en Pivot-tabbladen
en de overige editors zijn niet beschikbaar. Grafieken gebruiken uitsluitend
kolommen uit de ingelezen data; berekende en pivotkolommen zijn niet beschikbaar.
Grafieken die zulke kolommen nodig hebben worden met een melding overgeslagen.

De screenshots hieronder tonen de bestaande interface van de volledige app;
sommige knoppen en tabbladen zijn in Viewer Only niet beschikbaar.

![Datasheet](../screenshots/Datasheet.png)

![Grafiek met zoom en navigatie](../screenshots/Graph%20Zoom%20pan.png)

![Chart Editor](../screenshots/Chart%20Editor.png)

## Downloaden en gebruiken

Download [Campbell Sci Viewer Only V1](https://github.com/EddySoc/Campbell-Sci/releases/tag/V1.0),
pak het ZIP-bestand uit en start `Campbell Sci Viewer Only.exe`. Python en de
volledige app zijn niet nodig. Zie de [Campbell Sci Suite V2](https://github.com/EddySoc/Campbell-Sci/releases/tag/V2)
voor de volledige versie.

Bij de eerste start worden de tijdens de build aanwezige bestanden uit
`src\Configs` (zonder `.bak`-bestanden) naar een `Configs`-map naast de exe
gekopieerd. Alleen `ChtDefs`, `Helpdefs`, `ImportProfiles`, `Langdefs` en
`Menudefs` worden meegenomen.

Bewaar de `Configs`-map bij updates; bestaande definities en importprofielen
worden niet overschreven. Help- en taalbestanden worden wel bijgewerkt.
De Help-knop gebruikt de eigen viewerhulp, ook als in de configuratiemap
nog helpbestanden van de volledige app staan.
Oude, niet meer gebruikte configuratiemappen worden bij een update niet
verwijderd. Chartdefinities en importprofielen kunnen ook vanuit de volledige
app worden gekopieerd. De viewer heeft eigen gebruikersinstellingen in
`%USERPROFILE%\.campbell_sci_viewer_only`.

## Bouwen vanuit broncode

Voer vanuit de projectmap met de bestaande Python- en PyInstaller-afhankelijkheden uit:

```powershell
python -m PyInstaller --noconfirm --distpath vieweronly\dist --workpath vieweronly\build vieweronly\ViewerOnly.spec
```

Controleer de configuratie voordat de exe wordt verspreid.

Voor ontwikkeling kan `python vieweronly\run_viewer.py` vanuit de projectmap worden
gestart. Deze broncodeversie gebruikt de configuratie in `src\Configs`; alleen
de gebouwde exe heeft een eigen `Configs`-map.
