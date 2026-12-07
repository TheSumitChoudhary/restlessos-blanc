# RestlessOS for the Motorola Razr Fold

This project builds an unofficial, device-specific Android 17 system image for the Motorola Razr Fold 2026, US model **XT2651-2** (`blanc`). It combines the upstream RestlessOS generic system image with the two Motorola eSIM integration apps and their three permission files. Android uses the phone’s existing Motorola vendor firmware. [Upstream RestlessOS release](https://github.com/cawilliamson/treble_restlessos/releases/tag/17.0.0-202611021750)

## Verified baseline

On December 6, 2026, a clean rebuild produced an exact byte match to the saved image previously installed on the Razr. On the connected handset, the project verified the model, completed boot, Android build, three upstream files and all five integration files. Both panels advertised their expected maximum modes, 165 Hz on the cover and 120 Hz on the inner screen. Android resolved the eSIM service and routed an activation link to SIM Manager. Carrier activation, calls and SMS require separate functional tests.

| Item | Value |
| --- | --- |
| RestlessOS release | `17.0.0-202611021750` |
| Motorola firmware used on the test phone | `W3WBS36V.36-123-2-ST4.16` |
| Observed boot slot | B |
| Decompressed upstream image SHA-256 | `c897bdf6c1601103f82c43a3deaead5e97f947efefc5475064941096fce93172` |
| Razr system image SHA-256 | `6e18ae8dac70efd3f3460e624414ef4d540cb46532e37f44ba5c97334809ff57` |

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

## Next handset test

Open and close the physical hinge while an app is visible. Confirm the app moves between panels in both directions and accepts touch on each. This exercises the fold transition and touch routing that a list of supported display modes cannot establish.
