# Deep sleep through TF-A's SRAM suspend stub

**Proposed, 2026-12-22. Source and host only.** Nothing here is on a card or
in a loader, and no build input changed. Written against `9992ab7`. "Host" means built on
an x86-64 Ubuntu 24.04 machine with Ubuntu's `aarch64-linux-gnu-gcc` 13.3, not
the pinned birdOS toolchain, so sizes are close and hashes aren't comparable.

## What it is

ROCKNIX's H700 build carries a TF-A v2.12.0 patch,
`packages/tools/atf/patches/H700/001-allwinner-h616-psci-system-suspend.patch`
(by kailashrs), plus a small program,
[h700-suspend-stub](https://github.com/MagnominusGit/h700-suspend-stub)
(GPL-2.0-or-later, commit `712653d1`, the one ROCKNIX pins). Together they
give the H616/H700 a real PSCI `SYSTEM_SUSPEND`:

1. Linux asks for suspend-to-RAM ("deep"). BL31 copies the stub into SRAM A1
   (0x20000, 32 KiB), turns the MMU off and jumps to it.
2. The stub puts DRAM into self-refresh, gates clocks and waits in WFI.
3. Any interrupt left enabled in the GIC ends the WFI. The stub restores
   clocks, re-runs U-Boot's own H616 DRAM init in resume mode (no SDRAM
   reset, contents kept), and jumps back to BL31's warm entry.

One BL31 carries one stub per memory type. At boot BL31 reads the DRAM
controller's type (MSTR) and the PLL_DDR0 multiplier and enables suspend only
if a stub matches both. With no match it keeps today's behaviour.

Why birdOS needs it: [DEV_PLAN](../DEV_PLAN.md) item 10 lists deep sleep as unproven, and
[SOURCE_SYSTEM_HANDOFF](SOURCE_SYSTEM_HANDOFF.md) records that C shows only `s2idle` under `mem_sleep`.
That is what TF-A v2.12.0 without this patch reports. The kernel-side
suspend patches (ROCKNIX 0159–0166) were replayed on 7.3.10 in task 22, but
they are the other half; without the BL31 change, Linux never gets "deep".

## Host results (done)

| Check | Result |
| --- | --- |
| ROCKNIX's 0001 DRAM patch vs birdOS's `0001-rocknix-dram_sun50i_h616.patch` | Byte-identical |
| TF-A v2.12.0 + birdOS's `000-use-gcc-for-asm` + ROCKNIX `001` suspend patch | Applies with `--fuzz=0` |
| Stub's `dram-resume.patch` on U-Boot v2026.01 + 0001 | Applies; both stubs build |
| LPDDR4 stub (from `base.config`) | 18,888 bytes, key `type 8 @ 672 MHz` |
| LPDDR3 stub (from 0110's `lpddr3_para` values) | 18,872 bytes, key `type 7 @ 672 MHz` |
| Stub fits SRAM A1 | Yes: TF-A allows 24 KiB (32 KiB minus 8 KiB for stack and BSS) |
| BL31 without / with suspend, same host compiler | 45,161 / 86,121 bytes (+40,960) |
| BL31 limit (`SUNXI_BL31_IN_DRAM`, 0x40000000 + 0x40000) | 256 KiB, so it fits |

Expect birdOS's 41,065-byte BL31 ([COMPOSITION_REPRODUCIBILITY](COMPOSITION_REPRODUCIBILITY.md)) to grow by
about 41 KB, and the loader from 474,169 bytes to roughly 515 KB, still far
inside the 8 KiB–16 MiB loader area. SPL reads that much more of the FIT on
every boot, so measure it (step 6).

**Pitfall found:** the stub's Makefile takes the memory type from the *first*
`CONFIG_SUNXI_DRAM_H616_*` string in the defconfig. birdOS's `base.config` is
a full `.config`, and its `# CONFIG_SUNXI_DRAM_H616_LPDDR3 is not set` line
comes first, so both stubs silently built as LPDDR3. Strip comment lines
first (`grep -v '^#'`). ROCKNIX doesn't hit this because its defconfigs are
minimal. Add ROCKNIX's guard too: refuse two stubs with the same type and
clock key, since BL31 couldn't tell them apart.

**Why the stubs match birdOS's SPL:** 0110 picks LPDDR3 or LPDDR4 at run time
from the PH6 strap, but the values it uses are the same as building per type:
LPDDR4 from `base.config`; LPDDR3 `dx_odt 0x06060606, dx_dri 0x0d0d0d0d,
ca_dri 0x1919, odt_en 0x9988eeee, tpr6 0x2fb08080, tpr10 0x402f4489,
tpr11 0x10121013, tpr12 0x0d0e0d0e`, both at 672 MHz. Those equal ROCKNIX's
`anbernic_rg35xx_h700_lpddr3_defconfig`. 0110's two `phy_init` tables equal
upstream's `PHY_ADDR_MAP_1` tables, and `h616_lpddr3_set_timing_params` is
upstream's `h616_lpddr3.c` renamed. So the stubs can be built from U-Boot
v2026.01 + 0001 with two small per-type defconfigs, without 0110. If 0110
ever changes a DRAM value, the LPDDR3 defconfig must change with it; a host
test that compares the two would catch drift. [LPDDR3](LPDDR3.md) (23a93b2)
notes that boot0 trains tpr11 and tpr12 while mainline applies them as fixed
delays; if those values are ever revisited, the LPDDR3 stub follows.

## Steps

Each step names who usually does that kind of work in birdOS. A new loader
digest is dani's decision ([uboot-fast](../kernel/uboot-fast/README.md)).

1. **Source pins (host).** Add the stub tarball and its SHA-256
   (`3698da9a…f4616`, as ROCKNIX pins it) to `tools/system/boot.sources`, and
   the ROCKNIX `001` TF-A patch with its digest next to the `000` patch in
   `tools/system/firmware.sh`. Record the stub's GPL-2.0-or-later licence in
   the task 42 source and licence inventory.
2. **Stub build (host).** In `firmware.sh`, after the U-Boot tree has 0001 and
   before TF-A: write `lpddr4.config` (`base.config` without `#` lines) and
   `lpddr3.config` (same, switched to `CONFIG_SUNXI_DRAM_H616_LPDDR3=y` with
   the values above), then run the stub's Makefile once per type. Check the
   two keys differ.
3. **BL31 (host).** Build with
   `SUNXI_SYSTEM_SUSPEND=1 SUNXI_SUSPEND_STUB=…lpddr4.bin SUNXI_SUSPEND_STUB2=…lpddr3.bin`.
   Two clean builds must match (as in task 6), and the result gets a new
   expected digest in COMPOSITION_REPRODUCIBILITY.
4. **Consider LPDDR4 only at first.** dani has only 2 GB LPDDR4 units, so the
   LPDDR3 stub can't be tested. Shipping only the LPDDR4 stub leaves LPDDR3
   units on software standby (BL31 finds no match and disables suspend),
   which is safer than an untested resume path. Add the LPDDR3 stub once an
   LPDDR3 unit can check it.
5. **Loader candidate (Mac, dani's decision).** `jump/build.sh` checks the
   control BL31 against `431009313966…`; a candidate needs the new BL31 and
   a new expected digest, then the updater and card image must accept the
   new loader. For the first boots, `firmware/bird-fel.sh boot LOADER`
   ([FEL](FEL.md), 9992ab7) starts the candidate from RAM without writing
   the card. `kernel/uboot-fast/check/fel-image.py` must accept the larger
   FIT first. Only then write it with `bird-uboot-flash.sh` under the usual
   rules (SID/CID match, strap check, 16 MiB read twice, first stage last).
6. **Boot cost (device).** `bird-bench.py boot -n 20 --clock` before and after.
   The only expected change is SPL reading about 41 KB more of the FIT.
7. **Kernel (source, then device).** The 7.0.11 config already has
   `CONFIG_SUSPEND`, `CONFIG_PM_SLEEP` and `CONFIG_ARM_PSCI_FW`, so Linux
   should list `deep` in `/sys/power/mem_sleep` once BL31 offers it; that is
   the first device check. Start with today's kernel. If the screen, sound
   or second card slot don't come back, port in this order: 0161 and 0162
   (display pipeline and LCD pads across suspend), 0163 (codec and
   amplifier), 0158 (second SD slot's DATA0 after resume), 0157 (power key
   press that woke the system). All five were measured on an RG34XX SP in
   ROCKNIX; task 22 shows they apply on 7.3.10 after the display rebase.
8. **Wake sources (device).** Only interrupts marked for wake stay enabled.
   The installed DT already marks the lid. Put any new wake-source
   properties in their own overlay, separate from `cpu-cooling.dtso`. Check each separately: lid,
   power key (AXP717 through the NMI controller), USB plug, RTC alarm. The
   stub writes the waking interrupt number to RTC + 0x110 and its last stage
   to RTC + 0x10c; reading them from Linux after resume, or after a reboot
   if resume fails, tells which source fired and where it stopped. The
   crash log uses a RAM window at 0x58000000, so the two don't collide.
9. **bird-standby (proposal for whoever owns power).** Today's standby is
   software only: freeze the foreground, blank, park CPUs, mute. Two things
   stop running in deep sleep and need a plan:
   - the timed shutdown and the charge-cap policy (every 10 s on a cable).
     Either set an RTC wake alarm for each, or stay in software standby while
     on USB power so the 70% cap still holds.
   - wake latency. Resume re-runs DRAM init, which software standby never
     does. Measure lid-open to first frame for both. If deep sleep is slower,
     keep software standby for the first minutes and go deep after a
     timeout, the way stock firmware moves to its deeper standby.
   Write `mem` to `/sys/power/state` only when `mem_sleep` lists `deep`, so
   units without a matching stub fall back to today's path.
10. **Acceptance (device, physical).** On B, then A, not C: CLAUDE.md keeps
    system sleep off C until its restart is explained. On B: 50 lid cycles of 10 s and
    5 of at least 1 h; memory copy check after resume (as in LPDDR3.md);
    training record after resume within the existing one-step `gate` rule;
    standby current against software standby; saves and a game resumed
    through deep sleep; then repeat on the other LPDDR4 units.

## Where this overlaps other work

| Other work | Shared files or decisions | Suggested order |
| --- | --- | --- |
| Dot's board, issue #5 | Tasks 5/6 (TF-A and U-Boot builds and their reproducibility record), task 36 (card image with a loader parameter), task 42 (licence inventory needs the GPL stub), task 45 (a second DTB: wake-source changes must land in both trees). | Steps 1–3 fit Dot's lane (host builds and tests). Device steps stay with the Mac queue. |
| 1 GB LPDDR3 units ([LPDDR3](LPDDR3.md), 23a93b2) | Same `kernel/uboot-fast` inputs. 23a93b2 keeps the loader; the LPDDR3 stub must track 0110's `lpddr3_para`. | If a new loader comes for LPDDR3, fold the stub into the same digest so units are written once. |
| USB recovery ([FEL](FEL.md), 9992ab7) | `fel-image.py` checks loader placement; a bigger BL31 changes the FIT layout it checks. | Already on main: use `bird-fel.sh boot` for the first candidate boots (step 5). FEL entry on the RG34XX-SP is still unverified. |
| CPU cooling (f7158aa) | Device-tree overlays in `kernel.sh`: `cpu-cooling.dtso` is now the last one. | Keep wake-source edits in a separate overlay. |
| GBA panel refresh (8ffb93d, 3156d39) | Panel timing files; 0161/0162 would touch the display driver's suspend paths only. | Either order; check the 59.7275 Hz record still applies after a resume. |
| Dolphin note (aa3e59c) | None. | — |

## Open questions

- Whether the stub's SRAM A1 use clashes with anything birdOS keeps there
  after boot. TF-A's own comment says A1 is unused once BL31 runs from DRAM,
  and birdOS's BL31 is at 0x40000000, but I didn't trace every runtime user.
- Whether BL31's `LOG_LEVEL=20` messages on each suspend and resume cost
  time with birdOS's silent console. Keep them for the first trials.
- The stub is GPL-2.0-or-later inside a BSD-3-Clause BL31 inside birdOS's
  MIT tree. Shipping it means shipping its source with the release (task 42
  and DEV_PLAN item 8 make licensing dani's call).

## Host build script used for the table

```sh
# Inputs: U-Boot v2026.01, TF-A v2.12.0, h700-suspend-stub 712653d1, birdOS 394ff33,
# ROCKNIX's two TF-A patches. CROSS_COMPILE=aarch64-linux-gnu-
patch -d uboot -p1 --fuzz=0 < birdos/kernel/uboot-fast/patches/0001-rocknix-dram_sun50i_h616.patch
patch -d atf -p1 --fuzz=0 < 000-use-gcc-for-asm.patch
patch -d atf -p1 --fuzz=0 < 001-allwinner-h616-psci-system-suspend.patch
grep -v '^#' birdos/kernel/uboot-fast/base.config > lpddr4.config
# lpddr3.config: the same, with H616_LPDDR3=y and the eight values listed above
for t in lpddr4 lpddr3; do
  mkdir -p build-$t
  make -C build-$t -f "$PWD/stub/Makefile" SRC_DIR="$PWD/stub" UBOOT_DIR="$PWD/uboot" \
    ATF_DIR="$PWD/atf" DEFCONFIG="$PWD/$t.config" OUT=suspend_stub_$t.bin CROSS_COMPILE=$CROSS_COMPILE
done
make -C atf CC=${CROSS_COMPILE}gcc PLAT=sun50i_h616 BUILD_STRING=birdos LOG_LEVEL=20 \
  SUNXI_SYSTEM_SUSPEND=1 SUNXI_SUSPEND_STUB="$PWD/stub/suspend_stub_lpddr4.bin" \
  SUNXI_SUSPEND_STUB2="$PWD/stub/suspend_stub_lpddr3.bin" bl31
```
