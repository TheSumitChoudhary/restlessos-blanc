"""Build the redistributable Linux launcher from the project's source and metadata."""
import sys
import zipfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
out = Path(sys.argv[1])
files = {
    "__main__.py": "installer/launcher.py",
    "engine.py": "installer/engine.py",
    "public_payload.py": "installer/public_payload.py",
    "build.py": "build.py",
    "check_phone.py": "check_phone.py",
    "baseline/release.json": "baseline/release.json",
    "baseline/upstream-inventory.tsv.gz": "baseline/upstream-inventory.tsv.gz",
}
out.parent.mkdir(parents=True, exist_ok=True)
with out.open("xb") as stream:
    stream.write(b"#!/usr/bin/env python3\n")
    with zipfile.ZipFile(stream, "w") as app:
        for name, source in files.items():
            entry = zipfile.ZipInfo(name, date_time=(2026, 12, 6, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            app.writestr(entry, (root / source).read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
out.chmod(0o755)
