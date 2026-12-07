"""Exercise the installer state machine without opening a USB device."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine import BOOT_FILES, BOOTLOADER, Installer, STOCK_VBMETA, Stop, VENDOR


class SimulatedRazr(Installer):
    def __init__(self, root):
        super().__init__(root, root / "state", lambda _: None)
        self.mode = "android"
        self.serial = "simulated"
        self.slot = "b"
        self.securestate = "flashing_unlocked:SDP"
        self.snapshot = "none"
        self.marker = ""
        self.sku = "XT2651-2"
        self.device_state = "0"
        self.actions = []
        self.fail = None

    def run(self, tool, *args, timeout=15, serial=""):
        if args == ("devices",):
            return f"{self.serial}\tfastboot" if self.mode != "android" else ""
        if args == ("-d", "get-serialno"):
            if self.mode == "android":
                return self.serial
            raise Stop("No Android device")
        if serial != self.serial:
            raise AssertionError("Command was not pinned to the selected Razr")
        if tool == "adb" and args[:2] == ("shell", "getprop"):
            return {"ro.product.vendor.device": "blanc", "ro.boot.hardware.sku": self.sku,
                    "sys.boot_completed": "1", "ro.boot.slot_suffix": "_" + self.slot,
                    "ro.vendor.build.fingerprint": VENDOR, "ro.bootloader": BOOTLOADER,
                    "ro.boot.flash.locked": self.device_state, "ro.boot.vbmeta.digest": STOCK_VBMETA}[args[2]]
        if tool == "adb" and args[0] == "shell":
            return self.marker
        if tool == "fastboot" and args[0] == "getvar":
            self.assert_fastboot()
            key = args[1]
            values = {"is-userspace": "yes" if self.mode == "fastbootd" else "no",
                      "product": "blanc", "sku": self.sku, "current-slot": self.slot,
                      "snapshot-update-status": self.snapshot, "securestate": self.securestate, "unlocked": "yes",
                      "is-logical:system_" + self.slot: "yes"}
            answer = "yes" if key.startswith("has-slot:") else values[key]
            return f"{key}: {answer}\nFinished. Total time: 0.01s"
        if args[0] == "reboot":
            if tool == "fastboot":
                self.assert_fastboot()
            self.mode = {"fastboot": "fastbootd", "bootloader": "bootloader", None: "android"}[next(iter(args[1:]), None)]
            if self.mode == "android":
                self.marker = "present"
            return ""
        if tool != "fastboot":
            raise AssertionError(args)
        self.assert_fastboot()
        if "flash" in args:
            target = args[args.index("flash") + 1]
            expected = "fastbootd" if target.startswith("system_") else "bootloader"
            if self.mode != expected:
                raise AssertionError("Incorrect flashing mode")
        elif args == ("-w",) and self.mode == "fastbootd":
            target = "wipe"
        else:
            raise AssertionError(args)
        if target == self.fail:
            raise Stop("Simulated transfer failure")
        self.actions.append(target)
        return ""

    def assert_fastboot(self):
        if self.mode == "android":
            raise AssertionError("Unexpected fastboot operation")

    def check_installed(self, serial):
        return True, "Verified by simulation"


class InstallationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "baseline").mkdir()
        (self.root / "baseline/release.json").write_text(json.dumps({"image_sha256": "system-hash"}))
        self.device = SimulatedRazr(self.root)
        digests = {"system.img": "system-hash", **BOOT_FILES}
        digest = patch("engine.sha256", side_effect=lambda p: digests[p.name])
        digest.start()
        self.addCleanup(digest.stop)

    def install(self):
        self.device.install(self.device.scan(), lambda: self.root)

    def test_first_install_and_boot_verification(self):
        self.install()
        self.assertEqual(self.device.actions, ["system_b", "boot_b", "vbmeta_b", "vbmeta_system_b", "wipe"])
        self.assertEqual(self.device.saved()["stage"], "verify")
        self.assertEqual(self.device.scan().state, "installed")
        self.assertIsNone(self.device.saved())

    def test_active_slot_a(self):
        self.device.slot = "a"
        self.install()
        self.assertEqual(self.device.actions, ["system_a", "boot_a", "vbmeta_a", "vbmeta_system_a", "wipe"])

    def test_retry_before_wipe(self):
        self.device.fail = "vbmeta_system_b"
        with self.assertRaises(Stop):
            self.install()
        self.assertNotIn("wipe", self.device.actions)
        self.assertEqual(self.device.saved()["stage"], "boot")
        self.device.fail = None
        self.install()
        self.assertEqual(self.device.actions.count("system_b"), 1)
        self.assertEqual(self.device.actions.count("wipe"), 1)

    def test_refuse_changed_or_locked_device(self):
        approved = self.device.scan()
        self.device.serial = "replacement"
        with self.assertRaises(Stop):
            self.device.install(approved, lambda: self.root)
        self.assertFalse(self.device.actions)
        self.device.securestate = "oem_locked:SDP"
        with self.assertRaises(Stop):
            self.install()
        self.assertFalse(self.device.actions)

    def test_stop_during_ota_and_on_corrupt_input(self):
        self.device.snapshot = "merging"
        with self.assertRaises(Stop):
            self.install()
        self.assertFalse(self.device.actions)
        self.device.snapshot = "none"
        with patch("engine.sha256", return_value="wrong"), self.assertRaises(Stop):
            self.install()
        self.assertFalse(self.device.actions)

    def test_existing_install_wrong_model_and_owner_unlock(self):
        self.device.marker = "present"
        self.assertEqual(self.device.scan().state, "installed")
        with self.assertRaises(Stop):
            self.install()
        self.device.marker = ""
        self.device.device_state = "1"
        self.assertEqual(self.device.scan().state, "locked")
        self.device.sku = "other"
        self.assertEqual(self.device.scan().state, "blocked")
        self.assertFalse(self.device.actions)

    def test_partial_system_boot_does_not_hide_incomplete_install(self):
        self.device.fail = "boot_b"
        with self.assertRaises(Stop):
            self.install()
        self.device.mode, self.device.marker = "android", "present"
        self.assertEqual(self.device.scan().state, "resume")

    def test_interrupted_after_wipe_only_reboots(self):
        self.device.mode = "fastbootd"
        self.device.save(dict(serial=self.device.serial, slot="b", release="system-hash", stage="reboot"))
        self.install()
        self.assertEqual(self.device.actions, [])
        self.assertEqual(self.device.saved()["stage"], "verify")


if __name__ == "__main__":
    unittest.main()
