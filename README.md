# RestlessOS for the Motorola Razr Fold

An unofficial Android 17 system image for the 2026 Motorola Razr Fold, US model **XT2651-2** (`blanc`). It combines upstream RestlessOS with two Motorola eSIM integration apps and their three permission files. The phone keeps its Motorola vendor firmware. [Upstream RestlessOS release](https://github.com/cawilliamson/treble_restlessos/releases/tag/17.0.0-202611021750)

Open [the project page](index.html) in a browser to explore the handset and build. It works offline.

[![Folded and open views of the Razr Fold, showing the 165 Hz cover display, 120 Hz inner display, folding hinge, fingerprint power button and USB-C port](assets/phone-components.svg)](assets/phone-components.svg)

The display modes are from the connected handset. Hardware labels follow [Motorola’s Razr Fold guide](https://en-gb.support.motorola.com/app/answers/detail/a_id/191976/~/about-your-hardware---motorola-razr-fold).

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
