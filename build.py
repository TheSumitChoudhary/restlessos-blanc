"""Rebuild the pinned Razr Fold RestlessOS system image on Linux."""

import argparse
import base64
import gzip
import hashlib
import json
import os
import stat
import struct
import subprocess
import tarfile
import tempfile
import uuid
from pathlib import Path, PurePosixPath


BASELINE = Path(__file__).resolve().parent / "baseline"
RELEASE = json.loads((BASELINE / "release.json").read_text())


def verify_digest(path, expected):
    with path.open("rb") as source:
        actual = hashlib.file_digest(source, "sha256").hexdigest()
    if actual != expected:
        raise SystemExit(f"SHA-256 mismatch for {path.name}\nExpected {expected}\nFound    {actual}")


def write_archive(archive_path, tree, factory):
    original = set()
    with tarfile.open(archive_path, "w", format=tarfile.PAX_FORMAT) as archive:
        # The pinned image's inode inventory preserves Android metadata that
        # an unprivileged host filesystem cannot represent after extraction.
        with gzip.open(BASELINE / "upstream-inventory.tsv.gz", "rt") as inventory:
            for line in inventory:
                path, mode, uid, gid, mtime, nanos, _, _, _, *attrs = line.rstrip("\n").split("\t")
                original.add(PurePosixPath(path))
                entry = tarfile.TarInfo(path.lstrip("/") or ".")
                source = tree / entry.name
                mode = int(mode)
                entry.mode = stat.S_IMODE(mode)
                entry.uid, entry.gid, entry.mtime = int(uid), int(gid), int(mtime)
                if int(nanos):
                    raise ValueError(f"Unsupported fractional timestamp at {path}")
                for attr in attrs:
                    key, value = attr.split("=", 1)
                    entry.pax_headers["LIBARCHIVE.xattr." + key] = base64.b64encode(bytes.fromhex(value)).decode()
                if stat.S_ISREG(mode):
                    entry.size = source.stat().st_size
                    with source.open("rb") as data:
                        archive.addfile(entry, data)
                elif stat.S_ISLNK(mode):
                    entry.type = tarfile.SYMTYPE
                    entry.linkname = os.readlink(source)
                    archive.addfile(entry)
                elif stat.S_ISDIR(mode):
                    entry.type = tarfile.DIRTYPE
                    archive.addfile(entry)
                else:
                    raise ValueError(f"Unsupported inode at {path}")

        files = {PurePosixPath(p) for p in RELEASE["factory_files"]}
        if original & files:
            raise ValueError("Factory overlay collides with an upstream file")
        directories = {parent for path in files for parent in path.parents} - original
        for path in sorted(files | directories, key=lambda p: (len(p.parts), str(p))):
            entry = tarfile.TarInfo(str(path).lstrip("/"))
            entry.mtime = 1230768000
            entry.pax_headers["SCHILY.xattr.security.selinux"] = "u:object_r:system_file:s0\0"
            if path in directories:
                entry.type, entry.mode = tarfile.DIRTYPE, 0o755
                archive.addfile(entry)
            else:
                entry.mode = 0o644
                source = factory / path.name
                entry.size = source.stat().st_size
                with source.open("rb") as data:
                    archive.addfile(entry, data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True, help="decompressed upstream EROFS image")
    parser.add_argument("--factory", type=Path, required=True, help="directory with the five pinned Motorola files")
    parser.add_argument("--output", type=Path, required=True, help="new output image path")
    args = parser.parse_args()
    if args.output.exists() or args.output.is_symlink():
        raise SystemExit(f"Output already exists: {args.output}")
    verify_digest(args.base, RELEASE["base_image_sha256"])
    for path, expected in RELEASE["factory_files"].items():
        verify_digest(args.factory / Path(path).name, expected)

    with args.base.open("rb") as image:
        image.seek(1024)
        header = image.read(128)
    timestamp = struct.unpack_from("<Q", header, 24)[0]
    volume_id = uuid.UUID(bytes=header[48:64])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.output.parent) as scratch:
        work = Path(scratch)
        tree, archive, result = work / "base", work / "system.tar", work / "system.img"
        print("Extracting the pinned base image", flush=True)
        subprocess.run(["fsck.erofs", "--no-preserve", f"--extract={tree}", args.base], check=True)
        print("Assembling the system archive", flush=True)
        write_archive(archive, tree, args.factory)
        print("Compressing the Razr system image", flush=True)
        with archive.open("rb") as source:
            subprocess.run([
                "mkfs.erofs", "--quiet", "--tar=f", "-zlz4hc,9", "-L", "system",
                "-E", "^xattr-name-filter", "-T", str(timestamp), "--mkfs-time",
                "-U", str(volume_id), result,
            ], stdin=source, check=True)
        subprocess.run(["fsck.erofs", "--extract", result], check=True)
        verify_digest(result, RELEASE["image_sha256"])
        # Publish only a verified, complete image, without replacing existing files.
        os.link(result, args.output)
    print(f"{RELEASE['image_sha256']}  {args.output}")


if __name__ == "__main__":
    main()
