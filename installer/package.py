"""Package the device-specific offline installer using local, verified image inputs."""
import argparse
import json
import os
from pathlib import Path
import tempfile
import zipfile

from engine import BOOT_FILES, sha256

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
for name in ("system", "boot", "vbmeta", "vbmeta-system", "platform-tools", "output"):
    parser.add_argument("--" + name, type=Path, required=True)
args = parser.parse_args()
release = json.loads((ROOT / "baseline/release.json").read_text())
images = {"system.img": args.system, "boot.img": args.boot, "vbmeta-disabled.img": args.vbmeta,
          "vbmeta_system.img": args.vbmeta_system}
for name, expected in {"system.img": release["image_sha256"], **BOOT_FILES}.items():
    if sha256(images[name]) != expected:
        raise SystemExit("Wrong image: " + name)
args.output.parent.mkdir(parents=True, exist_ok=True)
with tempfile.NamedTemporaryFile(dir=args.output.parent, delete=False) as handle:
    handle.write(b"#!/usr/bin/env python3\n")
    temp = Path(handle.name)
try:
    with zipfile.ZipFile(temp, "a", compression=zipfile.ZIP_DEFLATED, compresslevel=3) as app:
        app.write(ROOT / "installer/launcher.py", "__main__.py")
        app.write(ROOT / "installer/engine.py", "engine.py")
        for name in ["baseline/release.json", "check_phone.py"]:
            app.write(ROOT / name, name)
        for name in ("adb", "fastboot", "lib64/libc++.so", "mke2fs", "mke2fs.conf",
                     "make_f2fs", "make_f2fs_casefold", "NOTICE.txt", "source.properties"):
            app.write(args.platform_tools / name, "tools/" + name)
        for name, path in images.items():
            app.write(path, "images/" + name, compress_type=zipfile.ZIP_STORED if name == "system.img" else zipfile.ZIP_DEFLATED)
    temp.chmod(0o755)
    os.link(temp, args.output)
finally:
    temp.unlink(missing_ok=True)
print(args.output)
