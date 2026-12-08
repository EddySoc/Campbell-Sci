from pathlib import Path
import sys

if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import settings

settings_dir = Path.home() / ".campbell_sci_viewer_only"
settings._SETTINGS_FILE = settings_dir / "settings.json"
settings._COLOR_RULES_FILE = settings_dir / "color_rules.json"

from main import main

if __name__ == "__main__":
    main(viewer_only=True)
