"""Prepare the public installer's pinned images from an owner's Motorola archive."""
from contextlib import closing
from pathlib import Path
import fcntl
import json
import lzma
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

from engine import BOOT_FILES, Stop, sha256

FIRMWARE = "BLANC_G_W3WBS36.36_123_2_1_subsidy_DEFAULT_regulatory_DEFAULT_cid50_CFC.xml.zip"
FIRMWARE_SHA256 = "2391bd7f3e90df8c105a1bc974ebf8ea97f23b909a5a9ad9a5e6c2897e05a76a"
BASE_XZ = "RestlessOS-arm64-ab-17.0.0-202611021750-erofs.img.xz"
BASE_URL = "https://github.com/cawilliamson/treble_restlessos/releases/download/17.0.0-202611021750/" + BASE_XZ
XZ_SHA256 = "5a84c01a53f73ce3281412663147e3c0d653dc03bfb9b838d68dea4e00ef8bbf"
PRODUCT_START, PRODUCT_END = 573440 * 512, 28578296 * 512
MIB = 1024 * 1024


def verify(path, expected):
    if sha256(path) != expected:
        raise Stop(f"SHA-256 mismatch for {path.name}. Check the file and release version.")


def copy_bytes(source, target, count):
    while count:
        data = source.read(min(MIB, count))
        if not data:
            raise Stop("The Motorola sparse image ended early.")
        target.write(data)
        count -= len(data)


def read_product(archive, output):
    """Copy the pinned factory layout's single product_a extent from Android sparse chunks."""
    members = sorted((n for n in archive.namelist() if n.startswith("super.img_sparsechunk.")),
                     key=lambda n: int(n.rsplit(".", 1)[1]))
    with output.open("wb") as product:
        product.truncate(PRODUCT_END - PRODUCT_START)
        for member in members:
            with archive.open(member) as stream:
                magic, major, _, header, chunk_header, block, _, chunks, _ = struct.unpack("<I4H4I", stream.read(28))
                if (magic, major, header, chunk_header, block) != (0xed26ff3a, 1, 28, 12, 4096):
                    raise Stop("Unexpected sparse chunk format in Motorola firmware.")
                offset = 0
                for _ in range(chunks):
                    kind, _, blocks, size = struct.unpack("<2H2I", stream.read(12))
                    end = offset + blocks * block
                    data_start = stream.tell()
                    left, right = max(PRODUCT_START, offset), min(PRODUCT_END, end)
                    if left < right and kind in (0xcac1, 0xcac2):
                        product.seek(left - PRODUCT_START)
                        if kind == 0xcac1:
                            stream.seek(data_start + left - offset)
                            copy_bytes(stream, product, right - left)
                        else:
                            pattern = stream.read(4) * (MIB // 4)
                            remaining = right - left
                            while remaining:
                                length = min(remaining, MIB)
                                product.write(pattern[:length])
                                remaining -= length
                    # Each Motorola member is an overlay on the same expanded super device.
                    # A hole in one member may contain data written by a different member.
                    if end >= PRODUCT_END:
                        break
                    stream.seek(data_start + size - chunk_header)
                    offset = end


class PublicPayload:
    def __init__(self, archive, root, cache):
        self.archive, self.root = archive, root
        self.release = json.loads((root / "baseline/release.json").read_text())
        self.cache = cache / "prepared" / self.release["image_sha256"]
        with zipfile.ZipFile(archive) as package:
            package.extract("build.py", root)
        tools = root / "tools"
        tools.mkdir(exist_ok=True)
        for name in ("adb", "fastboot"):
            found = shutil.which(name)
            if found:
                (tools / name).symlink_to(Path(found).resolve())

    def ready(self):
        return all((self.cache / name).is_file() for name in ("system.img", *BOOT_FILES))

    def images(self):
        if not self.ready():
            raise Stop("Choose Prepare firmware and select the matching Motorola ZIP first.")
        return self.cache

    def prepare(self, firmware, report):
        if not firmware.is_file():
            raise Stop("Select the original Motorola firmware ZIP.")
        for name in ("dump.erofs", "mkfs.erofs", "fsck.erofs"):
            if not shutil.which(name):
                raise Stop(f"Install erofs-utils 1.9.4 with LZ4 HC support. Missing {name}.")
        self.cache.parent.mkdir(parents=True, exist_ok=True)
        with (self.cache.parent / ".prepare.lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise Stop("Another copy of the installer is preparing firmware.") from None
            if self.ready() and all(sha256(self.cache / n) == d for n, d in
                                    {"system.img": self.release["image_sha256"], **BOOT_FILES}.items()):
                return
            if shutil.disk_usage(self.cache.parent).free < 18 * 1024**3:
                raise Stop("Firmware preparation needs 18 GiB free in your user cache.")
            report("Verifying the Motorola firmware ZIP…")
            verify(firmware, FIRMWARE_SHA256)
            with tempfile.TemporaryDirectory(dir=self.cache.parent) as temp:
                work = Path(temp)
                product = work / "product.img"
                report("Reading the boot images and eSIM components from Motorola firmware…")
                with zipfile.ZipFile(firmware) as archive:
                    for n in ("boot.img", "vbmeta_system.img", "vbmeta.img"):
                        archive.extract(n, work)
                    original = work / "vbmeta.img"
                    verify(original, "e7c92a4b464334393d8e2bf1b79a16403795ef3a1242f8fd5c8dfbfde7ad79e6")
                    metadata = bytearray(original.read_bytes())
                    metadata[120:124] = (3).to_bytes(4, "big")
                    (work / "vbmeta-disabled.img").write_bytes(metadata)
                    for n, digest in BOOT_FILES.items():
                        verify(work / n, digest)
                    read_product(archive, product)
                for name, digest in self.release["factory_files"].items():
                    dest = work / Path(name).name
                    with dest.open("wb") as output:
                        subprocess.run(["dump.erofs", "--cat", "--path=" + name.removeprefix("/system/product"), product],
                                       stdout=output, check=True)
                    verify(dest, digest)
                product.unlink()
                base = work / "base.img"
                compressed = firmware.parent / BASE_XZ
                if not compressed.is_file():
                    report("Downloading the pinned RestlessOS release from GitHub (1.14 GB)…")
                    compressed = work / BASE_XZ
                    with closing(urllib.request.urlopen(BASE_URL, timeout=90)) as response, compressed.open("wb") as output:
                        shutil.copyfileobj(response, output, MIB)
                verify(compressed, XZ_SHA256)
                report("Unpacking upstream RestlessOS and building the Razr image…")
                with lzma.open(compressed) as source, base.open("wb") as output:
                    shutil.copyfileobj(source, output, MIB)
                command = [sys.executable, self.root / "build.py", "--base", base, "--factory", work,
                           "--output", work / "system.img"]
                result = subprocess.run(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                if result.returncode:
                    raise Stop("Image build failed. " + result.stdout[-700:])
                self.cache.mkdir(exist_ok=True)
                for n in (*BOOT_FILES, "system.img"):
                    os.replace(work / n, self.cache / n)
