# Campbell Sci Viewer Only

This standalone Windows app includes the data table, charts, Chart Editor and
import profile editor. Column management, the Calc and Pivot tabs, and the
other editors are not available. Charts use only columns from the imported
data; calculated and pivot columns are not available. Charts requiring those
columns are skipped with a notification.

The screenshots below show the existing interface of the full application;
some buttons and tabs are not available in Viewer Only.

![Datasheet](../screenshots/Datasheet.png)

![Chart zoom and navigation](../screenshots/Graph%20Zoom%20pan.png)

![Chart Editor](../screenshots/Chart%20Editor.png)

## Download and use

Download [Campbell Sci Viewer Only v1.1](https://github.com/EddySoc/Campbell-Sci/releases/tag/viewer-v1.1),
extract the ZIP file, and run `Campbell Sci Viewer Only.exe`. Python and the
full application are not required. See [Campbell Sci Suite v2.1](https://github.com/EddySoc/Campbell-Sci/releases/tag/suite-v2.1)
for the full version.

On first start, files present in `src\Configs` at build time (excluding `.bak`
files) are copied to a `Configs` folder next to the executable. Only `ChtDefs`,
`Helpdefs`, `ImportProfiles`, `Langdefs` and `Menudefs` are included.

Keep the `Configs` folder when updating; existing definitions and import
profiles are not overwritten. Help and language files are updated. The Help
button uses the viewer's own help, even if the configuration folder still
contains help files from the full application.
Old, unused configuration folders are not removed during an update. Chart
definitions and import profiles can also be copied from the full application.
The viewer has its own user settings in
`%USERPROFILE%\.campbell_sci_viewer_only`.
The shared rows-per-page preference is stored in
`%USERPROFILE%\.campbell_sci_viewer\pagination.def`.

## Build from source

From the project directory, with the Python and PyInstaller dependencies
installed, run:

```powershell
python -m PyInstaller --noconfirm --distpath vieweronly\dist --workpath vieweronly\build vieweronly\ViewerOnly.spec
```

Check the configuration before distributing the executable.

For development, run `python vieweronly\run_viewer.py` from the project
directory. This source version uses the configuration in `src\Configs`; only
the built executable has its own `Configs` folder.
