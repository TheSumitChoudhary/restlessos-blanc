"""Check one USB-connected XT2651-2 against the pinned RestlessOS baseline."""

import argparse
import json
import re
import subprocess
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adb", default="adb", help="path to Android platform-tools adb")
    parser.add_argument("--serial", help="verify a specific device previously selected over USB")
    args = parser.parse_args()
    release = json.loads((Path(__file__).resolve().parent / "baseline/release.json").read_text())

    def shell(*command):
        result = subprocess.run(
            [args.adb, *(["-s", args.serial] if args.serial else ["-d"]), "shell", *command],
            check=True, capture_output=True, text=True, timeout=30,
        )
        return result.stdout.strip()

    def require(condition, description):
        if not condition:
            raise SystemExit("FAIL  " + description)
        print("PASS  " + description)

    device, sku = shell("getprop", "ro.product.device"), shell("getprop", "ro.boot.hardware.sku")
    require((device, sku) == (release["device"], release["sku"]), f"Target {device} / {sku}")
    for prop, expected in [
        ("sys.boot_completed", "1"),
        ("ro.build.version.release", release["android"]),
        ("ro.build.version.incremental", release["incremental"]),
    ]:
        require(shell("getprop", prop) == expected, f"{prop} equals {expected}")
    print("Active slot:", shell("getprop", "ro.boot.slot_suffix"))
    for path, expected in (release["system_checks"] | release["factory_files"]).items():
        digest = shell("sha256sum", path).split()[0]
        require(digest == expected, f"{Path(path).name} SHA-256 matches")

    panels = [line for line in shell("dumpsys", "display").splitlines() if 'DisplayDeviceInfo{"Built-in Screen"' in line]
    for label, size, expected in [("cover", "1080 x 2520", 165), ("inner", "2232 x 2484", 120)]:
        modes = [float(fps) for line in panels if f", {size}," in line for fps in re.findall(r"\bfps=([\d.]+)", line)]
        require(bool(modes) and abs(max(modes) - expected) < 0.1, f"{label} panel advertises up to {expected} Hz")

    require(shell("pm", "has-feature", "android.hardware.telephony.euicc") == "true", "Android advertises eSIM")
    services = shell("cmd", "package", "query-services", "--brief", "-a", "android.service.euicc.EuiccService")
    require("com.google.android.euicc/com.android.euicc.service.EuiccServiceImpl" in services, "eSIM service resolves")
    handler = shell("cmd", "package", "resolve-activity", "--brief", "-a", "android.intent.action.VIEW", "-d", "LPA:1")
    require("com.google.android.euicc/" in handler, "eSIM activation link resolves to SIM Manager")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.stderr.strip() or f"ADB command returned {error.returncode}")
    except (OSError, subprocess.TimeoutExpired) as error:
        raise SystemExit(str(error))
