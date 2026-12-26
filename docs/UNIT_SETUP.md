# Which screen a handheld has

RG34XX-SP units ship with one of two screens, and each needs its own display tree. A card
finds out once which one it is in, and its start file then names the right tree. No other
start asks, so the known screen costs nothing.

**State, 2026-12-24: written, off (`PANEL2 = 0` in [card.py](../tools/system/card.py)), in no build
and on no unit.** A, B and C all have the original screen. Not for build 20.
[What only a unit can show](#what-only-a-unit-can-show) decides when it goes on.
What is the same for every unit is hardcoded instead ([the rule](PROVISIONING.md#per-unit-initialization)),
and the RAM is found by the loader at every start ([one loader for both memory types](LPDDR3.md)).

## The two screens

| | Original | Revised |
| --- | --- | --- |
| Controller's ID | 305201 (NV3052C), read on A, B and C | Never read by us |
| Pin PE6 with its pull-up on | Low, says Anbernic's loader | High, says the same loader |
| Set-up commands | [ROCKNIX's file](https://github.com/ROCKNIX/distribution/tree/next/projects/ROCKNIX/packages/linux-firmware/kernel-firmware/extra-firmware/panels), 146 in Anbernic's loader, equal but for register 0x23 | ROCKNIX's `v2` file (since May 2026). Anbernic's loader of June 2026 sends the same, byte for byte |
| Picture | 60 Hz, and 120 Hz and console rates | 60 Hz only until someone watches more |

How we know, all from public files, checked on 2026-12-24:

- **Anbernic's own U-Boot tells them apart by PE6 alone.** We ran the three builds that
  [knulli-linux](https://github.com/knulli-cfw/knulli-linux/tree/main/package/boot/uboot-h700/rg34xx-sp) carries
  (April and December 2025, June 2026) in a CPU emulator and wrote down what they send for each level of the pin. Low has not changed.
  For high, the two builds of 2025 send commands for the screen of the RG34XX without a lid, and the one of 2026 those of the
  revised screen. So no third kind is likely in use in the SP.
- **ROCKNIX's v2 file lights a real screen of this kind**, in the Anbernic RG SP, a sister
  model: ROCKNIX uses the same file there, and
  [nerves_system_rgsp](https://github.com/kek/nerves_system_rgsp) shows it on a unit with mainline Linux.
- [New RG34XX-SP units stayed dark](https://github.com/knulli-cfw/distribution/issues/105) with systems that only knew the original.
- The two trees differ in one name, `anbernic,rg34xx-sp-v2-panel`, which picks the file of set-up
  commands. Both files are in our kernel already. In birdOS the shorter waits (`panel_early`) and the
  console rates apply to the original only.

## The start file is the answer

The loader reads one file before Linux, `extlinux/extlinux.conf` on BIRD. Its FDT line names
the display tree. So that file is the only place where the answer costs a start nothing.

A release for both screens signs two more files, in `update/`, which no start reads or hashes
unless it is the chosen one and which every installed updater already accepts:

| File in the release | What it is |
| --- | --- |
| `extlinux/extlinux.conf`, `dtb.img` | As today: the original screen |
| `update/panel2.conf` | The same start file, but its FDT line names `update/panel2.img` |
| `update/panel2.img` | The revised screen's tree |

The card's start file is a copy of one of the two, byte for byte. An added
[theme](FRONTENDS.md#choosing-one-and-keeping-it) changes its INITRD line only, as before.
[offline.py](../kernel/rocknix/provision/offline.py) refuses to sign a build where the two differ in anything but the tree.
TV output needs no tree of its own: a module switches it on in either one after the start.

| Step | What happens to the choice |
| --- | --- |
| First start of a fresh card | After the card is grown, `bird-rescue screen` asks. Revised: it copies the other start file and restarts once. The marker `bird-grow` goes last. No answer: the marker stays and the next start asks again |
| Update, Keep, go back, themes | The new start file is the one for the same screen. A build without it is refused before anything is written or deleted |
| Repair | Keeps it. With a torn start file the handheld's own repair asks the screen. The updater on a computer can't, and writes the original's |
| **A card moved to a handheld with the other screen** | Dark picture. **Power off, hold L2 and R2, power on**: before card mode shows anything it asks, copies the right file and restarts |

[bird-panel.h](../launcher/bird-panel.h) asks, inside [bird-rescue.c](../launcher/bird-rescue.c), so an
ordinary start loads none of it. ID 305201 means original. Any other answer, or a failed
read of a panel that is awake, *and* PE6 high means revised. Everything else changes nothing. The tree and the start archive are checked against the
signed description before the switch. Switching leaves an added theme, because it copies the signed file.

## Checks

Passed on 2026-12-24, all without a handheld:

- **Host:** the detector for every answer; switching both ways with a power cut at every change; update,
  go back, repair and themes on a card with the revised screen; a build without its tree; damaged trees; a signed
  pair that differs in more than the tree. (`./run-host-tests.sh panel rescue offline themes`)
- **Emulated card** (`ONLY=screens` in [check-rescue-guest.py](../tools/cloud/check-rescue-guest.py)): the shipped tools
  with real FAT32 and exFAT: first start in a revised unit, the start after it, a move to a unit with the original screen and back.
- **Emulated board** ([check-other-units.py](../tools/cloud/check-other-units.py)): our U-Boot proper starts Linux from
  either start file, with 2 GB, 1 GB and 512 MB, and Linux gets that tree, all of the RAM and an undamaged archive.
- Both trees rebuilt from source: the bytes [kernel.sh](../tools/system/kernel.sh) pins.

## What only a unit can show

On A, B or C, without risk to the unit (U1 and U2):

1. PE6 reads low there. It was read with the pin in another function so far.
2. Started with the revised tree chosen by hand, the ID still reads 305201 and L2 + R2 brings the
   picture back. **If it can't be read, the way out fails.** Try this before `PANEL2 = 1`.

On a unit with the revised screen, which nobody here has:

3. Its ID is not 305201, PE6 is high, and both can be read while the *original* tree is in use, as on a first start.
4. The picture is right: colours, no flicker, dim light, sleep and wake.
5. A new card finds it by itself.
6. Only after that, the shorter waits. A trial card starts with the long ones: 10 ms reset, 50 after it, 120 after the wake
   and 120 before the light. On the running handheld:

   ```sh
   cd /sys/module/panel_mipi/parameters && echo 5 >reset_ms && echo 20 >init_ms && echo 20 >light_ms
   ```

   Then switch the screen off and on ten times and look each time. The way on is the same as at a start, reset included. Any flash, stripe or
   wrong colour: `echo -1` into all three, or restart. The wait after the wake stays, so only one of the two 120 ms waits goes.
   This would show the picture 135 ms sooner (the sum of the waits). Then ten starts from memory with
   `panel_mipi.reset_ms=5 panel_mipi.init_ms=20 panel_mipi.light_ms=20` on the command line. Only then may the driver keep them.
   The panel's data sheet hasn't been checked for these times.

Two scripts for that day read a handheld and change nothing: [read-original.py](../tools/device/read-original.py)
the trees on a copy of its first card, [read-unit.sh](../tools/device/read-unit.sh) the running handheld over SSH.

## The RG SP, a sister without sticks

It has the RG34XX-SP's buttons, lid pin, second card slot and revised screen, the LPDDR3 memory with 1 GB, and no sticks. ROCKNIX's tree and
[nerves_system_rgsp](https://github.com/kek/nerves_system_rgsp), which runs on one, agree on that.

- **Tree:** [sun50i-h700-bird-rg-sp.dts](../tools/system/sun50i-h700-bird-rg-sp.dts), the revised one without the sticks' ADC. The kernel step
  builds it, no card carries it. Linux starts with it through our U-Boot on the emulated board with 1 GB.
- **Sticks:** without the ADC in its tree the pad driver keeps the four axes, at rest, and never reads them. So programs that look for
  this pad still find it. The RG34XX-SP pays one test when the pad is opened.
- **Open: how a card tells the two apart.** The screen, its name in Anbernic's trees (`rg34xxsp_v1` for both) and the pins
  are the same. The sticks' ADC readings are the first thing to compare on a unit. Until that is known, no card
  chooses this tree. `PANEL2 = 2` makes a trial card for an RG SP only: `update/rgsp.conf`
  and `update/rgsp.img` in place of the revised screen's two files, chosen by the same question.
- **No build without that tree goes on such a card.** The card's start file names it, and every update, repair and way back takes the file of
  the same name or refuses. One build can't carry both pairs until a card can tell the two handhelds apart.

## Rejected

- **Ask at each start**, in the loader or the driver: breaks the rule and costs every start.
- **One tree that drives both:** the driver would have to ask which it is.
- **A note on BIRD-DATA beside the start file** (the first design): two places can disagree, and
  the note only helped after a torn start file, where asking the screen is better.
- **PE6 alone, like Anbernic:** cheaper, but a wrong reading would turn a working screen dark. Both signs must agree.
