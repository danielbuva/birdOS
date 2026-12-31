# Other handhelds

The RG34XX-SP is birdOS's device: its facts are in
[`bird-device-contract.tsv`](../bird-device-contract.tsv) and its build passes nothing
extra. A folder here is another handheld, chosen when the program is built. Nothing is
decided while it runs.

- `device.tsv`: only the lines of the contract that differ.
- `bird-device-contract.h`, `theme.generated.h`: made by `tools/device/screen.py`, which also
  writes the menu's background picture (`--base`). Build the menu with
  `-DBIRD_CONTRACT_HEADER='"../devices/NAME/bird-device-contract.h"'` and
  `-DBIRD_THEME_HEADER='"../devices/NAME/theme.generated.h"'`.

An app built on the [kit](../apps/kit/README.md) takes the screen's size from the same header:
build it with `BIRD_DEVICE=NAME CC=$PWD/tools/device/cc.sh`. The kit's title, lists, boxes and
keyboard follow the width. What an app places itself is the app's to fit, and stays cut at the
right edge until it does.

A 640x480 screen is as high as ours, so the default menu is the middle of the 720 one.

| Folder | State |
| --- | --- |
| `rg28xx` | Kernel tree, panel file and names only. The panel is 480x640, mounted sideways, and nothing turns the picture: the menu and apps built at 640x480 can't show, and no card is composed. |
| `rg35xxh` | The build switch only: menu, apps, kernel tree. No `START` (U-Boot starts the card). Panel, memory and sticks are unread. No card was made. |
| `rgcubexx` | The build switch only: a 720x720 menu (longer box, picture mirrored above and below), kit apps, kernel tree. No `START`. Apps that place things themselves and the game picture are unchecked. No card was made. |
| `rg35xxsp` | First card build. In the emulator with 1 GB it starts up to ready applications and the menu draws at 640x480. Never on a handheld. Not done: looks, the layouts of the apps, Scraper pictures for the narrower panel. |

The RG35XX SP comes with two different panels. The tree and panel file for the second one
(`rg35xx-sp-v2-panel`) have the timings of the stock system on the unit that was read:
24 MHz, 720 x 560 total. The first one's are 800 x 500.

## A card build

`BIRD_DEVICE=rg35xxsp` goes to the `kernel`, `apps`, `dsperate`, `providers` (or
`native-apps` for `system-native`), system image (such as
`system-full`) and `boot-test` steps of `tools/system/build.sh`
and to the `start` step and the signing of the card files. Build the menu hosts
and the system image for the same panel. They share the menu and video buffers.
A card signed with a key made for that device alone refuses every RG34XX-SP update.

The locked part of the loader is the same on both. The card's `START`, built with `BIRD_DEVICE`, takes
the memory size from the header the first loader stage fills, runs only with exactly 1 GB and tells
Linux that much. Without it, or with a `START` for 2 GB, U-Boot starts the card, which is slower
([when U-Boot starts instead](../kernel/bird-boot/README.md#when-u-boot-starts-instead)).

To look at it without a handheld, `tools/cloud/check-loader-build.py --card IMAGE --release NAME
--ram 1024 --memory FILE` starts the image and keeps the memory and the display's registers.

**Sticks.** The RG35XX SP has none, but the upstream tree names their input. The card build takes `io-channels` out of
its tree (`no_sticks` in `tools/system/card.py`), or the empty input reads as a right stick held part way up.
The generated header marks the SP as having no sticks. Its input tester omits the two stick clicks and eight
directions, while still matching the driver's full gamepad capabilities.
