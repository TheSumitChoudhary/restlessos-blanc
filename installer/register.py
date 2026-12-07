"""Register the local build with the Linux applications menu and project page."""
import argparse
import os
from pathlib import Path
import subprocess

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("bundle", type=Path)
bundle = parser.parse_args().bundle.resolve(strict=True)
if not os.access(bundle, os.X_OK):
    raise SystemExit("The installer bundle must be executable.")
data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
app_id = "app.restlessos.BlancInstaller"
folder = data / "applications"
folder.mkdir(parents=True, exist_ok=True)
icon = data / "icons/hicolor/scalable/apps" / (app_id + ".svg")
icon.parent.mkdir(parents=True, exist_ok=True)
icon.write_bytes((root / "assets/installer-icon.svg").read_bytes())
# Desktop Exec arguments are parsed directly by the desktop, without a shell.
path = str(bundle).replace("%", "%%")
for ch in ('\\', '"', '`', '$'):
    path = path.replace(ch, '\\' + ch)
path = path.replace('\\', '\\\\')
entry = folder / (app_id + ".desktop")
entry.write_text(f"""[Desktop Entry]
Type=Application
Name=RestlessOS Installer
Comment=Install RestlessOS or check your Motorola Razr Fold
Exec="{path}" %u
Icon={app_id}
Terminal=false
Categories=Utility;
MimeType=x-scheme-handler/restlessos-installer;
StartupNotify=true
""")
subprocess.run(["update-desktop-database", str(folder)], check=True)
subprocess.run(["xdg-mime", "default", entry.name, "x-scheme-handler/restlessos-installer"], check=True)
print("Registered RestlessOS Installer in Applications.")
