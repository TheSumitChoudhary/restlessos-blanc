# RestlessOS for the Motorola Razr Fold

An unofficial Android 17 system image for the 2026 Motorola Razr Fold, US model **XT2651-2** (`blanc`). It combines upstream RestlessOS with two Motorola eSIM integration apps and their three permission files. The phone keeps its Motorola vendor firmware. [Upstream RestlessOS release](https://github.com/cawilliamson/treble_restlessos/releases/tag/17.0.0-202611021750)

Open [the project page](index.html) in a browser to explore the handset and build. It works offline.

[![Folded and open views of the Razr Fold, showing the 165 Hz cover display, 120 Hz inner display, folding hinge, fingerprint power button and USB-C port](assets/phone-components.svg)](assets/phone-components.svg)

The display modes are from the connected handset. Hardware labels follow [Motorola’s Razr Fold guide](https://en-gb.support.motorola.com/app/answers/detail/a_id/191976/~/about-your-hardware---motorola-razr-fold).

## Install from POWER

Open **RestlessOS Installer** from Applications, connect the XT2651-2 over USB, and authorize debugging on the phone. The app checks the handset immediately. A matching RestlessOS installation gets a read-only verification. For a clean install, the app checks the Motorola firmware and guides you through confirmation before flashing and factory-resetting the phone.

The offline Linux bundle includes the system image, matching boot files and Android platform-tools. It requires x86-64 Linux, Python 3.11+ and GTK 4.12+ with PyGObject. First-time installation requires an owner-unlocked bootloader and the supported Motorola firmware shown below. Back up the phone before unlocking or clean installation. After setup, enable USB debugging again and select **Check again** to verify the booted build. [Motorola bootloader unlock guide](https://en-us.support.motorola.com/app/standalone/bootloader/unlock-your-device-a)

The existing handset installation and read-only launcher checks were verified on POWER. The new launcher's clean-install and recovery sequence has been exercised with a simulated handset. Slot B is the physically tested configuration.

<details>
<summary>Repackage the Linux launcher</summary>

Use the rebuilt system image, matched Motorola boot image, prepared top-level vbmeta image, original vbmeta_system image and the Linux platform-tools directory from this build. The packager checks all four image digests against the project pins. Choose a new output path.

```sh
python3 installer/package.py --system build/RestlessOS-blanc-esim.img \
  --boot inputs/boot.img --vbmeta inputs/vbmeta-disabled.img \
  --vbmeta-system inputs/vbmeta_system.img --platform-tools inputs/platform-tools \
  --output build/RestlessOS-Installer.run
python3 installer/register.py build/RestlessOS-Installer.run
```

The second command adds the app to the Linux applications menu and connects the project page’s **Open installer** button. The bundle accepts `--verify-package` for an offline integrity check and `--check` for a read-only USB check.

</details>

## Verified baseline

| December 6, 2026 | Result on the XT2651-2 |
| --- | --- |
| System image | A clean rebuild matched the previously installed image byte for byte. |
| Connected handset | The read-only check confirmed the model, completed boot, Android build and all eight sampled file hashes. |
| Displays | The cover advertised up to 165 Hz and the inner panel up to 120 Hz. |
| Physical folding | The owner tested folding and unfolding and reported flawless operation, with no issues in their use. |
| eSIM | Android resolved the eSIM service and routed activation links to SIM Manager. Carrier activation, calls and SMS require separate tests. |

<details>
<summary>Release, firmware and image digests</summary>

| Item | Value |
| --- | --- |
| RestlessOS release | `17.0.0-202611021750` |
| Motorola firmware used on the test phone | `W3WBS36V.36-123-2-ST4.16` |
| Observed boot slot | B |
| Decompressed upstream image SHA-256 | `c897bdf6c1601103f82c43a3deaead5e97f947efefc5475064941096fce93172` |
| Razr system image SHA-256 | `6e18ae8dac70efd3f3460e624414ef4d540cb46532e37f44ba5c97334809ff57` |

</details>

## Build on Linux

Use Python 3.11 or later and erofs-utils 1.9.4 with LZ4 HC support. Allow about 9 GiB of free working space in the output directory. The build runs as a regular user and requires no phone connection.

1. Place the decompressed upstream EROFS image at `inputs/base.img`.
2. Place the two APKs and three permission XML files at `inputs/motorola/`, using their original filenames. Their Android paths and expected SHA-256 digests are in `baseline/release.json`. On an already provisioned Razr, those five paths can be read with `adb -d pull`.
3. Put `mkfs.erofs` and `fsck.erofs` on your path. On POWER, the inputs and tools are already linked under `inputs/`. Run the following from the repository root, choosing an unused output filename.

```sh
export PATH="$PWD/inputs/tools:$PATH"
python3 build.py --base inputs/base.img --factory inputs/motorola --output build/system.img
```

The builder verifies the input hashes, restores Android ownership and SELinux attributes from the pinned upstream inventory, packs the image, runs an EROFS integrity check and verifies the output digest before making the image available. The upstream inventory has one tab-separated record per inode and is tied to this release. Inputs, tool binaries and built images are excluded from Git.

## Check a connected Razr

Connect one XT2651-2 by USB and authorize Android debugging. From the repository root, run the read-only handset checks with Android platform-tools on your path.

```sh
python3 check_phone.py
```

On POWER you can also use `python3 check_phone.py --adb inputs/tools/adb`. The check exits with a failure if the device, build, sampled files, panel capabilities or eSIM routing differ from the baseline.
