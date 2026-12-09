# RestlessOS for the Motorola Razr Fold

An unofficial Android 17 system image for the 2026 Motorola Razr Fold, US model **XT2651-2** (`blanc`). It combines upstream RestlessOS with two Motorola eSIM integration apps and their three permission files. The phone keeps its Motorola vendor firmware. [Upstream RestlessOS release](https://github.com/cawilliamson/treble_restlessos/releases/tag/17.0.0-202611021750)

**[Download the Linux installer](https://github.com/TheSumitChoudhary/restlessos-blanc/releases/download/v0.1.0-preview.1/RestlessOS-Installer.pyz)** · [Project page](https://thesumitchoudhary.github.io/restlessos-blanc/) · [Preview release and SHA-256](https://github.com/TheSumitChoudhary/restlessos-blanc/releases/tag/v0.1.0-preview.1)

[![Folded and open views of the Razr Fold, showing the 165 Hz cover display, 120 Hz inner display, folding hinge, fingerprint power button and USB-C port](assets/phone-components.svg)](assets/phone-components.svg)

The display modes are from the connected handset. Hardware labels follow [Motorola’s Razr Fold guide](https://en-gb.support.motorola.com/app/answers/detail/a_id/191976/~/about-your-hardware---motorola-razr-fold).

## Use the installer

This preview targets the US **XT2651-2** (`blanc`) with Motorola vendor build `W3WBS36V.36-123-2-ST4.16`. The installed system was tested on slot B. The launcher's clean-install and recovery sequence was tested in simulation. **A clean install erases the phone's internal storage.** Back up before unlocking or installing. [Motorola bootloader unlock guide](https://en-us.support.motorola.com/app/standalone/bootloader/unlock-your-device-a)

1. On x86-64 Linux, install Python 3.11+, PyGObject, GTK 4.12+, Android platform-tools (`adb` and `fastboot`) and erofs-utils 1.9.4 with LZ4 HC. On Arch Linux the packages are `python`, `python-gobject`, `gtk4`, `android-tools` and `erofs-utils`. The tools must be on your PATH.
2. Download the launcher above. From the download directory, run `python3 RestlessOS-Installer.pyz`. For a read-only check, connect the handset and authorize USB debugging. This check works before preparing any firmware.
3. For installation, obtain the matching original Motorola RETUS firmware ZIP, `BLANC_G_W3WBS36.36_123_2_1_subsidy_DEFAULT_regulatory_DEFAULT_cid50_CFC.xml.zip`. Its SHA-256 is `2391bd7f3e90df8c105a1bc974ebf8ea97f23b909a5a9ad9a5e6c2897e05a76a`. Motorola Software Fix may offer a different revision. This preview accepts only the pinned archive. [Motorola Software Fix](https://en-us.support.motorola.com/app/answers/detail/a_id/167770/p/154)
4. Choose **Prepare firmware** and select the ZIP. The app reads the Motorola components locally, downloads the pinned 1.14 GB upstream RestlessOS image and verifies the result. Allow **18 GiB free in addition to the firmware ZIP**. For offline preparation, place the matching upstream `*-erofs.img.xz` beside the ZIP. [Upstream images](https://github.com/cawilliamson/treble_restlessos/releases/tag/17.0.0-202611021750)
5. With the matching owner-unlocked Razr connected, choose **Review installation**. The launcher checks the active slot and requests confirmation before flashing and factory-resetting the handset. After Android setup, re-enable USB debugging and select **Check again**.

The public download contains the launcher and verification metadata. The prepared images stay in the owner's Linux user cache. To check them, run `python3 RestlessOS-Installer.pyz --verify-package`.

## Verified baseline

| December 6, 2026 | Result on the XT2651-2 |
| --- | --- |
| System image | A clean rebuild matched the previously installed image byte for byte. |
| Connected handset | The read-only check confirmed the model, completed boot, Android build and all eight sampled file hashes. |
| Displays | The cover advertised up to 165 Hz and the inner panel up to 120 Hz. |
| Physical folding | The owner tested folding and unfolding and reported flawless operation, with no issues in their use. |
| eSIM | Android resolved the eSIM service and routed activation links to SIM Manager. The owner subsequently confirmed carrier activation works on the tested handset. Calls and SMS have not been independently verified. |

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
3. Put `mkfs.erofs` and `fsck.erofs` on your path. Run the following from the repository root, choosing an unused output filename.

```sh
python3 build.py --base inputs/base.img --factory inputs/motorola --output build/system.img
```

The builder verifies the input hashes, restores Android ownership and SELinux attributes from the pinned upstream inventory, packs the image, runs an EROFS integrity check and verifies the output digest before making the image available. The upstream inventory has one tab-separated record per inode and is tied to this release. Inputs, tool binaries and built images are excluded from Git.

## Check a connected Razr

Connect one XT2651-2 by USB and authorize Android debugging. From the repository root, run the read-only handset checks with Android platform-tools on your path.

```sh
python3 check_phone.py
```

Use `--adb /path/to/adb` to select a specific platform-tools installation. The check exits with a failure if the device, build, sampled files, panel capabilities or eSIM routing differ from the baseline.

## Package the launcher

From the repository root, run the following to create a new public release file and exercise the simulated install and recovery tests.

```sh
python3 installer/package_public.py build/RestlessOS-Installer.pyz
python3 -m unittest discover -s installer
```
