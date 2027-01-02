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

## Compile-time sharing (host evidence, pre-consolidation AA2)

At the AA2 comparison revision, RG35XX SP, RG35XX H and RG28XX generated contracts differ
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

### After owner consolidation (AA2 / AG6)

**Host compile/link, January 1, integrated main `11c4929f`.** The SP now
declares `BIRD_DEVICE_NO_STICKS` and `BIRD_DEVICE_MENU_M`, so its kit
correctly has different compiled functionality despite the same geometry.
The historical three-way identity assumption no longer applies. The strict
gate now checks exact H/28 equivalence on all facts except the three
model/DT/panel strings, and compares the real SP against an original
label-only control with the same SP capability definitions. The two
additional SP facts are explicitly checked, not silently ignored.

90 matched ARM64 comparison links: all 15 H/28 groups and all 15 SP
label-control groups are byte-identical; SP and H/28 remain deliberately
separate built artifacts. One copy of the H/28 apps totals 11,099,832
ELF bytes, and one SP set totals 11,113,016 bytes (13,184 more in these
comparison binaries). Original and square controls still report section
address/size/content differences. The default-v-explicit canonical
contract check also passed 16 program pairs; input tester output was
identical but both builds still hit its existing size gate. No ceiling
was raised; its owner must resolve that separate gate. Real panels,
installed manifests and provider SDK compatibility remain unverified.

## Device specialization audit (AA1, AA5, AA7; pre-consolidation analysis)

The audited source contracts override five or six of 78 rows at that revision. Recheck these facts after the owner’s consolidation. Treat the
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
records, never actual system nodes. At the AA3b comparison revision, both the old V1 and AA2 comparison
outputs (including all 15 narrow group digests) stayed byte-identical before
and after this change on the current five contracts. No device work or
latency change claimed.

No base dependency can be removed from these source comparisons alone;
actual per-device file/ELF manifests and ordinary accessory/recovery tests
are the next evidence for such a decision.

## A card build

`BIRD_DEVICE=rg35xxsp` goes to the `kernel`, `apps`, `dsperate`, `providers` (or
`native-apps` for `system-native`), `saves`, system image (such as
`system-full`) and `boot-test` steps of `tools/system/build.sh`
and to the `start` step and the signing of the card files. Use it for the
[Welcome start program](../apps/welcome/start/build.sh) too. Build the menu hosts
and the system image for the same panel. They share the menu and video buffers.
A card signed with a key made for that device alone refuses every RG34XX-SP update.
The shell compatibility environment's QUIRK_DEVICE is now emitted from
that same generated contract's BIRD_DEVICE_MODEL at composition time, as
native bird-run does at compile time. No runtime device lookup is needed;
the original and RG35XX SP exports are byte-for-byte unchanged. The
[positive host check](../kernel/rocknix/tests/test-console-device-model.py)
exercises all five source contracts; it does not establish provider or
physical-device compatibility.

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
