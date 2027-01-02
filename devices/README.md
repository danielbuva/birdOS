# Handheld build contracts

One source revision produces dedicated builds for two development targets.
The base RG34XX-SP uses [the full contract](../bird-device-contract.tsv)
directly. It has a 720 × 480 panel and two sticks. The RG35XX SP build
uses its 640 × 480 panel, a 1 GiB handoff and the pad without sticks.
A shared component receives its target at compile time. The default
binary never needs to enumerate models or load another panel's artwork.

The shell profile and native launcher use the same model name.
The builder writes `QUIRK_DEVICE` from the selected contract's
`BIRD_DEVICE_MODEL`. The [profile check](../kernel/rocknix/tests/test-console-device-model.py)
covers all five contracts. Matching these exports alone cannot qualify a port.

A folder describes differences from the base. Check its state before using it.
The existence of a contract or a compiling menu alone does not qualify a port.

- `device.tsv`: only the lines of the contract that differ.
- `bird-device-contract.h`, `theme.generated.h`: made by `tools/device/screen.py`, which also
  writes the menu's background picture (`--base`). Build the menu with
  `-DBIRD_CONTRACT_HEADER='"../devices/NAME/bird-device-contract.h"'` and
  `-DBIRD_THEME_HEADER='"../devices/NAME/theme.generated.h"'`.

An app built on the [kit](../apps/kit/README.md) takes the screen's size from the same header:
build it with `BIRD_DEVICE=NAME CC=$PWD/tools/device/cc.sh`. The kit's title, lists, boxes and
keyboard follow the width. An app that positions its own controls must leave room for them
on each panel.

The 640 × 480 layout keeps the height and uses a narrower center region.

| Folder | State |
| --- | --- |
| `rg28xx` | Kernel tree, panel file and names only. The panel is 480x640, mounted sideways, and nothing turns the picture: the menu and apps built at 640x480 can't show, and no card is composed. |
| `rg35xxh` | The build switch only: menu, apps, kernel tree. No `START` (U-Boot starts the card). Panel, memory and sticks are unread. No card was made. |
| `rgcubexx` | The build switch only: a 720x720 menu (longer box, picture mirrored above and below), kit apps, kernel tree. No `START`. Apps that place things themselves and the game picture are unchecked. No card was made. |
| `rg35xxsp` | Development target with 1 GB and a 640x480 screen. The menu, app kit, game overlays and update screens use the narrow panel. [Covers and clips](../docs/SCRAPER.md) fit in 208 pixels beside the list. The menu can still read wider artwork from an existing library. |

The RG35XX SP comes with two different panels. The tree and panel file for the second one
(`rg35xx-sp-v2-panel`) have the timings of the stock system on the unit that was read:
24 MHz, 720 x 560 total. The first one's are 800 x 500.

On the second panel, `START` releases reset. With a valid timestamp Linux
counts that elapsed time toward the first 50 ms, wakes the panel and allows
40 ms before the display-on command. DRM can turn the backlight on after a
further 20 ms. The driver uses the panel's usual delays for a full reset
without that handoff. [Boot measurements](../DEV_WORKFLOW.md) distinguish
the display-on command from the end of the backlight wait.

## A card build

`BIRD_DEVICE=rg35xxsp` goes to the `kernel`, `apps`, `dsperate`, `providers` (or
`native-apps` for `system-native`), `saves`, system image (such as
`system-full`) and `boot-test` steps of `tools/system/build.sh`
and to the `start` step and the signing of the card files. Use it for the
[Welcome start program](../apps/welcome/start/build.sh) too. Build the menu hosts
and the system image for the same panel. They share the menu and video buffers.
A card signed with a key made for that device alone refuses every RG34XX-SP update.

The two development targets use the same validated raw loader. The card's `START`, built with `BIRD_DEVICE`, takes
the memory size from the header the first loader stage fills, runs only with exactly 1 GB and tells
Linux that much. Without it, or with a `START` for 2 GB, U-Boot starts the card, which is slower
([when U-Boot starts instead](../kernel/bird-boot/README.md#when-u-boot-starts-instead)).

To look at it without a handheld, `tools/cloud/check-loader-build.py --card IMAGE --release NAME
--ram 1024 --memory FILE` starts the image and keeps the memory and the display's registers.

**Sticks.** The RG35XX SP has none, but the upstream tree names their input. The card build takes `io-channels` out of
its tree (`no_sticks` in `tools/system/card.py`), or the empty input reads as a right stick held part way up.
The generated header tells the kernel to leave both stick switches alone. The tree names those pins
even though the SP has no switches. Stray edges there can cancel a press of Menu. The driver still
advertises all 17 buttons and four axes so games recognize the pad. The tester asks for the 15 physical
buttons and skips stick directions.
[Menu + X](../docs/DPAD_STICK.md) lets the D-pad serve as a left stick in games,
apps and picture in picture. Lists and text entry keep the usual directions.
