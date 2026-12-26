# Linux's bug checkers on our kernel, in the emulator

The release's source, patches and configuration, plus the kernel's own checkers, started on the
emulated RG34XX-SP ([h700-qemu.patch](../h700-qemu.patch)). **Guest only.** `kernel.sh` refuses a
release configuration with any of them on, so nothing here changes what ships or how fast it starts.

| Kernel | Finds |
| --- | --- |
| `asan.config` | memory used wrongly (KASAN), lock order (lockdep), sleeping where it is not allowed, broken lists, timers and DMA use |
| `kcsan.config` | two CPUs on the same data without a lock (KCSAN) |
| `locks.config` | the `asan` checkers without KASAN, for patches that step aside when KASAN is in |

Run it after changing a kernel patch or our gamepad driver.

```sh
# 1. QEMU 8.2.2 with both patches
patch -p1 < tools/cloud/h700-qemu.patch && patch -p1 < tools/cloud/debug-kernel/h700-keys.patch
# 2. the release's source with its patches, then the two kernels
tools/system/kernel.sh --prepare-only INPUTS WORK 0 0 0
tools/cloud/debug-kernel/build.sh WORK/boot/kernel OUT-asan asan
tools/cloud/debug-kernel/build.sh WORK/boot/kernel OUT-kcsan kcsan
# 3. start, drive and power off
tools/cloud/debug-kernel/run.sh QEMU OUT-asan asan.log
tools/cloud/debug-kernel/run.sh QEMU OUT-asan lock.log bird_plant=1 lock   # built with `plant`
```

For the changes that are off, prepare with `... 0 0 1` (early panel wake) and apply
`tools/system/late-archive.patch`. The other guest checks take these kernels too. A KASAN kernel is
about 49 MB and too large for `check-bird-boot.py`, so use the KCSAN one there.

`page-records.patch` is one: with KASAN its one walk is never taken, so only the `kcsan` and `locks`
kernels test it. Neither sees what KASAN would, and KCSAN does not see the writes made by the patch's
inline assembly.

**Clocks:** Linux's clock code tries its lock before it waits for it, so lockdep and the sleep check
miss a driver that asks for a clock while it may not sleep, unless another program holds the lock at
that moment. That is how the backlight fault repaired by
[h700-pwm-lock.patch](../../system/h700-pwm-lock.patch) got through the runs below. `build.sh` adds one
line that reports it every time. To see it work, take that patch out of the prepared source with
`patch -R -p1 < tools/system/h700-pwm-lock.patch`: `STEP light` must then bring a report.
Run once each on `577ad4d2`'s source with `locks`, 2026-12-26: 12 reports from `sun20i_pwm_apply` without the
patch, the first when the driver starts, and none with it (40 brightness steps). The power-off report below came
in both, so `run.sh` still ends with 1.

**What a run does:** mounts FAT, exFAT, ext4, a squashfs image and an overlay; creates, renames to a
shorter name and deletes files; sets up the sound card; blanks the screen; steps the brightness; presses buttons with
bounces; runs rumble; reads power, thermal and clock values; unloads and reloads the gamepad driver
while a program holds it; powers off.
It also fills 70% of free memory twice and reads it back, listens for device events, and on exFAT
replaces 200 saves five times each, replaces from two programs in one folder while a third reads it,
replaces on a full card and renames by case only. It reads every save back after a remount, and
`fsck.exfat` checks the card afterward (`LOG.fsck`).

**Not covered:** real timing, caches and memory ordering; Wi-Fi, Bluetooth, USB, the GPU in use,
sound playing, sleep and the second card; birdOS's own programs (the guest runs `init.c`); and the
pinned compiler (a distribution's GCC builds these).

## First run, 2026-12-24, build 18's recipe (`295bf331`), guest

All four checkers reported the bug planted for them. Without plants:

| Report | Whose | What it means |
| --- | --- | --- |
| lockdep "Invalid wait context" at power off, every KASAN run | upstream `drivers/mfd/axp20x.c`, the same function in plain Linux 7.0.11 | the power-off handler takes a lock that may sleep where sleeping is not allowed. It is the last thing the kernel does |
| KCSAN `__delay_cycles` / `arch_dup_task_struct`, twice, early in one `check-bird-boot.py` run | upstream arm64 | a delay loop beside a task copy. Not from a birdOS change |

Nothing else was reported: three runs of each kernel as built for the release, one of each with
`fw_devlink=off`, `check-overlay-upper.py`, `check-random-ready.py` and `check-boot-order.py` (KASAN),
`check-panel-wake.py` (KASAN, early panel wake and late archive built in) and `check-bird-boot.py`
(KCSAN, the same two built in). lockdep stops at its first report, so power off is where it last looked.

Two cases of `check-bird-boot.py` did not run as written: its test card is too small for a 23 MB kernel,
so the later cases ran on a card grown to 220 MiB, and "an archive in pieces, so nobody leaves it" did
not fit at all. `build-proper.sh` also failed with Ubuntu 24.04's GCC 13 because `bird_panel_hook.h` used `bool`
without `<stdbool.h>`; that is fixed.

## Second run, 2026-12-24, main for build 19 (`f882c3e1`, same kernel patches at `7767c0fd`), guest

Page records, the other start cuts (`start_code`) and the exFAT replace fix, with the exFAT work above.
Three runs of `kcsan`, two of `locks`, two of `asan`: every save read back right, the full card refused
what did not fit and kept the old file, and `fsck.exfat` found the card clean where it ran. The one walk
was taken on `kcsan` and `locks` (seen with a temporary print, not committed). Planted bugs were caught
by each kernel. No report came from our changes. Reports: the power-off lock above, and under KCSAN two
races in plain Linux (`xas_clear_mark`/`xas_find_marked` and `_find_next_bit`). The other guest checks
were not repeated on these kernels.

## Third run, 2026-12-26, build 23's kernel source (`5f1421b0`), guest

The shorter waits, names and tests of build 23 (`start_names`, `driver_bits`, `nodes_beside`, `quiet_retry`), `unused_calls_off`, `only_a53` and
`a53_plain`. `nameless` and `drop_unreached` are left out, because a checker needs the names and finds some of its places by their sections. One run each of `asan`
and `kcsan`: every step done, every save read back right. No report came from our changes. The only two are known and plain Linux's: the
power-off lock under `asan`, `xas_clear_mark`/`xas_find_marked` under `kcsan`.
Needs `dosfstools`, `exfatprogs` and `fdisk`. Ubuntu's source package of QEMU 8.2.2 builds with `--disable-install-blobs` once
`unpack_edk2_blobs` in `pc-bios/meson.build` is false.
