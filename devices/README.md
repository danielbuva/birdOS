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

## Compile-time sharing (host evidence)

The current RG35XX SP, RG35XX H and RG28XX generated contracts differ
only in model and DT/panel names; their declared 640×480 framebuffer
geometry and generated menu theme header bytes match. This does not make
unmeasured physical hardware facts interchangeable (especially the RG28XX
panel rotation and sticks). The original and CubeXX have different geometry.

The existing matched ARM64 V1 app build recipe has a separate
[AA2 cross-device gate](../kernel/rocknix/tests/test-cross-device-builds.py).
With the verified `BIRD_Q8_CC` toolchain it compiles all fifteen project
native app recipes for the three narrow contracts and compares every ELF
byte. Original 720×480 and CubeXX 720×720 comparison builds report changes
by linked section (address, size, and data bytes, including NOBITS memory).
Changed code bytes alone do not establish work or elapsed-time changes:
relocations, alignment and referenced data can move too. This compares
static comparison links, not full production providers or images, and no
program is executed. At the integration cutoff plus AA2, all 15 groups
passed (75 comparison links); one copy of the 15 narrow ELFs totals
11,120,248 bytes, versus 33,360,744 bytes for three duplicates. That is a
potential shared build/cache inventory, not a saving on an individual card.
Twelve of the 15 square builds have the same total file length as the
original while their linked sections differ, including BSS. Run:

```sh
python3 -B kernel/rocknix/tests/test-cross-device-builds.py
```

This evidence supports reusing identical app artifacts between verified
matching build contracts, not a runtime device detector or a single binary
with all panel layouts. A production artifact pool still needs matched
actual toolchain and dependency identity, and must retain per-device kernel,
panel revision and capability selection.

## Device specialization audit (AA1, AA5, AA7; analysis)

The source contracts currently override five or six of 78 rows. Treat the
inherited rows as build inputs, not evidence that each accessory or physical
revision was measured. The original app recipes keep the same compiled
layout and do not include the alternate theme headers. For the equal-width
contracts the generated theme headers are exactly 1,491 bytes and identical;
that is build-time duplication, not duplicated installed card content.

| Consumer | Source-verified finding | Decision / remaining evidence |
| --- | --- | --- |
| App kit and native launcher | Geometry is selected through the compiled header, rather than a runtime device switch. The original executable still uses its own facts. | Use the AA2 exact linked identity gate. Share identical artifacts only with matched dependencies and flags; do not introduce runtime layout branching. |
| [PPSSPP build](../tools/system/providers.sh) | Alternate panel branch currently accepts 640 width only and substitutes the desktop width. | Needs separate matched provider build for CubeXX and both dimensions. No claim of square readiness, no provider change yet. |
| [PortMaster build](../tools/system/install-providers.sh) | All selected alternate panels are currently described as RG35XX SP, with 640×480 and no analog sticks. | The contract supplies named model and geometry but not verified stick capabilities. Keep this separate from accurate shell model labeling; review actual per-device capability before advertising/filtering software. |
| [Kernel firmware selection](../tools/system/kernel.sh) | Source recipe retains the two original panel firmware files as well as selected alternate panel assets. | Needs kernel owner review; keep genuine revision alternatives. No actual SYSTEM manifest or physical panel proof, so no deletion or size-savings claim. |
| [About screen](../tools/system/bird-about.h) | The 640-width branch assumes a 3.5-inch diagonal, and square simply falls through the original model path. | Physical diagonal and rotation are not implied by pixels. Correct the consuming UI from verified contract facts only; retain original known revision aliases. |

The original/default generated header and all four alternate header checks
pass on Linux. Reproduce with:

```sh
python3 -B generate-device-contract.py bird-device-contract.tsv launcher/bird-device-contract.h --check
for d in rg35xxsp rg35xxh rg28xx rgcubexx; do python3 -B tools/device/screen.py --check "$d"; done
```

No production image was assembled.
App-kit fallback framebuffer path, internal pad name, preferred event and
scan bounds now consume existing compiled device facts, preserving name
verification and ordinary fallback. The [actual kit host fixture](../kernel/rocknix/tests/test-kit-device-contract.py)
checks original and fictional generated facts against in-memory device-name
records, never actual system nodes. Both the old V1 and AA2 comparison
outputs (including all 15 narrow group digests) stayed byte-identical before
and after this change on the current five contracts. No device work or
latency change claimed.

No base dependency can be removed from these source comparisons alone;
actual per-device file/ELF manifests and ordinary accessory/recovery tests
are the next evidence for such a decision.

## A card build

`BIRD_DEVICE=rg35xxsp` goes to the `kernel`, `apps`, `dsperate`, `providers` (or
`native-apps` for `system-native`), system image (such as
`system-full`) and `boot-test` steps of `tools/system/build.sh`
and to the `start` step and the signing of the card files. Build the menu hosts
and the system image for the same panel. They share the menu and video buffers.
A card signed with a key made for that device alone refuses every RG34XX-SP update.
The shell compatibility environment's QUIRK_DEVICE is now emitted from
that same generated contract's BIRD_DEVICE_MODEL at composition time, as
native bird-run does at compile time. No runtime device lookup is needed;
the original and RG35XX SP exports are byte-for-byte unchanged. The
[positive host check](../kernel/rocknix/tests/test-console-device-model.py)
exercises all five source contracts; it does not establish provider or
physical-device compatibility.

The locked part of the loader is the same on both. The card's `START`, built with `BIRD_DEVICE`, takes
the memory size from the header the first loader stage fills, runs only with exactly 1 GB and tells
Linux that much. Without it, or with a `START` for 2 GB, U-Boot starts the card, which is slower
([when U-Boot starts instead](../kernel/bird-boot/README.md#when-u-boot-starts-instead)).

To look at it without a handheld, `tools/cloud/check-loader-build.py --card IMAGE --release NAME
--ram 1024 --memory FILE` starts the image and keeps the memory and the display's registers.

**Sticks.** The RG35XX SP has none, but the upstream tree names their input. The card build takes `io-channels` out of
its tree (`no_sticks` in `tools/system/card.py`), or the empty input reads as a right stick held part way up.
