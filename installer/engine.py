"""USB detection and resumable clean installation for the pinned Motorola build."""
from dataclasses import dataclass
from pathlib import Path
import hashlib
import json
import os
import re
import subprocess
import sys
import time

VENDOR = "motorola/blanc_g/blanc:16/W3WBS36V.36-123-2-ST4.16/3dff0b:user/release-keys"
BOOTLOADER = "MBM-3.0-blanc_g-05f2062105cb-260926-W3WBS36V.36-123-2-ST4.16-3dff0b"
STOCK_VBMETA = "46f3140cea28a93f74ce9151392f7c4a7aff6d9330e6b6a7683f041aaec2bdec"
BOOT_FILES = {
    "boot.img": "8dbbf0c1915d75b79c30fdb8608f3f83042dde7b3e35173d28592a5e1f13763a",
    "vbmeta-disabled.img": "013e33da621ae02778a9b5e6f85c0a6c072a5499d43d07de74ddbcceb16cc4a4",
    "vbmeta_system.img": "2d51cd6494211303f1e973c284ba363bb5776afdfe93f1244ae760ad1a82975d",
}
UNLOCK_URL = "https://en-us.support.motorola.com/app/standalone/bootloader/unlock-your-device-a"
STAGES = ("system", "boot", "wipe", "reboot", "verify")


class Stop(Exception):
    """A condition the installer can show directly to the owner."""


@dataclass(frozen=True)
class Phone:
    state: str
    title: str
    detail: str
    serial: str = ""
    slot: str = ""


def sha256(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


class Installer:
    def __init__(self, root, state_dir, report):
        self.root = root
        self.release = json.loads((root / "baseline/release.json").read_text())
        self.state_dir = state_dir
        self.journal = state_dir / "install.json"
        self.report = report

    def run(self, tool, *args, timeout=15, serial=""):
        prefix = ["-s", serial] if serial else []
        try:
            p = subprocess.run([self.root / "tools" / tool, *prefix, *args], text=True,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
        except FileNotFoundError:
            raise FileNotFoundError(f"Install Android platform-tools and put {tool} on PATH, then reopen the installer.") from None
        except subprocess.TimeoutExpired:
            raise Stop(f"{tool} timed out. Check the USB connection and scan again.") from None
        if p.returncode:
            message = p.stdout.strip()[-850:] or f"{tool} exited with code {p.returncode}"
            raise Stop(message.replace(serial, "the selected Razr") if serial else message)
        return p.stdout.strip()

    def prop(self, serial, key):
        return self.run("adb", "shell", "getprop", key, serial=serial)

    def saved(self):
        if not self.journal.exists():
            return None
        item = json.loads(self.journal.read_text())
        if (item.get("release") != self.release["image_sha256"] or item.get("slot") not in ("a", "b")
                or item.get("stage") not in STAGES or not item.get("serial")):
            raise Stop("The saved install belongs to another release or is unreadable.")
        return item

    def save(self, item):
        self.state_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        temporary = self.journal.with_suffix(".tmp")
        with open(temporary, "w", opener=lambda path, flags: os.open(path, flags, 0o600)) as file:
            json.dump(item, file)
            file.flush()
            os.fsync(file.fileno())
        temporary.replace(self.journal)
        directory = os.open(self.state_dir, os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)

    def fastboot_devices(self):
        return {row.split()[0] for row in self.run("fastboot", "devices").splitlines()
                if len(row.split()) >= 2 and row.split()[1] == "fastboot"}

    def check_installed(self, serial):
        p = subprocess.run([sys.executable, self.root / "check_phone.py", "--adb", self.root / "tools/adb",
                            "--serial", serial], text=True, capture_output=True, timeout=90)
        if p.returncode:
            line = (p.stderr or p.stdout).strip().splitlines()
            return False, (line[-1] if line else "Device verification was interrupted.").replace(serial, "the selected Razr")
        return True, "The Android build, eight system files, both display modes and eSIM routing passed."

    def scan(self):
        saved = self.saved()
        try:
            # A freshly started adb server may print its startup notices first.
            rows = self.run("adb", "-d", "get-serialno").splitlines()
            if not rows or rows[-1] == "unknown":
                raise Stop("No authorized USB device")
            serial = rows[-1]
        except Stop as error:
            connected = self.fastboot_devices()
            if saved and saved["serial"] in connected:
                if saved["stage"] == "verify":
                    return Phone("waiting", "Image written · start Android", "Choose Start on the phone, finish setup and enable USB debugging.")
                return Phone("resume", "An installation is in progress",
                             "Reconnect power and keep the USB cable attached. Review the saved installation to continue.",
                             saved["serial"], saved["slot"])
            if connected:
                return Phone("blocked", "Phone is in fastboot", "Start Android so the installer can identify the model and firmware.")
            if saved and saved["stage"] == "verify":
                return Phone("waiting", "Image written · finish Android setup",
                             "Complete setup, enable USB debugging, allow this computer, then choose Check again.")
            if "more than one" in str(error).lower():
                return Phone("blocked", "Connect one Android phone", "Disconnect the other USB devices that have Android debugging enabled.")
            return Phone("waiting", "Connect your Razr Fold", "Use a USB data cable, enable USB debugging and accept the prompt on the phone.")
        if self.prop(serial, "ro.product.vendor.device") != "blanc" or self.prop(serial, "ro.boot.hardware.sku") != "XT2651-2":
            return Phone("blocked", "Different device detected", "This edition supports the US Motorola Razr Fold XT2651-2.")
        if self.prop(serial, "sys.boot_completed") != "1":
            return Phone("waiting", "Android is starting", "Wait for Android to finish booting, then check again.")
        slot = self.prop(serial, "ro.boot.slot_suffix")
        if slot not in ("_a", "_b"):
            return Phone("blocked", "Unknown active slot", "Android did not report an A/B boot slot.")
        slot = slot[1:]
        if saved and saved["serial"] == serial and saved["stage"] not in ("reboot", "verify"):
            if (slot != saved["slot"] or self.prop(serial, "ro.vendor.build.fingerprint") != VENDOR
                    or self.prop(serial, "ro.bootloader") != BOOTLOADER):
                return Phone("blocked", "Phone configuration changed", "The saved installation requires the original active slot and Motorola firmware.")
            return Phone("resume", "Resume your installation", "Review the interrupted clean installation before continuing.", serial, slot)
        # Detect the OS independently of whether any individual app is enabled.
        marker = self.run("adb", "shell", "if [ -f /system/app/RestlessWallpapers/RestlessWallpapers.apk ]; then echo present; fi",
                          serial=serial)
        if marker == "present":
            good, detail = self.check_installed(serial)
            if good and saved and saved["serial"] == serial and saved["stage"] in ("reboot", "verify"):
                self.journal.unlink()
            return Phone("installed" if good else "different", "RestlessOS is already installed" if good else "RestlessOS detected",
                         detail, serial, slot)
        if self.prop(serial, "ro.vendor.build.fingerprint") != VENDOR or self.prop(serial, "ro.bootloader") != BOOTLOADER:
            return Phone("blocked", "Different Motorola firmware", "This package targets W3WBS36V.36-123-2-ST4.16. The bootloader and vendor build must both match.")
        if saved:
            if saved["serial"] != serial or saved["slot"] != slot:
                return Phone("blocked", "Another installation is pending", "Reconnect the original phone on its original slot before continuing.")
            if saved["stage"] == "verify":
                return Phone("blocked", "Installed build could not be verified", "The image was written, but this phone has booted a different system.")
            return Phone("resume", "Resume your installation", "The saved install will continue from its last confirmed stage.", serial, slot)
        if self.prop(serial, "ro.boot.flash.locked") == "1":
            return Phone("locked", "Unlock the bootloader first",
                         "Motorola requires owner authorization. Back up your phone before unlocking, then re-enable USB debugging and return here.")
        digest = self.prop(serial, "ro.boot.vbmeta.digest")
        if digest and digest != STOCK_VBMETA:
            return Phone("blocked", "Different verified-boot metadata", "The phone reports a verified-boot digest that differs from the pinned Motorola factory build.")
        return Phone("ready", "Ready for a clean install", "The handset and Motorola firmware match. Installation replaces Android and erases apps, files and settings.", serial, slot)

    def var(self, serial, key):
        result = self.run("fastboot", "getvar", key, serial=serial)
        match = re.search(r"^(?:\(bootloader\)\s*)?" + re.escape(key) + r":\s*(\S+)\s*$", result, re.M)
        if not match:
            raise Stop("Fastboot did not report " + key)
        return match[1]

    def require(self, serial, key, value):
        if self.var(serial, key) != value:
            raise Stop(f"Fastboot check failed for {key}. Expected {value}.")

    def wait_fastboot(self, serial, userspace):
        deadline = time.monotonic() + 100
        while time.monotonic() < deadline:
            if serial in self.fastboot_devices():
                try:
                    if self.var(serial, "is-userspace") == userspace:
                        return
                except Stop:
                    pass
            time.sleep(1)
        raise Stop("The selected Razr did not return in the expected fastboot mode. Check the cable and scan again.")

    def enter(self, serial, userspace):
        if serial in self.fastboot_devices():
            if self.var(serial, "is-userspace") == userspace:
                return
            self.run("fastboot", "reboot", "fastboot" if userspace == "yes" else "bootloader", serial=serial, timeout=110)
        else:
            self.run("adb", "reboot", "fastboot" if userspace == "yes" else "bootloader", serial=serial)
        self.wait_fastboot(serial, userspace)

    def guard_bootloader(self, serial, slot):
        self.enter(serial, "no")
        for key, value in (("product", "blanc"), ("sku", "XT2651-2"), ("current-slot", slot),
                           ("snapshot-update-status", "none")):
            self.require(serial, key, value)
        if self.var(serial, "securestate").lower().split(":")[0] not in {"flashing_unlocked", "oem_unlocked", "unlocked"}:
            raise Stop("Motorola reports a locked bootloader. Owner unlocking is required.")
        for name in ("boot", "vbmeta", "vbmeta_system"):
            self.require(serial, "has-slot:" + name, "yes")

    def guard_fastbootd(self, serial, slot):
        self.enter(serial, "yes")
        for key, value in (("current-slot", slot), ("unlocked", "yes"), ("is-logical:system_" + slot, "yes")):
            self.require(serial, key, value)

    def install(self, phone, prepare_images):
        # Re-probe after the GUI confirmation; pin every following command to this USB serial.
        current = self.scan()
        if current.state not in ("ready", "resume") or current != phone:
            raise Stop("The connected phone or its state changed. Check again before installing.")
        serial, slot = phone.serial, phone.slot
        item = self.saved() or dict(serial=serial, slot=slot, release=self.release["image_sha256"], stage="system")
        if item["stage"] == "verify":
            raise Stop("The image is already written. Start Android and finish the handset check.")
        self.report("Preparing and verifying the installation files…")
        images = prepare_images()
        for name, expected in {"system.img": self.release["image_sha256"], **BOOT_FILES}.items():
            if sha256(images / name) != expected:
                raise Stop(f"The bundled {name} failed verification.")
        self.save(item)
        self.report("Checking the Motorola bootloader and active slot…")
        self.guard_bootloader(serial, slot)
        if item["stage"] == "system":
            self.report("Writing the RestlessOS system image. Keep USB connected…")
            self.guard_fastbootd(serial, slot)
            self.run("fastboot", "-S", "96M", "flash", "system_" + slot, images / "system.img", serial=serial, timeout=900)
            item["stage"] = "boot"
            self.save(item)
        if item["stage"] == "boot":
            self.report("Installing the matching Motorola boot files…")
            self.guard_bootloader(serial, slot)
            self.run("fastboot", "flash", "boot_" + slot, images / "boot.img", serial=serial, timeout=180)
            self.run("fastboot", "flash", "vbmeta_" + slot, images / "vbmeta-disabled.img", serial=serial, timeout=90)
            self.run("fastboot", "--disable-verity", "--disable-verification", "flash", "vbmeta_system_" + slot,
                     images / "vbmeta_system.img", serial=serial, timeout=90)
            item["stage"] = "wipe"
            self.save(item)
        if item["stage"] == "wipe":
            self.report("Erasing the phone for the clean installation…")
            self.guard_fastbootd(serial, slot)
            self.run("fastboot", "-w", serial=serial, timeout=240)
            item["stage"] = "reboot"
            self.save(item)
        self.report("Starting RestlessOS…")
        self.guard_fastbootd(serial, slot)
        self.run("fastboot", "reboot", serial=serial, timeout=90)
        item["stage"] = "verify"
        self.save(item)
