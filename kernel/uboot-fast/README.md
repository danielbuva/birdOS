# The birdOS loader

## Which loader is on a card

The [image and update rules](../rocknix/provision/offline.py) identify the raw
loader by size and digest. New cards use `bceb0b64`, 939,008 bytes at byte
8192. The updater also recognizes `87feeab5` of the same size. An ordinary
update leaves those bytes alone. The replaceable `START` belongs to a
particular system build. Neither a successful replay nor a new `START`
qualifies a change to the raw loader.

For exact reproduction use the corresponding loader source supplied with the
image. The recipes below also describe older links and individual experiments.
The linked replay needs the matching package and symbol files. With the
`bceb0b64` link run

```sh
python3 -B kernel/uboot-fast/check/spl-read.py --linked --status-retry --linux-dtb "$DTB" "$PACKAGE"
```

The replay binds the ELF to the actual first stage, checks the full BL31
digest including its power-off handler, and checks the earlier transformations
against their reference images. It exercises the card interface in emulation.
Keep power-off and cold-start measurements on hardware separate.

## Earlier reference

`fe50103b9e5451875f488a170a6508d8683b6801301a00d545133c8c8c7ebafe`,
474,169 bytes, is the historical comparison for the following measurements.
[LPDDR3](../../docs/LPDDR3.md) says which units run it and what was
measured. The [boot contract](../../docs/BOOT_CONTRACT.md) owns addresses,
limits and open decisions. Earlier loaders, their builders and their
measurements are in Git up to `36a9702`.

## What it is made of

U-Boot v2026.01 for the H700, BL31 from TF-A, no serial output.

| Part | Source |
| --- | --- |
| Base | ROCKNIX's DRAM patch [0001](patches/0001-rocknix-dram_sun50i_h616.patch) and [base.config](base.config) |
| First stage | [0110](optional/0110-lpddr3-strap.patch) picks LPDDR3 or LPDDR4 from the board's strap, [0103](optional/0103-quiet-spl.patch) removes its serial messages |
| Kernel decode | [0104](optional/0104-direct-lz4.patch) decodes to the final address without a copy, [0105](optional/0105-headroom.patch) checks input and output bounds |
| Boot timestamps | [0002](patches/0002-bird-direct-booti-and-boot-ticks.patch), [0106](optional/0106-inline-detail.patch) and [0107](optional/0107-init-detail.patch), read by `bird-bench.py boot` |
| Everything else | [jump/patches](jump/README.md#patches): early caches, overlapped reads and decode, CPU clock, [safe mode](jump/README.md#safe-mode) |

BL31 and the reference first stage are ROCKNIX 20260701's own. The build makes
both from the pinned archives and stops unless they match that release byte
for byte (`43100931…`, 41,065 bytes, and `0bef5378…`, 40,960 bytes).

## Build

On the Mac, with Docker. The inputs, each checked by digest or name:

| Input | Where it comes from |
| --- | --- |
| U-Boot and TF-A archives | `composition/boot`, downloaded by `tools/system/build.sh fetch-boot` |
| ROCKNIX's patch archive | `composition/patches.tgz` |
| Container | `ghcr.io/rocknix/rocknix-build`, pinned by digest in the script |
| Compiler | ROCKNIX's own toolchain in `kernel/work/reusable/rocknix-uboot-toolchain-20260701.sparseimage`, attached with `hdiutil attach`. It is not in the repository, so keep it. Without it, ROCKNIX's `toolchain` package at `3e4ee5852e` has to be built again |


```sh
OUT=$PWD/kernel/work/loader/build sh kernel/uboot-fast/jump/build.sh \
    loader=harness-watchdog,ticks,early-caches-ticks,early-bisect-b,early-window-console,jump-tick,jump-detail,cleanup-order,stream,stream-zstd,stream-defer,blkcache-keep,cfg:CONFIG_SILENT_CONSOLE=y,cfg:CONFIG_SILENT_U_BOOT_ONLY=y,env:silent=1,cfg:CONFIG_ZSTD=y,cfg:CONFIG_ZSTD_LIB_MINIFY=n,cpu-clock,card-quick,safe,package,0110,0103
shasum -a 256 kernel/work/loader/build/loader/loader.bin
```

The build adds 0110 and 0103 to the reference first stage. A changed digest is a new loader, and that is the owner's
decision. Keep the current file at `kernel/work/loader/loader.bin`, where the
image builder and the tests look for it. It is not in Git, because this build
gives the same file again (checked 2026-12-22).

Checks without a device:

```sh
python3 -B kernel/uboot-fast/check/spl-read.py kernel/work/loader/loader.bin
python3 -B kernel/uboot-fast/check/fel-image.py kernel/work/loader/loader.bin
./run-host-tests.sh uboot fixed-xor stream lpddr3
```

[tools/system/firmware.sh](../../tools/system/firmware.sh) separately builds
the plain decoder from source for the [guest check](test-direct.sh).

[sleep/build.sh](sleep/build.sh) builds a BL31 that offers
[deep sleep](../../docs/DEEP_SLEEP.md). The item `sleep` of `jump/build.sh`
puts it into a loader. That is a proposal: the build above does not use it.
[idle/build.sh](idle/build.sh) adds [idle cores that power down](../../docs/IDLE_POWER.md#the-firmware)
to that BL31, at the same size, also as a proposal.

The item `fit-direct` is a second proposal, independent of it: the first stage
reads BL31 and U-Boot proper straight to their address instead of copying them
byte by byte. See [a faster loader start](../../docs/LOADER_START.md).

For first-stage experiments, use
`spl:NAME` with `package` to apply `jump/patches/NAME.patch` to the SPL
after 0110 and 0103. Unprefixed patch names still target proper. Each
package includes the matching `spl.elf`. Keep the first build unchanged
as a reference. To check a package that adds `spl:twsi-reset-2ms` against
that reference, use the two output directories with Python's Unicorn
and either LLVM's `nm` and `objcopy` or the corresponding AArch64
binutils. On the Mac, set `CROSS_COMPILE=/opt/homebrew/opt/llvm/bin/llvm-`
in the environment for this check.

```sh
python3 -B kernel/uboot-fast/check/spl-dram.py --compare "$REFERENCE" "$CANDIDATE"
```

To run all the way from `_main` through the linked Sunxi MMC driver in
the accepted package or a `fit-direct` package, use the same tools.
This checks the command and
register traffic, simulated faults and firmware placement. Packages with
`spl:card-icache` also run the linked wrapper in a Cortex-A53 EL3 guest
using clang, ld.lld and qemu-system-aarch64. The ordinary QEMU check
above still requires the accepted SPL.

```sh
python3 -B kernel/uboot-fast/check/spl-read.py --linked "$CANDIDATE"
```

For the [A53 work comparison](../../tools/a53/README.md#split-u-boot-text)
keep both package directories until the report has run.

For `spl:card-idma`, the linked check also decodes the actual MMC0
descriptor chains. It verifies destinations and word addresses before
each transfer, watches for CPU access to a live buffer, then checks
placement and completion. Injected errors cover setup, transfer, shutdown
and a single retry through the FIFO, including changed media and a failed
reset.

`spl:quiet-spl` leaves out the first stage's banner. Error messages stay.

The `quiet-bl31` package item requires the same freshly rebuilt,
byte-verified TF-A as the accepted loader. It suppresses the four normal
boot notices in a separate copy. It cannot be used with `sleep`.
The package includes `bl31-reference.elf` so the linked check can bind
the four changes to the original symbols and compare the PSCI handlers.
The [BL31 check](check/bl31.py) also runs the linked console code with
and without a valid control DTB. With the tree present it checks that
both runtime fixups yield identical packed trees under the same modeled
L2 geometry.

`restart-bl31` goes after it. BL31 ends every restart by shortening the
watchdog to 0.5 s, but never reloads its count as Linux and U-Boot do. With a
watchdog already running, that can miss and leave the unit dark until the reset
button is pressed. The [patch](jump/patches/restart-bl31.py) adds the reload in
place of the message after a failed reset. [The check](check/bl31_restart.py)
runs both versions against two models of the timer. A behaved
like the one that misses (measured).

For the legacy SPL, put `spl:card-waits` after `spl:card-idma`.
This leaves proper's separate `card-quick` item in place. The linked
[card scripts](check/spl_waits.py) check the first setup and the original
waits on retry, including re-identification during DMA recovery.

`spl:card-25mhz` goes after `spl:card-waits` and is in no loader. The first setup leaves
400 kHz for 25 MHz once the card has its address (CMD3), where the SD rules allow it.
Every answer after that carries a CRC. The first wrong or missing one ends the attempt,
and the second one runs at 400 kHz with the full waits, as before. The linked check then
reads the clock of every command and breaks each one after CMD3 in turn: wrong CRC, no
answer, bad end, and for the three with data also a bad start, bad data and none, always
with noise as the content. **Not covered:** an answer that is wrong and still has a right
CRC. The capacity is the only such answer that matters, and its CRC finds every error of
up to three bits.

`spl:card-session` follows `spl:card-waits` in the current link. The boot ROM leaves its card
selected; the first stage copies the ROM's two words about it before anything else, asks the card to
confirm them and sets it up from there, without CMD0 or the power-up wait
([why and what it saves](../../docs/BOOT_ROM.md#keep-the-roms-card-session)). The linked check then
[exercises hand-overs](check/spl_session.py) including the card as the ROM leaves it, every other state, and
failures of each command. With `--status-retry`, only an isolated command CRC
indication on an otherwise ready card earns a second status request. A second
error, silence or a combined error requires a fresh setup. The original
status remains available for diagnosis.

`spl:stage-watchdog` follows it. The 16 s watchdog then runs from the first stage's
first lines at every start from a card, so a hang there or in BL31 restarts the chip. The stage counts the starts in a row that ended before bird-boot in a clock chip's
word of its own (`0x07000104`), which bird-boot clears. After three, the next start clears the word and
stops with the power light blinking, so a fault that lasts does not restart for ever and a person sees it. The next switch-on
tries again. Only a clock chip that doesn't take the cleared word leads to a start without the watchdog. A start over USB is
not watched. The linked check has a hand-over for each of these.

`spl:silent` leaves the serial port driver and every text out of the first stage, 5.4 KB
([silent.config](jump/patches/silent.config)). This is in the current link. A dead start then says nothing on the serial pads,
the notes in on-chip memory stay.

`spl:fixed-places` follows `spl:card-session`. The first stage reads BL31, then bird-boot with its
tree, from sectors that [package.py](../bird-boot/package.py) writes into the finished file, and no image format any more.
Without package.py's numbers it starts nothing. The package keeps its image format for the tools that read it on a computer.

`spl:second-copy` follows it. BL31 or bird-boot's piece that can't be read, the driver's own retry included,
is read from the loader's other copy, 496 sectors on or back, and taken only if its CRC-32 is the one this first stage was packed
with. Without such a copy it stops as before. **After a start that did not finish** the checksums of the copy read first are compared too, so
wrong bytes that the card called right cost one failed start, not every one. An ordinary start doesn't pay for that. The linked check
reads each piece from a good, a missing, an unreadable and a damaged copy, and with wrong bytes at a first and at a later start.

`spl:opening` follows `spl:stage-watchdog` and `spl:card-idma`. `program-bl31` follows `restart-bl31`. Both are [ways in for a build's own deep sleep](../../docs/LOADER_LOCK.md#deep-sleep-what-it-really-costs) and hold no sleep code.
[spl_opening.py](check/spl_opening.py) and [bl31_program.py](check/bl31_program.py) check them, the second also alone:
`python3 -B kernel/uboot-fast/check/bl31_program.py bl31-reference.elf`.

### Does the ROM's time follow the first stage's length?

A smaller first stage is a rewrite, so ask first. [rom-length.py](check/rom-length.py) makes
the one file that answers it: the same loader with 8 KB of zeros after the first
stage, which the ROM has to read too. Two header words change, length and checksum. The package
moves 8 KB, U-Boot behind `bird-boot` stays at its sector.

```sh
python3 -B kernel/uboot-fast/check/rom-length.py LOADER 49152 OUTPUT
```

Take the loader that is on the card at the time as LOADER. The linked check runs OUTPUT when an empty file
`rom-length` lies beside it as `loader.bin`, with the original's `spl.elf` and `items`.

- **Before a write:** 49,152 is U-Boot's limit for this chip. That this ROM takes it is unproven. Read the same header word (byte 16) of Anbernic's
  own boot0 for this board ([where](../../docs/LPDDR3.md#compared-with-knullis-march-fix)). If that is shorter, use its length, or don't try.
- **It is a loader write:** the owner's typed words for that file's SHA-256, on A only, with the owner beside it.
- **Read:** the first number of `bird,spl-ticks`, 24 ticks a microsecond, 20 restarts before and 20 with the file. Nothing after it may change by more than the starts differ.
- **Answer:** the difference divided by 8 is the time for 1 KB. Leaving out the 3 KB of padding saves three times that, a stage of 20 KB twenty times.
  **Below 0.1 ms per KB the rewrite is worth under 2 ms and is dropped.**
- **Way back, always at the end:** write the original file again. Over USB if A starts. If A stays dark, its card goes into the Mac's reader
  (`restore-mac.sh`). The updater knows the file's digest as no loader of ours and refuses updates until then.

The [stage marks](../../docs/BOOT_CONTRACT.md#boot-report-abi-verified)
need both `spl:stage-marks` and `stage-marks`. For these packages the
check also runs the AArch32 entry in QEMU, follows the record through
the linked SPL and uses proper's `u-boot.elf` to run its Linux tree
fixups. Supply the built Linux DTB for that test. Without it the test
uses the firmware's control DTB as a fixture.

```sh
python3 -B kernel/uboot-fast/check/spl-read.py --linked --linux-dtb "$LINUX_DTB" "$CANDIDATE"
```

For the compatibility check, use the accepted package from the build
above and the last bench reader before this branch. The check verifies
both digests, replays both SRAM layouts with both versions of proper
and compares the two readers on the resulting `/chosen` properties.

```sh
(
    set -eu
    bench=$(mktemp "$PWD/kernel/work/bench.XXXXXX")
    trap 'rm -f "$bench"' EXIT
    git show c14b54f:bird-bench.py >"$bench"
    python3 -B kernel/uboot-fast/check/spl-read.py --linked --linux-dtb "$LINUX_DTB" \
        --compat "$PWD/kernel/work/loader/build/loader" "$bench" "$CANDIDATE"
)
```

## Writing a card

The loader area is outside every filesystem and never part of an update.
Before a write on a unit:

1. Match the board's SID and the card's CID and size to the unit's private record.
2. Run [strap.py](check/strap.py) and check that Linux's `vdd-dram` range is
   1.1 to 1.2 V. See [LPDDR3](../../docs/LPDDR3.md#before-writing-a-unit).
3. Read the first 16 MiB twice, compare, and keep a copy off the card.
4. Zero sector 16, then write what differs, read it back, and write sector 16 last. A power cut then
   leaves no first stage with half written images ([why](../../tools/loader-model/README.md#writing-a-loader-file)).
   Reread all 16 MiB before restarting.

[bird-uboot-flash.sh](../../firmware/bird-uboot-flash.sh) writes and restores
the area on the device or on a card in the Mac's reader. It saves the current
area first and compares what it wrote:

```sh
sudo firmware/bird-uboot-flash.sh write /dev/rdiskN kernel/work/loader/loader.bin
```

If a unit stays dark, put its card in the reader and run that line. Nothing
outside the loader area changes, so games and saves are not touched.
[FEL](../../docs/FEL.md) is the USB path: it reads the strap, runs a loader
from RAM and starts the card's system without writing any card.

## After a write

Compare over several restarts and at least one power-on:

* the training record, [dram-training.py](check/dram-training.py), as root.
  Everything except `gate` is a build-time preset and must match exactly.
  `gate` is calibrated at every start and one lane may differ by one step:
  5 of 16 starts on C with its previous loader, 1 of 16 on A with this one.
  With Loader 1 on A it was 11 of 67, always the third lane, 1 instead of 2, with no
  link to temperature, voltage or the pause before. The driver programs only the
  highest of the four plus 2, which never changed. On such a start 1,148 GiB of checked RAM copies
  under GPU load gave no mismatch (A, 20 minutes, up to 67 °C).
* RAM size, `vdd-dram`, and `/chosen/bird,boot-safe` = `0 1`
* `bird-bench.py boot -n 20 --clock`

`bird-reset-origin.py` checks on warm restarts whether the ARM counter starts
at reset. The time from the power button to the counter's start is not in any
log.
