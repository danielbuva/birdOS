# Brief: a first loader stage faster than PaperPlane's

For one Codex run on dani's Mac, written 2026-12-23. The usage is limited, so the
certain gains come first and every finished step is pushed at once.

## Goal

The time from the ARM counter's start to U-Boot proper, on a restart of
handheld B:

| | ms |
| --- | ---: |
| birdOS today, loader `fe50103b` | **372**, measured, n=60 |
| PaperPlane | **169**, measured, n=12 |
| Loader 1 below | about 157, estimate |
| Loader 2 below | towards 100, estimate |

The run ends with **files and proofs, not with a write**. Each loader is one
`loader.bin` with its digest and a request that dani can approve or refuse.
Real times come later, from B, after dani's approval.

## Limits

1. **No card, no raw area, no handheld.** Do not run `bird-uboot-flash.sh`,
   `bird-fel.sh`, `lab.py`, `bird-usb.sh`, birdjump or `diskutil` writes. Other sessions
   use A, B and C.
2. **RAM training runs live at every start.** Change no DRAM parameter, training
   step, voltage, RAM clock or strap wait. Nothing about RAM is cached.
   The register trace up to the end of DRAM set-up may differ from today's in one
   point only: the length of the I2C wait.
3. **PaperPlane is a source of ideas only.** Its repository is GPL-3.0-or-later. Do
   not open its patches or copy from it. What we need is described in
   [PAPERPLANE_BOOT](PAPERPLANE_BOOT.md#1-one-first-stage-loader). Write our own code from
   U-Boot's source, ours and the public hardware manuals. U-Boot patches keep
   U-Boot's license, GPL-2.0-or-later.
4. **Own worktree and branch:** `~/.codex/worktrees/first-stage/birdOS`, branch
   `codex/first-stage` from today's `main`. Push only that branch. No merge to
   `main`, no force-push.
5. **The final birdOS build goes first.** Before each container start look at
   `docker ps`. While another birdOS container runs, do source work, reading and
   small emulator tests, and build later. One build at a time. Stop only
   containers you started. Never prune, and don't detach a volume you didn't attach.
6. **Leave the installed loader's file alone:** `kernel/work/loader/loader.bin` stays
   `fe50103b`. So do the digests of the accepted loader in the updater, image
   builder and release files.
7. **Don't start birdOS's kernel, menu or panel work here.** Only the first stage, BL31's
   messages and what U-Boot proper needs to report the stage marks.

## Inputs on the Mac

Paths are in the main checkout, `~/birdOS`. All are read-only for this work. The
build finds them there by itself, also from the worktree.

| Input | Where | If it is missing |
| --- | --- | --- |
| U-Boot 2026.01 and TF-A archives | `kernel/work/composition/boot/uboot.tgz`, `atf.tgz` | `tools/system/build.sh fetch-boot` |
| ROCKNIX's patch archive | `kernel/work/composition/patches.tgz` | Stop and say so |
| Compiler, **the only copy** | `kernel/work/reusable/rocknix-uboot-toolchain-20260701.sparseimage`. Attach it with `hdiutil attach -readonly`, unless `/Volumes/bird-rocknix-toolchain-20260701` is there already | Stop and say so |
| Build container | `ghcr.io/rocknix/rocknix-build`, pinned in `kernel/uboot-fast/jump/build.sh` | Docker pulls it by digest |
| Today's loader, for comparison | `kernel/work/loader/loader.bin` | Build it, step 0 |
| Emulators | `clang`, `ld.lld` and `qemu-system-aarch64` for `spl-read.py`. An AArch64 GCC, `fdtget` and Python's `unicorn` and `setuptools` for `spl-dram.py` | Install in a virtual environment or a tagged container of your own, and remove it at the end |

## Read first

[AGENTS.md](../AGENTS.md), then only these:
[PAPERPLANE_BOOT](PAPERPLANE_BOOT.md#attack-plan) (measurements, attack plan part 1),
[LOADER_START](LOADER_START.md) (why the copy is slow, what is still open),
the [boot contract](BOOT_CONTRACT.md#current-contract) (layout, memory, limits),
[LPDDR3](LPDDR3.md), the [loader page](../kernel/uboot-fast/README.md) and
[jump/build.sh](../kernel/uboot-fast/jump/build.sh). The numbers in
[BOOT_STAGES](BOOT_STAGES.md#the-stages-today) are from C, which is about 80 ms
slower than B here for an unknown reason. Don't mix the two.

## Traps found while writing this

* **`build.sh` patches the first stage only for items 0110 and 0103.** Every other
  item reaches U-Boot proper alone. Listing `twsi-reset-2ms` therefore shortens the
  wait in proper and leaves the 20 ms in the first stage. Add an explicit way to name
  first-stage patches, and check the linked first stage, not the source.
* **`spl/sunxi-spl.bin` must stay 40,960 bytes.** The FIT starts right behind it and
  the build checks the size. Today's code is 37,840 bytes, so there are 3,120 to
  spend. The stack is in on-chip memory too.
* **The emulators show function, order and register writes. They model neither time nor a
  stale cache.** For the instruction cache prove from the linked code and an
  instruction trace that it is on only after DRAM set-up, that it is invalidated after
  the last code is loaded, and that it is off and invalidated at BL31's entry.
* **The data cache is off in the first stage.** Data that the card controller writes itself
  then needs no cache maintenance. Turning it on needs page tables and is not part of
  this work.
* **The first stage uses U-Boot's older card driver path** (no driver model). Our
  controller-writes-to-RAM code in `jump/patches/stream.patch` is for proper's driver. The
  controller and its register use are the same, the surroundings are not.
* **BL31 is compared byte for byte with ROCKNIX's.** A quiet BL31 must be its own named
  item, and the reference check must stay for every build without it.
* **FEL must still accept the file:** `fel-image.py` needs, among others, a proper
  whose size is a multiple of 8.

## Work, in this order

Commit and push after every step, and after an hour without a finished one.

**0. Reproduce today's loader.** Run the build line of the
[loader page](../kernel/uboot-fast/README.md#build) from the worktree. The digest
must be `fe50103b9e5451875f488a170a6508d8683b6801301a00d545133c8c8c7ebafe`. If not,
stop and report: nothing after this would be comparable.

**1. Loader 1, the certain gains.** Four changes, each its own patch and commit, then
one file:

| Change | Estimate | Proof before the next one |
| --- | ---: | --- |
| `fit-direct`, already written: firmware parts read straight to their address | 55 to 125 ms | `spl-read.py` against today's file: every part at its address in every card mode, every failed read ends as documented |
| 2 ms instead of 20 for the power chip's bus reset, already written, **in the first stage** | 18 ms | Disassembly of the wait. `spl-dram.py`: the same register and power chip writes, only the wait shorter |
| Instruction cache on after DRAM set-up | not known alone. The first and third together are most of the 215 ms | Trace as above. DRAM trace unchanged for LPDDR4 and LPDDR3 |
| Stage marks: the counter at first instruction, after rails, RAM, card set-up, last read and at the jump | under 0.1 ms | The marks reach Linux's device tree under `/chosen`, `bird-bench.py boot` reads them, and an older tool or loader without them still works. Prove that no other stage uses the memory that carries them |

Loader 1 is `loader=` from the loader page plus these items, built twice with the
same digest. Write its approval request, push, and only then go on.

**2. Loader 2, towards 100 ms.** Loader 1 plus, in this order:

| Change | Estimate | What to prove |
| --- | ---: | --- |
| The card controller writes to RAM itself | about 30 ms | Extend `spl-read.py`'s card with the controller's descriptor engine. Every part right in every card mode. An error, a timeout or a stuck transfer stops the engine and falls back to today's CPU loop within a fixed time. No descriptor or data outside RAM that is free at that moment |
| BL31 without its four lines on the serial port | about 20 ms | Same code apart from the messages: compare the disassembly. PSCI calls for CPU start, restart and power-off unchanged |
| The first stage's own banner on the serial port, 51 characters ([audit](BOOT_AUDIT.md)). Written: `spl:quiet-spl` | 4.4 ms | Error messages stay, nothing else changes |
| Shorter card waits as in `card-quick`, with the full waits after any failure. Written: `spl:card-quick-spl` | up to 6 ms | The scripted card with a slow card, one that needs the second attempt and one that never answers |

**3. Only if usage is left: research, no patch needed.** What stands between Loader 2 and
the floor (boot ROM 28 ms, live RAM set-up 22, the card's own 18 for these bytes)? Rank
with evidence from source and linked code: fewer bytes in U-Boot proper and its device
tree, whether the first stage can continue with the card as the boot ROM left it, whether
card set-up can overlap the RAM set-up, and why C needs 80 ms more than B.

## What to leave behind

On the branch:

* The patches, `build.sh` and test changes. `./run-host-tests.sh uboot fixed-xor stream lpddr3 fel doc`
  passes, or the report names what failed or was skipped.
* **`docs/FIRST_STAGE_RESULTS.md`**, kept current after every step: state, next step, and one
  table that marks each number **measured** (a handheld, by whom), **counted** (instructions,
  bytes, waits in linked code) or **estimate**. No emulated time is ever called a speed.
* For each finished loader an approval request like
  [the one in LOADER_START](LOADER_START.md#the-decision-for-dani): digest, size, exact
  build line, what changes, what was checked, what can go wrong, the way back, and the
  trial on B: 20 restarts and 5 power-ons by dani, the first firmware marker, the RAM training record, and
  60 restarts for the shorter I2C wait.

On the Mac, outside Git: `kernel/work/loader/first-stage-1/loader.bin` and
`first-stage-2/loader.bin` in the main checkout. Remove other builds, containers and
temporary files of your own. Keep the worktree until the branch is reviewed.

**Stop and write it down instead of going on** if the digest in step 0 differs, a DRAM
trace changes, the first stage outgrows its 40,960 bytes, or a proof can't be
made without a handheld.
