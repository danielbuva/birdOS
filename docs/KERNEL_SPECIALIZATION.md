# Kernel specialization: size controls

**Verified (host)** — Cloud task 11, size only. Linux 7.0.11 from
`tools/system/boot.sources`, with the patches and H700 config in
`tools/system/kernel.sh` at `23892cc`. Built rootlessly with Debian AArch64
GCC 14.2.0 and binutils 2.44, not the pinned Buildroot SDK. The unmodified
control's Image and Image.lz4 digests match the earlier rootless build at
`d528e1d`. Compress each variant with `lz4 -9 -T1`; start each row from the
control config, disable only the named options, then run `make olddefconfig`
and build Image. Byte deltas below are relative to the control.

| Option disabled | Image bytes | Δ Image | Δ Image.lz4 | Δ vmlinux .text | Δ .data | Δ .bss |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Control | 15,927,304 | 0 | 0 | 0 | 0 | 0 |
| AUTOFS_FS | 15,859,720 | −67,584 | −13,550 | −20,480 | −192 | 0 |
| FHANDLE | 15,927,304 | 0 | −2,637 | −8,192 | 0 | 0 |
| CGROUP_BPF | 15,859,720 | −67,584 | −26,351 | −45,056 | −768 | −448 |
| AUDIT | 15,927,304 | 0 | 0 | 0 | 0 | 0 |
| UEVENT_HELPER | 15,927,304 | 0 | 0 | 0 | 0 | 0 |
| All five | 15,859,720 | −67,584 | −40,186 | −57,344 | −960 | −448 |

Control: 8,450,323 compressed bytes; ELF .text 11,022,336,
.data 951,704, .bss 353,056. Combined: 8,410,137 compressed bytes.
`AUDIT` and `UEVENT_HELPER` were already off; their unchanged control bytes
are reported rather than rebuilding an identical configuration. Kconfig also
drops `SOCK_CGROUP_DATA` with `CGROUP_BPF`. `SECCOMP` and its filters stay on:
the control still supports services that declare syscall filters.

**Analysis — what the sizes don't establish.** These are output sizes, not
resident memory or latency. This experiment changes no default. Init reaching
userspace is not enough to establish that autofs-triggered mounts, file-handle
callers, or BPF-based cgroup network/device policy are unused. Cgroup BPF and
the supervisor's use of `cgroup.kill` are separate; test both the applicable
policy and the process-scope lifecycle. Check accessory, accessibility, offline
and recovery paths before proposing any removal.

**Needs-device / open (task 2):** Measure modules and the early archive with
the matched kernel, boot the driver candidates in the guest, and test real
peripheral and recovery paths before choosing a budget ceiling or a minimum
supported kernel. No installed state changed.

## USB 2.0 host controller placement (task 2, first slice)

**Verified (host)** — Same pinned rootless control and compiler above.
Test EHCI core and its generic platform glue together: the layer cannot
be built in while its core stays modular. Keep OHCI unchanged for the
USB 1.1 controller, keep the board USB PHY and keep the radio drivers
modular. Compare stripped `.ko` files after a fresh `modules_install`
for each row; bytes are not compressed SYSTEM bytes.

**Analysis:** the H700 device tree has a `generic-ehci` host at
`5101000.usb`. The current `bird-dev watch` path loads host drivers by
platform modalias before handing a present USB device to udev. Keep
host support for external controllers (including accessibility input),
USB audio and offline USB media. Do not infer support for USB recovery
or gadget mode from EHCI alone: verify recovery and the separate
device-mode path before changing the installed config.

| EHCI core and platform glue | Image bytes | Image.lz4 bytes | Stripped module count | Stripped module bytes |
| --- | ---: | ---: | ---: | ---: |
| Modules (control) | 15,927,304 | 8,450,323 | 94 | 7,669,968 |
| Built in | 15,927,304 | 8,481,489 | 92 | 7,566,496 |
| Built-in delta | 0 | +31,166 | −2 | −103,472 |

Kconfig changed only `USB_EHCI_HCD` and `USB_EHCI_HCD_PLATFORM`, from
`m` to `y`. Both candidates built. The removed stripped files were
`ehci-hcd.ko` (80,888 bytes) and `ehci-platform.ko` (22,584 bytes).
The rootless install had no depmod; this comparison counts module files
only, not depmod metadata or an installed module load.

**Verified (guest)** — Both placements, rebuilt with the same test-only
PL011 console options, booted to the minimal archive's `/init`, ran
unmodified AArch64 `bird-init` as PID 1, answered the control socket,
and powered off in QEMU TCG. Setup and limitations:
[Minimal AArch64 supervisor guest](CLOUD_SUPERVISOR_GUEST.md). This
`virt` machine does not emulate H700's controller; it does not prove
enumeration or a successful EHCI module load.

**Analysis (measured inputs, not a layout ceiling):** The larger
compressed candidate here, plus the unchanged 371,283-byte early
**base** archive, is 8,852,772 bytes. With one 49,180-byte H700 DTB that
is 8,901,952 bytes; the modular control totals 8,870,786. Those sums
exclude FIT overhead, early overlays, framing, padding, update staging,
and reserved raw space. Do not use them as the BIRD allocation.

**Needs-device:** verify plugged-at-boot and hotplug for a USB 2.0
controller and USB audio, low/full-speed accessibility input with the
retained OHCI path, offline USB media, and separate recovery behavior
before changing the default. No default or installed state changed.
Task 2 remains open for additional driver candidates and a supported
ceiling/minimum.

## USB 1.1 companion placement (task 2)

**Verified (host)** — Change only `USB_OHCI_HCD` and
`USB_OHCI_HCD_PLATFORM` from `m` to `y`; EHCI remains modular. Same
compiler and control as above. The pinned H700 DTB enables OHCI at
`usb@5101400` on the same PHY as EHCI.

| OHCI core and platform glue | Image bytes | Image.lz4 bytes | Stripped module count | Stripped module bytes |
| --- | ---: | ---: | ---: | ---: |
| Modules (control) | 15,927,304 | 8,450,323 | 94 | 7,669,968 |
| Built in | 15,927,304 | 8,466,009 | 92 | 7,606,432 |
| Built-in delta | 0 | +15,686 | −2 | −63,536 |

The removed files were `ohci-hcd.ko` (46,144 bytes) and
`ohci-platform.ko` (17,392 bytes). These are separate placement
experiments; the joint result below is measured rather than inferred.

**Verified (guest)** — The OHCI built-in variant with the same test
console reached `/init`, ran `bird-init` as PID 1, answered the control
socket and powered off. The modular control above passed the same
probe. **Needs-device:** test a low- or full-speed keyboard or adaptive
controller at boot and on hotplug. Do not remove this route or infer
enumeration, power or latency from the virtual result.

## Accelerator and combined placement (task 2)

**Verified (host)** — Clean Linux 7.0.11 control build reproduced the
earlier rootless Image, Image.lz4, H700 DTB and final config digests
with Debian AArch64 GCC 14.2.0 and binutils 2.44. Each candidate
started from that control. Only the named drivers and Kconfig's
required dependency moved from module to built in. No feature was
disabled.

| Built-in placement | Image bytes (delta) | Image.lz4 bytes (delta) | Stripped modules | Stripped module bytes (delta) |
| --- | ---: | ---: | ---: | ---: |
| None of these (control) | 15,927,304 | 8,450,323 | 94 | 7,669,968 |
| Allwinner accelerator | 15,929,352 (+2,048) | 8,458,425 (+8,102) | 92 | 7,604,672 (−65,296) |
| EHCI + OHCI core and platform drivers | 15,992,840 (+65,536) | 8,496,478 (+46,155) | 90 | 7,502,960 (−167,008) |
| EHCI + OHCI + Allwinner accelerator | 15,996,936 (+69,632) | 8,505,290 (+54,967) | 88 | 7,437,664 (−232,304) |

`CRYPTO_DEV_SUN8I_CE=y` selects `CRYPTO_ENGINE=y`. The two
standalone files leave the module tree, but their implementation
remains linked. The current boot loads the SoC accelerator through
the device path; a built-in driver's registration could occur in a
different phase. The measured joint USB increase is not the sum of
the separate Image changes. Keep the joint candidate as the size
reference rather than extrapolating the individual rows.

**Verified (guest / QEMU):** All three candidates, rebuilt only to
add the PL011 test console, booted the same independently rebuilt
early archive with the minimal Debian AArch64 userspace. Each ran
`bird-init` as PID 1, exposed devtmpfs and cgroup v2, answered
the control socket and powered off. The early base archive again
matched the published 371,283-byte digest. This is not a test of the
H700 device nodes, offload, USB enumeration or full SYSTEM.

**Analysis — bounds of the measured set:** The largest measured
compressed kernel plus early base is **8,876,573 bytes**
(8,925,753 including one H700 DTB). The smallest compressed kernel
to reach the minimal guest gate so far is the [combined trim
probe](CLOUD_SUPERVISOR_GUEST.md): **8,781,420 bytes** with the
early base, or 8,830,600 including the DTB. Neither is a BIRD
partition recommendation; both omit release-overlay, loader/FIT
framing and staging overhead. The smallest size that passes the
full service and device gates is still unknown.

**Needs-device:** Keep the modular reference until the same hardware
runs both placements with startup and shutdown, the boot-attached and
hotplug accessory checks above, offline media and recovery. Verify
the accelerator's driver registration and affected device paths in
the same comparison. No default, loader or installed state changed.

### Installed C decision (Q1)

**Device evidence, reported by the supervisor thread on
[the board](https://github.com/danielbuva/birdOS/issues/5):** Keep EHCI,
OHCI and `sun8i_ce` modular. In the installed modular boot log, the kernel
reached `/init` at 0.191 s. EHCI probed at 1.807–1.816 s (9 ms), OHCI
at 1.860–1.916 s (56 ms), and `sun8i_ce` registered at 3.78 s. All were
after the menu in that log. This records the modular baseline, not a
measurement of the built-in variant.

**Analysis:** The supervisor estimated that moving those probes before
`/init` could cost about 65 ms or more, plus crypto self-tests, and
about 200 KB of Image space. Those are estimates, not a paired device
result. In the separate rootless cloud comparison above, the combined
candidate was +69,632 B raw Image, +54,967 B compressed and −232,304 B
of stripped modules. That build used Debian AArch64 GCC 14.2.0 and
binutils 2.44; its sizes do not replace the installed build's evidence.

**Needs-device:** A matched A/B still waits for a recoverable kernel
write on C. This record changes no default, image or installed state.

## Guest checks for the isolated trim options

**Verified (host + guest / QEMU):** Rootless Debian AArch64 GCC
14.2.0 and binutils 2.44, Linux 7.0.11 from the same pinned recipe.
In four fresh installs the stripped module inventory totaled 94 files,
7,669,968 bytes in each case, matching the control's count and byte
total (not an assertion of byte-identical modules). All four raw and
compressed Image sizes matched their earlier task 11 rows. The same
source-built 371,283-byte early base archive reproduced its digest.

| Disabled | Reached bird-init PID 1; devtmpfs | Control socket reply | cgroup v2 kill | Poweroff |
| --- | --- | --- | --- | --- |
| AUTOFS_FS | Pass | Pass | Pass | Pass |
| FHANDLE | Pass | Pass | Pass | Pass |
| CGROUP_BPF | Pass | Pass | Pass | Pass |
| Combined trim | Pass | Pass | Pass | Pass |

For each QEMU `virt` guest, enable the same test-only PL011 console
and use the [minimal root](CLOUD_SUPERVISOR_GUEST.md). The observer
confirms `/dev/null` is a char device, queries `bird-dev` over the real
PID 1 socket, and moves a disposable child into its own cgroup. It
writes `1` to that group's `cgroup.kill` and requires SIGKILL plus
`populated 0` before requesting poweroff. This directly verifies the
kernel primitive with cgroup BPF off; it does not test the full
`bird-scope` or udev integration. AUDIT and UEVENT_HELPER were off
in the control already. Seccomp and its service filter support stay
enabled.

**Needs-device:** This closes the cloud build and minimal boot matrix,
not a decision to remove options. Retain the existing default until
full SYSTEM operation and the accessory, accessibility, offline and
recovery checks pass on the handheld. The measured kernel and early
archive bounds above are not an on-card layout decision.

## One bird-init kernel config (tasks 17 and 21)

**Verified (host config):** For the shared recipe, add only
`AUTOFS_FS` and `CGROUP_BPF` to the existing absence checks, including
the independent accounting trim already on `c31bd12`. Keep `FHANDLE`
on: the pinned test-input `libudev` imports `name_to_handle_at`,
and the independent image still uses udevd for hotplug. The board
deferred file-handle removal to Q6 rather than assuming its fallback
works on the installed image. Audit and the uevent helper were already
off. The old opt-in fragment is retired, not offered as a second build.
`./run-host-tests.sh kernel-bird-init-fragment` now tests the production
recipe guard and its post-`olddefconfig` absence checks.

The resolved 7.0.11 pair differed only in the two disables plus the
Kconfig consequences: `SOCK_CGROUP_DATA` disappears and the disabled
`BPF_STREAM_PARSER` entry is no longer emitted. Both keep cgroup2,
devtmpfs, namespaces, direct firmware loading, NET/UNIX, signalfd,
timerfd, epoll, overlayfs, tmpfs and seccomp/filter settings; neither
enables the firmware helper. No supervisor code was edited.

**Verified (host sizes):** Both rootless builds used the locked Linux
and ROCKNIX inputs, Debian AArch64 GCC 14.2.0-19/binutils 2.44 and
LZ4 1.10.0, with the same guest-only PL011 console setting. Both pass the
pinned raw and crash-log DTB hash checks, the board DTB check, and the
linked H616 PLL notifier-order check. This is not the pinned Buildroot
SDK or a standalone module tree.

| Output | Control | Two disables | Delta |
| --- | ---: | ---: | ---: |
| `Image` | 15,507,464 B | 15,441,928 B | -65,536 B |
| `Image.lz4` | 8,223,868 B | 8,188,579 B | -35,289 B |

Candidate Image SHA-256: `338e52b96671a7c43cfb70fad5d5f993a8530519bfcc16cf187180cbf98c96d9`.

**Verified (guest / QEMU):** The candidate passed
`tools/cloud/check-bird-init-guest.sh` under QEMU 10.0.13 (TCG, `virt`,
2 vCPUs, 2,048 MiB). Used the pinned early-root BusyBox with ordinary
mountpoint directories and applet symlinks supplied in a disposable copy,
plus Debian AArch64 glibc 2.41. Bird-init ran as PID 1, completed two readiness
cycles and a transient unit, killed the scope, ran the shutdown post hook
and powered off. This is not the installed SYSTEM or a latency result.

**Needs Mac / C (Q2):** Build the canonical kernel and matching modules,
run both boot-test profiles and confirm C boots, resumes, launches and
exits content, keeps keyboard/controller/USB hotplug and audio, and
handles recovery. `FHANDLE` stays until Q6. Task 17's earlier three-option
guest result remains historical, not the proposed production layout.

## Kernel entry to /init

On the 2026-12-21 build C reached `/init` 188.9 ms after the kernel clock started
(`kernel/boot-logs/dmesg-C.txt` at 6526175). [Build 13](../kernel/boot-logs/README.md)
reaches it at 135.6 ms, with the change below and later ones. Drivers are registered in link order, so the pin
controller asked for its supplies before the power chip's bus existed. Nearly
everything on the board hangs off the pins, so nearly everything was put off
to one worker at the end. That worker then spent 38 ms (102.8 to 141.3) on
the power chip over a 100 kHz bus while the other CPUs had nothing to do.

[boot-order.patch](../tools/system/boot-order.patch) changes the order:

| Change | Why it is safe | Device time it targets |
| --- | --- | ---: |
| Clocks, RTC, DMA and the power chip's pins and bus register at `subsys_initcall`. The bus probes on its own thread beside the fs initcalls | Their own suppliers come first in that order | 38 ms on the critical path |
| Bus at 400 kHz, not Linux's 100 kHz default | The [loader](../kernel/uboot-fast/base.config) already runs this bus at 400 kHz | same 38 ms |
| No device initcall runs before the power chip's regulators exist | Without them nearly every driver would be put off, and numbers would come by luck | none, it is the guard |
| Module parameters enter sysfs on another thread | `kernel_init` waits for it before `/init` | about 6 ms |
| 24 virtual DMA channels, not 100 | Any channel serves any request. Each was also a sysfs device | about 4 ms |
| TF1 waits 1 ms twice before the first command, not 10 ms | SD asks for 1 ms and 74 clocks. The rail is always on and the loader has just read the card | 18 ms of storage, not `/init` |

Numbering is a contract: bird-dev's table and the launcher open devices by
number. The power key registers before the regulators, so it stays `input0`.
The display always takes `card1`. The last retry waits for drivers on their
own threads, so the volume keys, lid and gamepad stay `input2` to `input4`.
`hwmon` and `regulator` numbers may differ between boots, and nothing in the
repository reads them by number.

**Guest:** [check-boot-order.py](../tools/cloud/README.md#boot-order-guest)
boots the kernel with the real device tree on an emulated board. All 23
built-in devices keep their numbers at three bus speeds, three boots each,
with the HDMI-off and HDMI-on trees. `/init` came 16% earlier with HDMI off
(n=10 alternating boots, 1587 to 1328 emulated ms) and 15 to 23% in shorter
runs. Both kernels were built with Ubuntu GCC 13.3 on top of
[small-tables.patch](../tools/system/small-tables.patch).
The uncompressed Image is the same size. The modules were not built.

**With [`drivers_beside`](BOOT_TECHNIQUES.md#drivers-side-by-side), on for build 20,** the pin controller probes on another core and can appear halfway
through another driver's devices. What protects the numbers then is the wait before the input drivers: whoever hands out a number a program knows
starts only when all earlier drivers and their retries are through.

An earlier version let retries start as soon as the power chip was up. With a
slow bus it gave the console UART `ttyS1`. That is why the guard exists and
why the check runs at three bus speeds.

**Tried and left out:** probing the GPU, codec and LCD controller on their own
threads, registering the pin controller earlier still, and running the driver
core beside deferred page setup. None beat the noise in the guest. Page setup
is bound by memory on the device (20 ms on four CPUs), so the last one may
still pay there.

### Needs C

Nothing here has run on a device. The projection is 30 to 45 ms less
before `/init`. On C, with the canonical build:

1. `bird-bench.py boot` before and after, cold and restart: `/init`, usable
   menu, storage ready, application contract.
2. dmesg: no I2C errors, and the order and numbers of the table above. The
   udev records must restore without a mismatch.
3. The bus at 400 kHz through a long game, CPU frequency changes, charging,
   battery readings, the power key, standby and power-off.
4. First SD start with the shorter wait on every card we own, from a cold
   power-on, and a TF1 and TF2 swap.
5. Sound, Wi-Fi, Bluetooth, USB gadget and host, and HDMI with its own DTB.
6. When the picture is really there. The panel identified itself 14 ms after
   `/init`, and its driver then waits 120 ms after sleep-out and 120 ms before
   the backlight. The usable menu mark may precede the first light. Film it.

### First light

**On for the build after 18 (`panel_early=1`), in no build yet.** Filmed on A at 240 pictures
a second, from memory, 2026-12-24, one start each. Time the screen is dark:

| Wake | Light after the picture | Dark |
| --- | ---: | ---: |
| Linux, build 15's kernel | 120 ms | 867 ms |
| Loader | 120 | 713 |
| Loader | 60 | 655 |
| Loader | **20** | **630** |
| Loader | 0 | 638 |

No flash, noise, stripes or second blink in any. So the original panel now waits 20 ms, and the revised one keeps
its file's 120. Without a loader's wake the light comes about 115 ms sooner than today (estimate). In starts from memory the old
picture shows shifted for 15 to 45 ms, with build 15's kernel too. Ordinary restarts don't have it: on this chip `sun8i_mixer_bind`
neither resets nor clears the display engine, so it still holds the last kernel's layer. Owed: more filmed starts, and
a start after switching off.

The early wake alone [passes on the emulated board](../tools/cloud/README.md#boot-order-guest). Figures from A, 2026-12-23, n=5 each, kernel time:
wake sent at 128 ms instead of 138, picture on at 250 (250 to 253) instead of
263 (260 to 263), menu usable at 127 to 129 either way. Applications ready at a
median of 790 ms either way, but two early starts were slow (850 and 930; the
others 780 to 810). Slow starts of 870 also occur without the option (two of ten
under Loader 2), so the cause is open. The menu
draws into memory about 0.14 s into the kernel, but the panel needs longer to
show it. The original panel's controller is an NV3052C, set up over a GPIO
serial bus by the generic `panel-mipi` driver with the values of its panel
file: reset 1 ms, wait 10 ms, about 190 set-up commands, wake, wait 120 ms,
picture on, wait 120 ms. On C the driver binds at 111 ms and the first mode
switch, which starts all of this, comes near 130 ms.

The controller needs time after the wake before its picture is clean. Nothing
else has to wait for that, so the lever is when the wake is sent. Mainline's
driver for this controller (`panel-newvision-nv3052c.c`) waits 120 ms once,
between picture on and backlight.

[h700-panel-early.patch](../tools/system/h700-panel-early.patch), applied with
`panel_early=1` in [kernel.sh](../tools/system/kernel.sh):

- **Early wake.** Reset, set-up and wake run on a kernel thread when the driver
  binds. The first mode switch waits only for what is left of the 120 ms. No
  wait is shorter. `panel_mipi.early_wake=0` on the command line puts the wake
  back into the mode switch, so one kernel measures both.
- **Time across the jump.** On the RG34XX SP, [the clock patch](../tools/system/h700-panel-clock.patch)
  counts time the panel was already awake before Linux started its clock.
  `bird-boot 1` writes the wake tick after sending the command and refreshes both
  timing records on every jump. The physical counter must run continuously at
  24 MHz. Linux samples it before its monotonic clock and rounds the credit down.
  A missing, inconsistent or implausible record leaves the original `bird,awake-ms`
  in effect. With a loader wake, prepare checks the deadline again after sleeping.
  The first picture still needs the full wake delay.
- **Settable waits, for trials.** `panel_mipi.wake_ms=` and
  `panel_mipi.light_ms=` replace the two waits. Without them the first is 120 ms and
  the second 20 (original panel) or 120 (revised). `reset_ms` and `init_ms` do the same for the reset and the wait after
  it, 1 and 10 ms (original) or 10 and 50 (revised). Root can also set all four in `/sys/module/panel_mipi/parameters`.
  They count from the next time the screen comes on, and -1 or a restart brings the panel file's waits back. `wake_ms=5` is what `panel_light=1` and its older patch
  did, so the two switches exclude each other.
- The waits after the reset go by the clock, not by `msleep()`. That one counts from the last tick that was handled, which
  on a busy processor can lie some milliseconds back. Emulated, with both kernels kept busy: 13 of 755 wakes with `msleep()` sent the first command
  up to 2 ms too soon, none of 755 without. On a handheld the difference is not measured, and no screen has failed over it.
- **What the panel says.** Half a second after the first picture the driver
  reads the panel's power mode (0x10 awake, 0x04 picture on) and its self-test
  and logs them with the times of the wake and of picture on. A unit can
  report that without a person. It cannot report a flash or a wrong picture.

Light on C, in kernel time (add 925 ms for the time from the loader's counter).
Estimates from the log and the driver. The range is whether the light is
already on when the picture comes (`bird-early.sh` switches it on by itself)
or waits for the driver's second wait:

| | Wake sent | Picture on | Light |
| --- | ---: | ---: | ---: |
| Today | about 160 ms | 280 | 280 to 400 |
| Early wake | about 137 | 257 | 257 to 377 |
| Early wake, shortest waits that could pass (5 and 0 ms) | about 137 | 142 | about 145 |
| Wake in the loader ([proposal](BOOT_STAGES.md)) | before Linux | at the first mode switch, about 130 | about 140, with the menu |

The early wake alone is worth about 23 ms: the serial bus is three GPIO lines,
so the panel cannot bind before the pin controller (79 ms) and in fact binds at
111 ms. What is left after it: the wake now goes out a few ms before the pixel
clock runs, where today it follows it. Mainline's driver has the same order.
The self-test read shows whether the panel's supply came up.

- **A loader's wake.** If the panel's node carries `bird,awake-ms`, the first
  probe keeps the panel as it is, without a reset, and counts that time toward
  the wait ([loader side](../kernel/uboot-fast/panel/README.md)).
  `early_wake=0` ignores it.

It compiles without warnings on the vendor driver with
[h700-panel-id.patch](../tools/system/h700-panel-id.patch) (GCC 13, `-Wall -Werror`). Not
in a build. Before a unit: a complete guest start, then starts on A with the
thread on and off, comparing `/init`, menu, storage and applications ready.
The revised panel has another controller and keeps its file's waits unless a
trial sets others.

## Names and unused exports

`nameless=1` in [kernel.sh](../tools/system/kernel.sh), **on for build 23, on no unit yet**. The kernel
carries a name for each of its functions, for crash logs, and an entry for each function a module could call.
Cloud build with GCC of main's configuration, zstd 19:

| Image | zstd bytes | Less | Reading at 23.8 MB/s (estimate) |
| --- | ---: | ---: | ---: |
| As today | 5,929,573 | | |
| Without KALLSYMS and BUG's file names | 5,485,515 | 444,058 | 18.6 ms |
| The same, packed by [branch.py](../kernel/bird-boot/README.md#a-smaller-kernel-file) | 5,119,523 | 810,050 | 34 ms |
| Without names and unused exports (`nameless=1`) | 5,343,284 | 586,289 | 24.6 ms |
| The same, packed by branch.py | 4,977,426 | 952,147 | 40 ms |

The names themselves don't pack: 485 KB of text and 274 KB of tables take 404 KB.

**A crash log then holds addresses**, and three things keep it readable (2026-12-26):

- [module-place.patch](../tools/system/module-place.patch): modules lie somewhere else at every start, so the kernel writes the module and the distance from the
  start of its code behind the address: `0xffff800078ae001c [hid+0x1c]`. 407 packed bytes. A kernel with names compiles none of it.
- kernel.sh writes a folder `names` beside the Image: `System.map`, each module's functions (`modules.map`) and the checksum of the packed kernel. release.sh keeps it as
  `names-bNUMBER` beside the signed build, never on a card, and stops if it belongs to another KERNEL.
- [kernel-names.py](../tools/system/kernel-names.py) puts the names back: [how to read such a log](CRASH_LOG.md#names-for-the-addresses).

Proven in the emulator with a module that faults on purpose, once in a function and once while it starts: every line of both traces got the right function. With all 94 modules loaded,
the running kernel's own list and `modules.map` agree on all 8,039 functions in it. 148 others lie after a module's first section, almost all of them what runs when it is taken out. They keep module and distance.

Exports that modules from outside need stay too. birdjump.ko, which starts trials from memory, needs 23, of which 5 are used by no module of the build. They are listed in
[kept-symbols.txt](../tools/system/kept-symbols.txt), and kernel.sh stops if one is missing.

What is lost: `/proc/PID/wchan` holds 0. Only two of our tests read it, `many.py` and `check-system.py`, both only to print it.
Lab kernels for initcall reports should be built with names.

**Packed in [two halves](BOOT_TECHNIQUES.md#brotli) (cloud, 2026-12-25)**, on top of `small_parts`: 4,724,010 to 4,179,143 bytes, **23 ms less reading** (E). It starts
in the emulator, but build 18's modules are refused: the kernel's record of a module has another size without names, so 1,417 of
2,166 checksums changed. With `unused_calls_off` and `only_a53` too: **3,892,212 bytes, 35 ms less** (E), 4,545,588 as zstd. A trial from memory on an installed build is therefore not possible. It needs a whole build with its own modules.

`TRIM_UNUSED_KSYMS` leaves only the exports this build's own modules use. MODVERSIONS stays, because a trial from
memory runs a new kernel with the installed modules, and a module that doesn't fit must be refused.

## Rarely run parts for size

`small_parts=1` in [kernel.sh](../tools/system/kernel.sh) is **on for the build after 20, installed nowhere** ([A's trial](#a-with-the-smaller-kernel)). Every start reads the whole
kernel before the menu, so [one patch](../tools/system/small-parts.patch) builds what a start and a game hardly run with `-Os`:
drivers, sound, network, file systems and a few parts a game never calls. The patch lists what keeps `-O2`: graphics, card, buttons, sound's data path,
sockets, squashfs, exFAT, ext4, FAT, overlays and the files behind open, read, poll and pipes. Modules, the scheduler, memory and `lib/` are not touched.

Two more switches go with it, both on for build 23. `unused_calls_off=1` leaves out BPF_SYSCALL and io_uring. `only_a53=1` leaves out
code for [newer processors](CORTEX_A53.md#a-kernel-for-this-processor-only). Counted on 2026-12-24 in the cloud with GCC 13.3 (the build uses 14.4), main's
recipe and patches, packed with `branch.py` and zstd 19. Card time at 23.8 MB/s:

| Kernel | Packed bytes | Less | Card time | Boot core to the first program |
| --- | ---: | ---: | ---: | ---: |
| As today | 5,564,316 | | | 37.8 million |
| `small_parts=1` | 5,154,393 | 409,923 | **17 ms** | 37.6 |
| and `unused_calls_off=1` and `only_a53=1` | 4,806,460 | 757,856 | **32 ms** | 36.5 |

Every device keeps its number in three starts each. [play-calls.c](../tools/a53/play-calls.c) makes the calls a game makes and counts them in the emulator.
Instructions for each call:

| | Today | `small_parts` | All three |
| --- | ---: | ---: | ---: |
| Button event | 4,612 | 4,763 | 4,524 |
| Message to the compositor | 5,545 | 5,546 | 5,261 |
| Wait for an event | 2,760 | 2,762 | 2,599 |
| 48 KB from memory | 19,245 | 19,250 | 19,099 |
| Buffer for the GPU | 107,169 | 107,558 | 103,857 |
| Open a file on FAT | 4,357 | 4,551 | 4,325 |
| Network packet | 7,935 | 8,859 | 8,507 |

**Does anything need the two calls that `unused_calls_off` leaves out?** Searched on 2026-12-24 in SYSTEM's programs and in the sources of what a person can add. Nothing found:

| | BPF_SYSCALL | io_uring |
| --- | --- | --- |
| SYSTEM | nothing calls it. Sandboxes use the older seccomp filters, which stay | nothing |
| Tailscale 1.106.8 | only in its relay server (`derp/xdp`), which we don't run | nothing |
| Syncthing, PortMaster and its ports' scripts, Godot, WebKit | nothing | nothing |
| SDL 3 and libuv, inside a port | nothing | both ask first and go on with threads |
| Our browser's box | [refused already](../apps/browser/starter.c) | refused already |

A port with a closed program can't be searched. It would have to ask for a call that many kernels refuse.

**Trial kernels** of build 19's recipe with GCC 14.2 passed a complete start each on the emulated board (menu, storage, applications ready, every one of the 93 modules).
With `small_parts` alone all 12,039 symbol checksums stay the same, so modules of the installed build fit. With `unused_calls_off` or `only_a53` too, 8,567 of them change, and the kernel needs the modules of its own build.

### A with the smaller kernel

2026-12-24, from memory with build 19's parts, the drivers' list and `early_warm=2`, eight starts each, alternated, medians (ranges) in ms. The gain is in the loader's read,
which a start from memory doesn't show. It had to show no loss:

| | Menu | Storage | Applications ready | Shell takes over |
| --- | ---: | ---: | ---: | ---: |
| As today | 91 (90–94) | 308 (308–312) | 375 (370–380) | 550 (540–570) |
| `small_parts` | 92 (91–94) | 312 (308–342) | 375 (360–410) | 560 (550–590) |

Same devices, numbers, modules and kernel lines. A Game Boy game opened, ran at 60 pictures a second with sound and closed as usual. Not tried there: a demanding game.

So with all three only the network packet costs more, 7 percent. Everything else is even or lower.

**Who needs what is left out:** of the 887 arm64 programs in build 18's SYSTEM, only `ip` and systemd's shared library contain a `bpf()` call, and none contains
io_uring's. systemd isn't PID 1 here and CGROUP_BPF is already out. Packet filters and seccomp filters (the browser's closed box) don't
use the call and stay. **Not searched:** programs outside SYSTEM, which are ports with their own libraries, PortMaster and Tailscale. A program that asks for either gets "not available", as on an older Linux.

Owed: the complete guest, then eight starts each way from memory on A, a game's frame times on C before and after, and a file copy over Wi-Fi and USB.

## Bytes before the menu

Every start reads the whole kernel before the menu: 42 ms for each packed MB at 23.8 MB/s. Written on
2026-12-26, four switches in [kernel.sh](../tools/system/kernel.sh). `a53_plain` and `drop_unreached` are on since build 23, `unused_parts_off` is **on for build 25, on no unit yet**, `on_demand` is off. Each needs the modules of its
own build. Counted on top of `small_parts`, `nameless`, `unused_calls_off` and `only_a53`, packed with `branch.py` and zstd 19:

| Kernel | Packed bytes | Less | Card time (E) |
| --- | ---: | ---: | ---: |
| Those four | 4,236,293 | | |
| Those four and `a53_plain=1` | 4,156,083 | 80,210 | 3.4 ms |
| Those four and `drop_unreached=1` | 4,026,127 | 210,166 | 8.8 ms |
| Those four and all three, `on_demand=1` too | 3,638,109 | 598,184 | **25.1 ms** |

**The order to turn them on.** 1 and 2 go into build 23 together, 3 only when a unit has run that:

1. `small_parts` (on for the build after 20), `nameless`, `unused_calls_off` and `only_a53`. The bytes above count on top of them.
2. `a53_plain` and `drop_unreached`: 290 KB, about 12 ms. They only leave out what never runs. No work moves.
3. `on_demand`: another 308 KB, about 13 ms. It moves work, so it counts only if applications are ready no later.

**`drop_unreached`** ([patch](../tools/system/drop-unreached.patch)) gives every function and table a section of its own and lets the linker
drop what nothing refers to. Linux has the option for other processors, not for arm64. The patch names what only a table or a script finds,
so it stays: exception and alternative tables, initcalls, boot parameters, firmware names, the clock and interrupt tables. It also saves 0.5 MB of RAM.
The names of the built-in drivers stay too, for `modprobe`. They leave the kernel after the link, so they cost nothing on the card. The first version
lost them, and only the kernel step's own look at `modules.builtin` noticed.

After each build [kernel.sh](../tools/system/kernel.sh) links once more and lists what the linker left out: 8,834 pieces on 2026-12-26, all of them functions,
constants, variables or notes that never reach the kernel. A table among them stops the step, whichever linker it is.

**`a53_plain`** ([patch](../tools/system/a53-plain.patch)) leaves out the second form of each atomic and each register read. Linux keeps both and picks one
at the start. A Cortex-A53 has only the plain atomics, and this board's interrupt controller is a GIC-400. So a check
starts the kernel on QEMU's `virt,gic-version=2`: with version 3 it stops before it can say why.

**`on_demand`** ([list](../kernel/rocknix/trim/bird-on-demand.config), [what it changes](../kernel/rocknix/trim/expected/on-demand.tsv)) makes a module of what no start uses
before the menu and somebody may use later. Nothing is lost. Linux loads the module when it is first asked for:

| Part | Who uses it | When it loads |
| --- | --- | --- |
| IPv6 | Wi-Fi, USB network | With the Wi-Fi driver ([console.sh](../tools/system/console.sh)). `bird-network.sh` loads it in front of the network services when that driver is missing or late, because they look for it once, when they start. Else with the first program that asks |
| Packet filter, bridge, tunnels, routing for others | Tailscale, tethering | With the program |
| Kernel's own configuration in `/proc/config.gz` | a person looking | `modprobe configs` |
| Encryption nothing here uses by itself (SM3, SM4, SHA-3, BLAKE2, LZO, AES for chips without AES instructions) | a VPN, a file system somebody mounts | On the first call |
| Rare file systems, their name tables | a USB drive | On the mount |

These stay in the kernel, although a start doesn't need them: FUSE and CUSE, the sound sequencer and HID, because our own table of device numbers
lists them, and hashes for programs, because the early check of a release asks the kernel for them. Nor does anything move that iwd and
bluetoothd ask the kernel for: AES, GHASH, MD4 and ciphers for programs (12 KB packed, 0.5 ms). A Wi-Fi login must not wait for a module.

**Before it goes on:** [20 first Wi-Fi logins](WIFI.md#twenty-first-logins) and [pairings](BLUETOOTH.md#twenty-first-pairings) with
each kernel, on a handheld. In the emulator both kernels did the same, and a pairing loads the same modules with each.

**`unused_parts_off`** ([list](../kernel/rocknix/trim/bird-unused.config), [every option it changes](../kernel/rocknix/trim/expected/unused-parts.txt)), written
2026-12-26, on for build 25. It leaves out for good what nothing on this handheld can use. On build 23's kernel the card's file goes from 4,181,745 to
4,022,223 bytes: **159,522 less, 6.7 ms (E)**, and 0.4 MB of RAM. No module goes. What each cut takes away, looked for in build 18's 9,374 system files, our own programs and the board's
device tree:

| Out | Who would miss it |
| --- | --- |
| ethtool's second interface (netlink). The first, `ioctl`, stays | Only NetworkManager knows it, for settings of wired cards that nobody can make here |
| Sorting packets by rules (`tc filter`, `tc action`) | NetworkManager for settings nobody can make here. No `tc` is on the card |
| A network set up from the boot line (`ip=`) | A handheld without a card |
| The TV's remote over HDMI (CEC). Our HDMI driver is built without it already | [Left out on purpose](HDMI.md#left-out-on-purpose) |
| What the handheld can look like to a **computer** at the other end of its cable: three more kinds of network card (ECM, EEM, RNDIS) and a device a program makes up (FunctionFS) | Nobody: the cable link is NCM and card mode a drive, and both stay. **What a person plugs into the handheld is not touched:** every USB network adapter, pad, drive and sound card has a module of its own, and the list of modules is the same with and without this |
| Watching a whole file system (fanotify) | Nobody. inotify stays |
| The page tables of 32-bit address translators | No part here has one. The driver of the chip's own translator stays, though no device is behind it: the display's reads pass through that block, and without a driver Linux may switch its clock off. It costs about 0.1 ms |
| Drivers for chips on other boards: EEPROMs, switches for signals, another PWM block, the message box to a second processor, SPMI, eMMC helpers, an LED behind a regulator, a backlight on a pin | Hardware nobody can plug in |
| Ten ways for a light to blink by itself (network, processor, pattern and so on). Steady, `timer`, `heartbeat` and the card's own stay | Nobody: ours only switch the two lights on and off |
| Reading a sensor as a stream, a processor trace, turning the text console around, the penguin | Nobody |

`uleds` stays, though nobody uses it: without it five other files in `/dev` get another number. `perf` (52 KB packed) stays for our own measuring, and the text console because
programs look for `/dev/tty0`.
**Owed:** A, and `tools/cloud/check-tv.py` once `tv_out` and this are on together.

**Sound as modules: weighed on 2026-12-26, not built.** The sound core and the codec's driver are the largest part left that no menu needs: 123,183 packed bytes and 3.1 million
instructions, about 6 to 9 ms to the menu (E, an Image built and counted in the emulator). Applications would gain almost nothing, because the same bytes are read a little later.
What speaks against it: the headphone jack takes the second input number, so without the codec the volume keys, the lid and the gamepad all move down by one, and `event4` stands
for the gamepad in our programs and in people's emulator settings. Menu sounds would have to wait for SYSTEM, and a missing file would mean a silent handheld. It would need a
patch that keeps the jack's number free. Worth another look only after `on_demand` has shown on units that parts as modules are always there in time.

**The checksum in the card's kernel file stays.** Reading the file, not unpacking it, sets the pace in the loader, and the checksum is what notices a bad read. zstd's highest
levels and longer windows save under 600 bytes.

**Checked with two compilers (2026-12-26):** Ubuntu's GCC 14.2.0 with binutils 2.42, and our own pair, GCC 14.4.0 with binutils 2.43.1. Both leave out the same 8,834 pieces.
With and without `drop_unreached` every table that Linux finds by its place has the same length, among them all 625 initcalls, 210 parameters and 370 names of built-in drivers.
Neither kernel holds an atomic of Armv8.1, and in both the linker repaired every place of Cortex-A53 fault 843419. Our own pair's kernel then went through three
complete starts, with the results below, and `modprobe` knew each of the 370 names.

**Checked in the emulator (2026-12-26):** every device keeps its number in three starts each at three bus speeds. Complete starts to applications ready, each kernel with its own
modules, against today's kernel with its 9,287 names in `/sys` and `/dev`: the same numbers, the same 72 voltages and charger values, no new error line, no new name.

- `nameless`, `unused_calls_off`, `only_a53`, `a53_plain` and `drop_unreached`: 40 names less. They are the two doors that are closed (`/sys/fs/bpf`, FUSE's setting for
  io_uring, eight settings of a lock only BPF uses), a driver for an interrupt controller we don't have, and each module's `sections` and `notes`, which are for debuggers. Nothing
  of ours reads them.
- `unused_parts_off` on top of build 23's: 113 names less, all of the drivers and doors above, the same 72 values, and one number that moves: `/dev/watchdog0` gets another major number
  because CEC no longer takes one. Linux hands it out at each start and nothing of ours names it.
- With `on_demand` too: 255 names less, all of parts that come as modules now. Before applications are ready Linux loads only the USB host drivers, as today.

**Owed:** A.

## Overlays without a write

`known_upper=1` in [kernel.sh](../tools/system/kernel.sh), on for the next build, **installed nowhere** (not in build 16). `bird-mounts` puts six
overlay folders over `/storage` at every start, before applications are ready. For each one stock Linux
empties and makes a work directory again, then a temporary file, a whiteout and an attribute, only to learn what the
file system below can do. `/storage` is ext4 in an image file on the card, so the answer is always the same.
[overlay-known-upper.patch](../tools/system/overlay-known-upper.patch) takes ext4's abilities as known
and keeps a work directory that is already empty. One with something left in it is cleaned as before.
In the guest a mount wrote 152 sectors and now writes none.
[check-overlay-upper.py](../tools/cloud/check-overlay-upper.py) repeats it in about ten seconds. It also uses
the mounted overlay, leaves its work directory dirty and checks the file system afterward.

## Random numbers before PID 1

`trng=1` in [kernel.sh](../tools/system/kernel.sh), on for the next build, **installed nowhere** (not in build 16).

PipeWire can't go on until the kernel's random numbers are ready. That waited for
[bird-init's seed](SUPERVISOR.md): the old one is credited only once a new one is safely on the card, so the
audio start waited for one `fsync` through ext4, the loop device, exFAT and the card. On A that ended 670 to 780 ms
after Linux starts. The same `fsync` commits `/storage`'s journal, and the overlay mounts of the same moment, which also
wrote there, took 79 to 164 ms instead of about 45 in 12 of 77 starts on 2026-12-23. All 12 had late random numbers
and applications ready at a median of 890 ms instead of 790.

The H700 has its own generator, in the crypto engine whose driver we loaded as a module. Built in, with its
generator switched on, it fills the pool in one request of the driver's probe. The seed still comes from the card and
is mixed in, and bird-init writes its replacement 10 s later. `/chosen/rng-seed` from the loader would do the same, but
needs a loader file and the same generator. If the engine never answers nothing waits for it: the driver gives up after
3 s and the seed is credited as before ([check-random-ready.py](../tools/cloud/check-random-ready.py), guest).
The kernel file grows by 5.8 KB (0.25 ms). Installed modules of build 15 and 16 fit, except `crypto_engine` and
`sun8i-ce`, which are refused because they are built in now.

**On A (2026-12-23, from memory, once per kernel):** the probe takes 0.5 ms, the pool is ready at 98 ms, `/init` starts at
126 ms. Two reads of 1 MiB from `/dev/hwrng`, 41 KB/s: ones within 1.7 sigma, chi-square 239 and 256 for 255 degrees of
freedom, no 32-byte block twice. That is a sanity check, not a certification.

**Both, on A** (medians in ms after Linux starts, eight starts each in turn, from memory, build 15's SYSTEM):

| | Build 16's kernel | With both | With both and [bird-ready in one process](BOOT_STAGES.md) |
| --- | ---: | ---: | ---: |
| Usable menu | 128.5 | 129.5 | 130.5 |
| Storage ready | 430 | 428 | 428 |
| Applications ready | 800 (790 to 910) | 780 (770 to 920) | **715 (710 to 730)** |
| Starts with slow mounts | 2 of 8 | 1 of 8 | 0 of 8 |
| Random numbers ready | 675 | 98 | 98 |
| Sectors written by 29 s | 381 | 185 | 206 |

The middle column still has the old bird-init, which syncs its seed during the start. The last one doesn't.

## Three-level page tables

2026-12-22. **A trial, off by default. No unit has run it.** An address in our
kernel has 48 bits and four levels of page table. With 39 bits it has three:
512 GiB for each process and as much for the kernel, on a handheld with 2 GB.
Android has long shipped arm64 this way and nuubOS runs an H700 on it, so the
emulators here have met it before.

`va39=1` in [kernel.sh](../tools/system/kernel.sh) merges
[bird-va39.config](../kernel/rocknix/trim/bird-va39.config) and stops the build if
anything but [five symbols](../kernel/rocknix/trim/expected/va39.tsv) changes.
It is not a configurator option: no player needs the wider space, so one of the two
stays and the other goes.

**What it gives (host and guest).** Both kernels are the full 7.0.11 recipe with
Ubuntu GCC 13.3, not the pinned SDK. The guest runs them with a serial console
added. Its times count instructions at 2 ns each, median of nine rounds, two runs
within 1%. [check-va39-guest.sh](../tools/cloud/check-va39-guest.sh) repeats it.

| | 48 bits | 39 bits |
| --- | ---: | ---: |
| Image, bytes | 15,171,592 | 15,171,592 |
| Image.lz4, bytes | 8,070,120 | 8,067,333 |
| MemTotal, KiB | 2,045,696 | 2,045,768 |
| Page tables of 40 small programs, KiB, n=2 | 1648, 1676 | 1372, 1372 |
| Page tables of a process laid out like a PSP game, KiB, n=2 | 352, 356 | 344, 348 |
| Page tables of RetroArch with Gambatte (Ubuntu's build), KiB | 380 | 372 |
| Page tables of PipeWire (Ubuntu's build), KiB | 72 | 64 |
| Fork and exit, µs | 346 to 349 | 336 to 339 |
| Start a program and exit, µs | 775 | 765 |
| Page fault, ns | 6770 | 6755 |

So each process saves two 4 KiB pages, whatever its size: one for the low half of
the address space, where the program is, and one for the high half with its
libraries and stack. At the menu that is about 0.1 MB in all.

**What a TLB miss saves: little.** The A53 looks an address up in a small first
TLB, then in a [512-entry one](https://documentation-service.arm.com/static/5e9075f9c8052b1608761519),
and then walks the tables. A [64-entry walk cache](https://chipsandcheese.com/p/arms-cortex-a53-tiny-but-important)
keeps the pointers to last-level tables, each of which covers 2 MB.

| Walk | Table reads, 48 bits | 39 bits |
| --- | ---: | ---: |
| 4 KiB page, walk cache hit | 1 | 1 |
| 4 KiB page, walk cache miss | 4 | 3 |
| 2 MB block, so the kernel's [RAM map](IDLE_MEMORY.md#large-pages-for-the-ram-map) | 3 | 2 |

The walk cache reaches 128 MB, and our heaviest games hold under 190 MB in all, so
most walks already need one read. The read that goes is the top one, which nearly
always sits in a cache: a few cycles, not a trip to RAM. This is analysis. The A53
cannot count walks, so only frame times on B can settle it.

**Programs (source, at our pins).** Over 60 source trees and DraStic's binary, read for
fixed addresses, high hints, address tags and large reservations.

| Program | What it asks for | Verdict |
| --- | --- | --- |
| PPSSPP | 8 GiB to find an aligned 4 GiB, then fixed maps inside it. Fallback address 0x2300000000 | Fits |
| Flycast | 4 GiB and its context, fixed maps inside | Fits |
| mupen64plus-next | A 32 MB code area in the core. paraLLEl's RSP reserves 1 GiB | Fits |
| Yabasanshiro, PCSX-ReARMed, PicoDrive, puae, DOSBox Pure | Code anywhere or near the core, RAM at hints under 4 GiB | Same as today |
| Other cores, RetroArch, OpenBOR, SDL, MPV, PipeWire, Mesa 24.0.9, glibc 2.41 | Nothing fixed | Same as today |
| LuaJIT (MPV, KOReader) | Any address under 47 bits | Fits better: today the kernel's first offer lies above that, so it asks again at random addresses |
| DraStic | Shared memory at address 0, then maps over its own | Same as today |
| DSperate (planned) | 4 GiB for each view | Fits |
| Box64 | Looks at its own map and picks a 39-bit layout. Only the Wine path wants addresses above 0x700000000000, and we ship no Wine | Works, see below |
| Box86 and 32-bit ports | 4 GiB of 32-bit space | Unchanged |
| Mono, Java, Python (inside ports, not pinned by us) | Java's heap goes low. ZGC adapts | Work, see below |

Nothing breaks in source. An x86-64 program that insists on an address above 512 GiB
would fail under Box64. None is known.

**Ran in the guest on both kernels:** the mapping pattern of each JIT above, a
32-bit program, our LuaJIT with its compiler on, our Box64 with threads, a 4 GiB
reservation and a low mapping in two x86-64 programs, bird-init as PID 1
([check](../tools/cloud/check-bird-init-guest.sh), 39 bits only), and from Ubuntu
24.04 RetroArch with Gambatte and mGBA, Mono's compiler, Java 21 with its default
collector, G1 and ZGC, and PipeWire. Same results on both. PPSSPP, Flycast, N64,
Saturn, DraStic and Mesa have not run on 39 bits here.


**Task 87, cloud artifact reconciliation (analysis at `706ae059`).**
The earlier guest results used Ubuntu RetroArch/cores; current rootless
birdOS recipe builds of Gambatte, Gearsystem, PCE Fast, Snes9x,
ProSystem, Fake-08 and TIC-80 exist, distinct from a canonical SDK build.
The saved full-default VA48 Image lacks PL011; the available generic
guest Image has VA52. No matched VA48/VA39 pair was retained here. Build
a disposable pair from one source/config with PL011 in both and exactly
the five expected VA39 symbol changes. The built Yabasanshiro core
has only loader/metadata evidence; its GLES dependency needs a real
rendering context, not the available GLVND forwarding library. The
full independent SDK/frontend and GPU-dependent runtime remain
unqualified.

Smallest new normal core comparison: the rootless ProSystem core
(239,328 bytes, SHA-256 prefix `2eeedc398335`), the existing original
`Test.scan.bin` from [replay-fixtures.py](../tools/a53/replay-fixtures.py),
and [core-observe](../tools/a53/core-observe.c). With the same matched
loader/libc in both disposable guests, put those three files in the
runner's extra directory and observe 120 warm and 240 measured calls
with the same pulsed input. Require successful load/close, genuinely
changing pictures and matching callback counts/signatures in the saved
guest logs; the runner's synthetic checks alone do not compare them.
This is a software-core compatibility check, not JIT, audible audio,
physical timing or a decision to adopt VA39. No new guest has run.

**Decision.** Worth having if B shows no loss, for the memory and the faster fork.
Not a speed-up to expect in games.
Check B23. If it passes, `va39` and
the fragment go and the recipe sets 39 bits itself.

**The larger limit is the page size.** 512 TLB entries of 4 KiB reach 2 MiB. That is a
PlayStation's RAM and a sixteenth of a PSP's. The resolved default Task 65
cloud kernel config (host, `e10b1b5`) uses 4 KiB base pages, anonymous THP with
`TRANSPARENT_HUGEPAGE_MADVISE`, `SHMEM_HUGE_NEVER` and `TMPFS_HUGE_NEVER`;
`HUGETLBFS` is off. The current bird-init /dev/shm mount has no huge-page
override. This describes construction, not live policy or realized pages.

**Analysis / pinned source (task 88).** Review of native emulator providers
from `tools/system/cores.lock` pins (archive-verified inputs for the first
two rows; exact pinned public source files for additional rows):

| Provider | Ordinary emulated memory and current advice |
| --- | --- |
| PCSX-ReARMed (`228c14e1`) | H700 selects ARM64 ari64 and NEON GPU. The private anonymous allocator already advises large pages for allocations of at least 2 MiB (`libpcsxcore/psxmem.c`). This covers nominal main RAM plus 64 KiB, nominal GPU memory plus 4 KiB, and the 16 MiB ARM64 pointer lookup allocation (`libpcsxcore/new_dynarec/pcsxmem.c`, `plugins/gpulib/gpu.c`). Smaller BIOS/scratch allocations do not qualify. The separate nominal 16 MiB code area is not evidence of additional large-page coverage. |
| Flycast 2021 (`603814c9`) | The libretro virtual-memory allocator uses shared mapped backing and mirrored views (`core/libretro/vmem_utils.cpp`). Dreamcast RAM/VRAM/ARAM total nominally 26 MiB (16+8+2); the backing has 56 MiB logical capacity. Capacity is not RSS. The active sizes are multiples of 2 MiB, but reservation alignment is only 64 KiB and the views do not prove 2 MiB eligibility. No large-page advice was found in the reviewed core sources; the separate nominal 16 MiB code cache is not evidence of additional coverage. |
| PPSSPP (read in 1.20.2, `afbc66a3`) | `Core/MemMap.h:75–83` declares 32/64 MiB RAM, 2 MiB VRAM and 16 KiB scratch; `Core/MemMap.cpp:86–111,138–185,306–317` splits the ordinary RAM views (31+1 or 31+31+2 MiB) and reuses backing offsets for aliases. Unique normal backing is 34/66 MiB plus scratch (optional null page 64 KiB), not the sum of virtual views. `Common/MemArenaPosix.cpp:54–98,112–128,138–159` shares a temporary shm/file backing and places the view base on a 4 GiB virtual boundary; reservation capacity is not RSS. No large-page advice in the reviewed mapping path. |
| Mupen64Plus-Next (`7c7f1106`) | `mupen64plus-core/src/device/memory/memory.c:221–310` first attempts a 512 MiB POSIX backing arena (allocation/virtual capacity, not RSS) aligned to 64 KiB for RDRAM host-pointer import, then falls back to compressed ordinary allocation. `main/main.c:1421–1437,1682–1692` selects 4/8 MiB of active RDRAM depending on title/expansion setting; `device/rdram/rdram.c:126–141` zeros exactly that capacity at power-on. No large-page advice in reviewed data allocation path. |

**Additional Mupen data-only analysis, `9729e94`:** the selected H700
AArch64/GLES3 build uses the pinned allocator, not another SoC's
mapping. With 2 MiB-aligned base, 4/8 MiB contains 2/4 full regions;
otherwise 1/3 wholly interior 2 MiB regions and two edge fragments
(total 2 MiB). Advising only wholly interior active, fully initialized
RDRAM could avoid rounding extra neighboring data; neither actual
alignment/fallback nor promotion has been measured. Do not advise the
entire sparse 512 MiB capacity. Retain host-pointer import, expansion
memory choice and kernel policy. Measure actual AnonHugePages, PSS/RSS,
allocation fallback and paired ordinary gameplay latency/saves on native
SYSTEM before any provider-only proposal. Source-only at exact pin;
no code-memory or protection changes, guest run, or defaults.

**Additional PPSSPP analysis, `5618f80`:** exact pin in `providers.sources`,
selected PPSSPPSDL build (`providers.sh:77–99`). The initial scratch
backing shifts the ordinary VRAM/RAM file offset by 16 KiB (80 KiB with
the optional null page), despite aligned virtual bases. The remaining
31 MiB segments preserve that offset mismatch. The pinned kernel's
`include/linux/huge_mm.h:211–236` requires congruent file/virtual
alignment for huge file-backed mappings; `mm/shmem.c:628–667` also
requires an eligible policy. The default resolved `shmem/tmpfs=never`
and `/dev/shm` mount with no override do not provide this. Merely
changing global shmem policy does not solve the alignment and would
change unrelated users. Retain current policy and normal mapping.
Before any provider-specific experiment, measure per-region PSS,
`ShmemPmdMapped`, page counts and paired `play-trace --tlb` on B;
check mirror consistency, ordinary gameplay, saved-data reopening
and memory pressure. No resolved provider preprocessor or guest
mapping experiment here.

A completely populated, suitably aligned region has no additional rounding
cost; promotion of a sparse 2 MiB region can instead consume up to 2 MiB
minus 4 KiB more than one populated base page. Existing PCSX-ReARMed advice
covers more than console RAM alone, but advice does not guarantee promotion.
Retain the current policy and mapping behavior: no global shared-memory
policy or code-memory protection change is justified by this review.
Proposed next: measure realized large pages, peak memory and matched
frame-time/input-latency distributions with `play-trace --tlb` on B before
considering any provider-specific change. No cloud timing, TLB result,
RSS delta, emulator execution or hardware test was obtained for task 88.

## Maintained kernel branch screening (task 22)

**Proposed / host, 2026-12-21.** [kernel.org](https://www.kernel.org/)
listed 6.18.y as the newest longterm line, older than 7.0, and no
post-7.0 longterm line. Screened current stable 7.3.10, not a longterm
recommendation. Used the published archive SHA-256
`42d0e97a7573f377b98f372b69a71c4e7551c9694937917134f076d4961030a1`
and the existing locked ROCKNIX patch archive. Kept the production pin.

Replayed the 23 selected vendor patches in recipe order, then six
`tools/system` patches and three `kernel/rocknix/trim` patches. Dry-run
each with `patch --forward --batch --fuzz=0 -p1`; apply only if all its
hunks match, then continue to diagnose the remainder. Offsets are
allowed, no fuzz or partial patch application. A blocked predecessor can
explain downstream context failures; this is a screening result, not a
refreshed stack.

| Patches | Disposition on 7.3.10 |
| --- | --- |
| Mainline 0005 RTL8733BU | Blocked: the patch targets the removed `btusb.c`; the new tree has `btusb_main.c`. |
| H700 0002, 0003 | Blocked: mixer, TCON and H616 display changes no longer match; an SRAM binding hunk looks already applied. |
| H700 0007, 0010, 0111, 0126, 0127, 0140, 0150, 0152, 0153, 0154, 0204 | Blocked: context in the RG35XX board DTS chain; re-evaluate after rebasing the shared display and board changes. |
| H700 0008, 0110 | Blocked: PWM defconfig/Makefile and panel Kconfig/Makefile context, respectively. |
| H700 0009, 0040, 0124, 0144, 0155, 0200, 0901 | Applied in the partial tree, with zero fuzz. |
| System axp717, h700-power, h700-usb, h700-pll, h700-codec, axp717-reason | Applied in the partial tree, with zero fuzz; this does not supersede recipe driver hash checks. |
| Trim exfat-dir-plug, sun4i-panel-orientation, omit-slab-sysfs | Applied in the partial tree, with zero fuzz. |
| System exfat-rename | Not replayed: added later. Drop it when the new tree's `exfat_init_ext_entry` sets `es->num_entries` itself, as torvalds/linux does. |

**Host check:** 16 applied, 16 blocked. `olddefconfig` on the partial
tree (Debian AArch64 GCC 14.2.0-19 / binutils 2.44, with the current recipe
settings) loses `DRM_PANEL_MIPI` and `PWM_SUN20I` compared with the
7.0.11 H700 seed, consistent with the blocked driver patches. It keeps
`DRM_SUN4I`, namespaces, seccomp and the three unchanged Task 21
settings. No full resolved-config comparison, H700 Image/DTB size or
QEMU result is available: building the partial tree would compare a
different driver set. Next, resolve the supported display/PWM and board
patches before producing a size delta or testing a guest. No pin, device,
or installed state changed.

**Proposed follow-up, 2026-12-21:** A separate replay used ROCKNIX
[`b6415cc4`](https://github.com/ROCKNIX/distribution/tree/b6415cc4e154c04edb6b72f16dafe8576adc4730)'s
7.3.9 common patch directory and H700 directory on the same verified
7.3.10 archive, followed by birdOS's existing patches. This selects
the newer patch directory for the experiment, not ROCKNIX's default
kernel recipe. Retained the existing exclusions for legacy PWM/ADC
helpers, unrelated MSM/Rust changes and the vendor OTG workaround.
Same zero-fuzz, all-or-nothing per-patch procedure: 26 applied, 16 blocked,
and one reverse-matched (43 checked; this is a larger patch set, not a
paired total). No patch from this experiment entered the build.

- The refreshed Bluetooth patch now applies to the split driver. The
  H616 PWM patch also applies, but introduces `PWM_SUN8I`, not the
  old seed's `PWM_SUN20I`. Running `olddefconfig` on the partial
  tree with Debian AArch64 GCC 14.2.0-19/binutils 2.44 does not carry
  the old setting forward.
- Display patch H700 0002 still rejects mixer/H616 hunks and 0110
  still rejects panel Kconfig. Rebase these first, then retry the
  dependent DTS and display-suspend patches (notably 0161/0162).
- birdOS's PLL patch reverse-matches after the newer vendor stack,
  which includes PLL-registration changes in 0164 and 0166. A refresh
  must check the linked notifier order rather than applying both copies.

This narrows the remaining work but is not a matched H700 Image/DTB or
QEMU comparison. Keep Task 22 open and leave the installed configuration
and production pin unchanged.

**Proposed panel refresh, 2026-12-21:** On the same SHA-256-verified
7.3.10 source, the newer ROCKNIX H700 0110 patch failed only at its
Kconfig context. Regenerate that hunk by inserting its unchanged
`DRM_PANEL_MIPI` stanza immediately before `DRM_PANEL_NEC_NL8048HL11`;
keep the other hunks byte-for-byte. The full refreshed patch passes
`git apply --check` and applies with zero fuzz. After also applying
birdOS's existing `sun4i-panel-orientation.patch`, the H700 seed retains
`CONFIG_DRM_PANEL_MIPI=y` through `olddefconfig`. The individual
`drivers/gpu/drm/panel/panel-mipi.o` target builds with Debian AArch64
GCC 14.2.0-19 and binutils 2.44. GCC warns that the DSI probe switch
does not handle the newer `MIPI_DSI_FMT_RGB101010` value; cover supported
panel formats and define unsupported-format behavior before adoption.

This clears the stanza placement and object compilation, not the
HDMI/LCD patch 0002, the dependent board DTS chain, or device display
validation. No full Image, DTB, guest result, pin change, or integrated
panel patch.

**Proposed ordered display replay:** Two context-only edits in H700 0002
retain the upstream plane-array sentinel (`plane_cnt + 1`) and DMA
setup while letting the vendor mixer changes apply. Apply the compound
patch in order on a throwaway tree: the output-port hunk consumes a
label added earlier in the same file, which the previous dry-run did not
see. The whole refreshed 0002 applies at zero fuzz and both
`sun8i_mixer.o` and `sun50i_planes.o` compile. H700 0007 now applies too.
In a fresh ordered replay, reanchoring the unchanged `&pwm` status
block in 0010 lets the stack reach 0126 after 0110/0111 and 0124. The
remaining 0126 rejects concern SD and USB regulator/device-tree context.
They need a board-specific port, not another context-only guess. No
regulator settings, build recipes, kernel pins or installed state changed.

**Proposed device-tree replay:** The ordered 7.3.10 replay now gets through
all selected ROCKNIX patches. In 0126, retain the MMC aliases and SD power
stanza; the RG35XX-H-only USB host subsection is already upstream with the
same GPIOs, electrical properties and supply chain under a different label.
Reanchor the matching MMC properties (0127), the exact gamepad block (0140),
and the unchanged USB, serial and RTC additions (0152/0153/0156). The
downstream suspend patches 0159–0166 then apply in order. Reuse the upstream
vendor PLL ordering patch instead of applying the reverse-matching birdOS
copy; the linked-order check still needs the finished Image.

**Host, Debian AArch64 GCC 14.2.0-19 / binutils 2.44:** The compiled
RG34XX-SP DTB with crash-log overlay passes `h700-pad.py --check-board`.
It is 50,618 bytes, +1,438 relative to the recorded 7.0.11 rootless control
(49,180), SHA-256
`1cd56d155b51889849f50f06da726769862ac76d3cb06556c4d502f19e65d001`.
The decoded tree exposes the intended three MMC aliases, the SD supply and
USB VBUS phandles. Compared with the checked-in 7.0.11 seed, the resolved
candidate has 47 additional, 40 absent and five changed assigned symbols,
including the PWM option rename and the guest-only PL011 console. Panel,
seccomp and the three unmodified Task 21 settings stay enabled. This is a
seed comparison, not a comparison of full production configurations.

**Remaining build blockers:** The fixed ARM64 XOR transform refuses the
missing old header (7.3.10 moved RAID XOR to `lib/raid/xor`). Kept upstream
selection for this exploratory build. Although the old `h700-usb` and
`omit-slab-sysfs` patches apply at zero fuzz, the first errors are an
undeclared `phy2` and a wrongly nested SLUB work function. As controls,
the USB PHY object compiles with only vendor patch 0160, and SLUB compiles
with the upstream source and header restored. Rebase these production
changes before comparing Image or booting the acceptance guest; no Image
or QEMU result yet. No changes to production wiring, patches or pins.

**Proposed leaf-object refresh, 2026-12-21 (host):** Three isolated checks
on the SHA-256-verified 7.3.10 archive cleared the previous compiler and
source-placement failures individually. All used Debian AArch64 GCC
14.2.0-19/binutils 2.44. None changed the 7.0.11 recipe or proves that the
whole 7.3.10 tree links or boots.

- **USB PHY:** The unpatched 7.3.10 driver is byte-identical to the
  production post-vendor 7.0.11 input (`39d04e1f…` in `kernel.sh`).
  Apply our current patch to those exact bytes to obtain the reference
  (`6e744d25069d1b9eeee7c05f3c1bcbc2978a35d901b098a200e03ed16f21834a`).
  For the new vendor stack, apply 0160 first; diff that result against
  the reference to get a contextual patch with the already-applied
  clock change omitted. The new patch passes `git apply --check` and
  reproduces the reference byte-for-byte. `phy-sun4i-usb.o` compiled;
  `check-phy.c` passed 50 modeled clock/reset paths, including injected
  failures and optional clocks. This preserves the driver source, not
  evidence of VBUS, host/device switching or suspend on H700.
- **SLUB:** Replace the positional insertions with anchors at the actual
  functions. Select the no-sysfs stubs in `mm/slab.h`; guard
  `count_free` and `count_partial` with `SLAB_SUPPORTS_SYSFS`, leaving
  `node_nr_objs` and `count_partial_free_approx` for `get_slabinfo`.
  With the same tier-one-derived config, `mm/slub.o` text changed
  from 65,083 to 59,302 bytes (−5,781). It still exports
  `get_slabinfo`, which `mm/slab_common.o` still references; the slab
  sysfs symbols are gone. A separate `DEBUG_FS=y` compile retained the
  debugfs cache hooks and late init. These are object/symbol checks, not
  a guest check of `/proc/slabinfo` or an Image-size measurement.
- **RAID parity selection:** On the moved `lib/raid/xor/arm64/xor_arch.h`
  (SHA-256
  `eb3aae4a781832afe78ffa14e35ac76ada8bb3c681402aace4e82e8d75e27406`),
  a diagnostic build replaced the body of `arch_xor_init` with
  `xor_force(&xor_block_32regs)`. This uses the existing upstream forced
  route, which bypasses calibration; the parity implementation is
  unchanged. The core object referenced only `xor_block_32regs` after
  the edit, versus four templates before, and the selected definition
  compiled. The tier-one-derived configuration did not enable
  `XOR_BLOCKS`; RAID-456 was enabled only for that compile check. Verify
  the resolved matched config before attributing any work to this path.

Next: replay the three changes together with the refreshed H700 patch
stack, verify the linked PLL notifier order, compare full Image and
compressed sizes, and boot the QEMU supervisor fixture. The candidate
stays unpinned; no hardware or installed state changed.

### Combined 7.3.10 replay (task 22)

**Proposed, not integrated.** [kernel.org's longterm list](https://www.kernel.org/category/releases.html)
still has no post-7.0 longterm line. This experiment keeps the same
7.3.10 stable archive and the newer ROCKNIX b6415cc4 patch set. The
ROCKNIX archive SHA-256 is
`c6fcfc1ed31be08be476aaa63dfee226407b92fc87a9bf9a6156acd9d827212b`.
Use the split Bluetooth patch from 7.3.9 rather than running the
old mainline duplicate. Unselected MSM/Rust and legacy PWM/ADC patches
and the production OTG exclusion still do not enter the replay.
No production inputs or installed state change.

| Piece | Combined replay disposition |
| --- | --- |
| ROCKNIX/H700 stack | 34 selected patches in order. The display mixer changes retain the upstream plane sentinel and DMA setup; the v1/v2 panel stanza keeps its existing semantics at the new Kconfig anchor. Reanchored PWM, MMC, gamepad, regulator, serial and RTC hunks; the RG35XX-H USB fragment already matches the upstream electrical settings. |
| birdOS USB and SLUB | Use the byte-identical USB reference from the earlier leaf-object check. Add the no-sysfs guards at the functions, not line offsets. The linked SLUB object still provides `get_slabinfo`. |
| birdOS codec | The original zero-context insert landed in a register array on 7.3.10; move the two clock fields into `struct sun4i_codec` after `clk_module`. Keep the explicit delay header for newer vendor 0163. The unchanged cached-clock host check passed. Keep 0163's supply/GPIO sequencing and 100 ms amplifier waits; these do **not** satisfy the old no-sleep codec gate. Don't remove sequencing from build evidence. |
| exFAT directory plug | The old positional hunk put statements inside an `if` test. Restore the upstream directory source instead: it calls `exfat_blk_readahead`, which already pairs `blk_start_plug` and `blk_finish_plug` in `fatent.c`. This is source evidence of batching, not a card I/O performance comparison. |
| birdOS init order and supporting patches | Reanchor `deferred_probe_settle` at the deferred-probe initcall and `param_sysfs_builtin_add` at the builtin-param initcall; preserve the existing MMC transform before applying the init-order patch. AXP, small tables, rodata and panel orientation apply. The older PLL reorder reverse-matches the vendor pair; the linked check remains the gate. |
| Fixed ARM64 XOR transform | Does not apply to the moved source. Neither final relevant config selects `XOR_BLOCKS`, so the leaf forced-template experiment is not in this Image. No production XOR change. |

**Host configuration.** Re-resolve the pinned 02c34ee 7.0.11 recipe
and verify its config SHA-256 prefix `3a901c34faeb`, then compare
against the 7.3.10 resolved config with `scripts/diffconfig`
(not the checked-in seed). In the 7.3.10 size config there are 47
removed, 115 added and one changed assignment including disabled
entries. The guest lane adds the PL011 driver and console. The PWM replacement `PWM_SUN8I=y` is selected explicitly:
`olddefconfig` does not migrate `PWM_SUN20I=y`. The changed
surviving assignment in the size lane is `NETFILTER_NETLINK=m→y`. New
defaults include `SCHED_CACHE=y` and ARM64 errata entries. Panel,
FHANDLE, seccomp and the PID 1 prerequisites stay enabled.
This is a drift comparison, not proof the two source graphs are
identical.

**Host DTB.** Using the same crash-log and DRAM-voltage overlay set
as 02c34ee, the 7.3.10 DTB is **50,618 B (+1,438 B)**. Its SHA-256 is
`d2cdc3dafd864390085643824cad1a2a6a13152e354238f82f757ff5f493a859`.
The existing board validator passed and the decoded DTB preserved
the three MMC alias entries, TF2 rail and USB VBUS, native panel
compatible and LCD TCON. Its digest differs from the earlier
crash-log-only replay even though the byte count is the same.

**Host sizes (verified, Debian GCC 14.2.0-19/binutils 2.44,
LZ4 1.10.0).** The size lane does not enable PL011. The 7.0.11 row is
the earlier exact 02c34ee control with config and DTB re-resolved in
this run. Build both with the same KBUILD identity and `lz4 -9 -T1`.
Neither row is a canonical Buildroot SDK output. This measures the
whole staged kernel change, not the cost of one patch.

| Lane | Image B | Image.lz4 B | Linked text B | Overlaid DTB B |
| --- | ---: | ---: | ---: | ---: |
| 7.0.11 native reference | 15,302,664 | 8,102,874 | 11,365,433 | 49,180 |
| 7.3.10 native rehearsal | 15,722,504 | 8,355,962 | 11,745,353 | 50,618 |
| Difference | +419,840 | +253,088 | +379,920 | +1,438 |

The 7.3.10 native hashes are `d9dab735c3de` (Image),
`ddda2a14bfed` (LZ4) and `380f90c6ef4f` (config). The guest
lane is 15,788,040 B raw, 8,370,056 B compressed, with Image hash
prefix `424d7e1303fd`. Both linked CCU probes verified
`pll mux pll mux`. The codec and USB model checks passed.

**Guest (QEMU TCG, confirmed).** The current
`bash tools/cloud/check-bird-init-guest.sh IMAGE EARLY_ROOT LIBDIR`
passed on the 7.3.10 test-console Image, QEMU 10.0.13 `virt`,
Cortex-A53, 2 CPUs, 2048 MiB. The temporary root held the digest-checked
ROCKNIX BusyBox from the existing test inputs, using Debian AArch64
glibc as for the fixture binary. The unmodified bird-init fixture
reported PID 1 and devtmpfs, two readiness cycles, a transient unit,
cgroup kill, the shutdown post-hook and clean poweroff. The guest
uses QEMU's virt DTB, **not** the built H700 DTB, and no production
SYSTEM or module loading was exercised.

**Needs owner review before any pin change.** The build still emits
67 built-in export symbol-version warnings (for example
`put_pid_ns` and `filemap_check_errors`) under rootless genksyms.
Review those against a complete canonical kernel/module build before
claiming module compatibility. The newer vendor amplifier delays
also need explicit approval or a measured alternative before replacing
the production no-sleep contract. Needs Mac: full build/module and
both boot profiles, then a recoverable C run for real screen, audio,
storage, Wi-Fi/Bluetooth, USB and lid/resume. A successful rehearsal
does not change the production pin.

## H700 scheduling and timer options (task 27)

**Proposed, not installed.** The resolved control is Linux 7.0.11 from
the boot lock and current H700 recipe at 02c34ee. Buildroot's SDK is not
used for the host comparison. The boot log quoted below is a separate
physical observation on C, not a timing comparison of these options.

| Control setting | Proposal and reason | Device check |
| --- | --- | --- |
| Full preemption: PREEMPT, PREEMPT_COUNT and PREEMPTION on; LAZY, RT and DYNAMIC off. | **Keep.** Full kernel preemption is already enabled; there is no “enable full preemption” experiment to run. RT changes IRQ/locking behavior, not just scheduling granularity, and is not proposed without a measured cause. See Linux 7.0.11 kernel/Kconfig.preempt. | Keep matched scheduler wake-to-run tails and audio underruns as acceptance gates; use IRQ-disabled/preempt-disabled trace only to isolate an observed stall. |
| HZ=300, HIGH_RES_TIMERS and SCHED_HRTICK on. | **Compare 1000 alone.** Nominal busy tick interval changes from 3.33 ms to 1 ms. This can affect tick-driven accounting and scheduling, not the ARM counter, event IRQ or a high-resolution deadline. Four busy cores could see up to 2,800 extra nominal ticks/s; not measured. See kernel/Kconfig.hz and kernel/time/hrtimer.c. | Alternate same title/scene at 300 and 1000, governor/cap held fixed. Compare wake-to-run and input-to-frame p95/p99, audio underruns and frame pacing under concurrent save/index work. Reject no latency win or regressions; record IRQ count, energy and thermal state. |
| NO_HZ_IDLE on, NO_HZ_FULL and HZ_PERIODIC off. | **Keep tickless idle.** Adaptive ticks need CPU placement and housekeeping; this four-core profile uses multiple runnable audio, display and input workers and parks cores during standby. No CPU isolation change is proposed. See Documentation/timers/no_hz.rst. | Check menu idle and standby IRQ counts, wake latency and power with the same connected accessories. Keep non-idle wake behavior. |
| TREE_RCU, PREEMPT_RCU, TREE_SRCU, TASKS_RCU, TASKS_TRACE_RCU and RCU_TRACE enabled. RCU_EXPERT off, no NOCB or BOOST enabled; ordinary stall timeout 21 s, expedited timeout 0 (no explicit override). | **Keep.** Deliberate callback placement or expedited grace policy needs a trace that specifically connects RCU work to an observed gameplay stall. Kconfig from kernel/rcu/Kconfig; the source C boot/play comparisons elsewhere are not evidence for changing this control. | If a tail correlates with RCU, record grace-period and callback work, wake-to-run, frame misses and idle consumption before proposing a knob. |
| cpufreq-dt enabled. Kernel default performance; available governors performance, powersave, userspace, ondemand, conservative and schedutil. | **Keep current defaults.** birdOS boot and native session can select performance; the [runtime restore](../kernel/rocknix/stock-root/bird-fixed-performance.sh#L63-L79) defaults to ondemand. This is not the same as the kernel default. Test schedutil first as a policy choice, not a new default. | Capture actual policy/governor and frequency for boot/menu/play/return; match title, cold/warm state and clocks. Compare p99 frame/audio and request latency before power. |
| schedutil has one rate_limit_us tunable, not separate up/down values. | **Keep the stock calculation.** Initial value from cpufreq_policy_transition_delay_us: explicit driver delay, else transition latency plus half (in integer microseconds), else 1 ms. cpufreq-dt computes latency from OPP clock **plus** regulator estimates; H616 OPP's 244144 ns clock component alone is not a measured or exact rate_limit_us. See kernel/sched/cpufreq_schedutil.c, drivers/cpufreq/{cpufreq,cpufreq-dt}.c and drivers/opp/core.c. | While schedutil is selected, read policy0/cpuinfo_transition_latency and the active governor's rate_limit_us attribute; trace actual frequency transitions and deadline misses. Do not hard-code a clock-only number. |
| SCHED_AUTOGROUP and FAIR_GROUP_SCHED on. Autogroup's boot default is enabled; it groups by session, and bird-init uses setsid. | **Compare disabled, but try the live sysctl first.** Group creation and fairness semantics may matter more than saved bytes. See init/Kconfig and kernel/sched/autogroup.c. Do not interpret existing process cgroups as a substitute without observing CPU-controller placement. | Alternate kernel.sched_autogroup_enabled under load before considering the compile-out. Include game + sound + index/writer, port child cleanup, relative nice priority, frame times and responsiveness. Retain default if no gain or new starvation. |
| H700 ARMv8 architected timer, active physical cp15 counter 24 MHz in the [C boot log](../kernel/boot-logs/dmesg-C.txt#L48-L53). Resolved DT uses GIC-400 on-chip; timer PPIs 13/14/11/10 are per-core, level-high (secure/nonsecure/virtual/hyp) with no-tick-in-suspend. GIC has maintenance PPI 9; the always-on NMI controller cascades through SPI 103. | **Keep timer/IRQ wiring.** Evidence is the locked vendor sun50i-h616.dtsi timer/GIC/NMI nodes, resolved with H700 sources and birdOS overlays. Compiling other GIC variants does not mean the device uses them. IRQ numbers reported after mapping are not DT PPI/SPI indexes. | Check clocksource, timer IRQ counts per CPU, I/O/joypad IRQ affinity, lid/wake and audio under load. Don't retarget or coalesce IRQs from this size experiment. |

The final DTB matched both recipe hashes (base and overlaid). Its
decoded SPIs include LCD TCON 64, mmc0 35, mmc2 37, and the GPIO
banks at 51, 52, 53, 43, 54, 55, 56, 57. The patched gamepad uses
gpiod_to_irq and a monotonic hrtimer for button settle
([source](../tools/system/h700-gamepad.c#L419-L435)); switching HZ
does not change that requested deadline.

**Host procedure.** Verify linux.tar.xz and the ROCKNIX patches archive
against the repository locks; replay kernel.sh in scratch through the
DTB and config gates, mapping absolute directories locally, using cp -a
for the vendor DTS copy and Debian AArch64 GCC 14.2/binutils 2.44.
Use the same KBUILD identity, DTC flags, input archives and the same
resolved baseline .config for each lane. For HZ, disable HZ_300 and
enable HZ_1000 with scripts/config; for grouping disable SCHED_AUTOGROUP
only. Run make olddefconfig and compare scripts/diffconfig against
baseline before make -j8 DTC_FLAGS=-@ Image. Compress each Image with
lz4 -9 -T1. The raw Image is alignment-sensitive; raw equality does
not imply identical text or compressed bytes. No config, pin or DTS
change enters main.

**Verified host sizes, not a hardware timing:** Debian AArch64 GCC
14.2/binutils 2.44, same pinned 02c34ee kernel inputs and KBUILD identity.
The control config SHA-256 was rechecked as 3a901c34faeb. The 1000 Hz
lane changed only HZ and its two choice symbols; both DTB hash gates
and linked PLL notifier order pass. Raw Image equality hides +8,166 B
of linked text and +1,971 B of LZ4 bytes.

| Lane | Raw Image (B) | LZ4 (B) | Linked text (B) | SHA-256 prefixes (Image / LZ4) |
| --- | ---: | ---: | ---: | --- |
| HZ=300 control | 15,302,664 | 8,102,874 | 11,365,433 | 57ff85fb28bd / acdbafd5b74a |
| HZ=1000 | 15,302,664 | 8,104,845 | 11,373,599 | bc741b0f36ce / 18c4beead82a |
| HZ=300, SCHED_AUTOGROUP=n | 15,302,664 | 8,102,591 | 11,360,932 | def9f95b681c / 38c3c59d4187 |

The grouping comparison is against the 300 Hz control, not 1000 Hz.
Only SCHED_AUTOGROUP changed (resolved config SHA-256 starts
cfc12f8bcc63). Raw Image size held, LZ4 fell by 283 B, and GNU size's
linked text count fell by 4,501 B. Both DTB hash gates and the linked
PLL notifier order passed. No guest or handheld timing was measured.

The current main kernel has since gained an unrelated UART patch and
overlay; the comparison deliberately uses the earlier matched recipe.
The live sysctl is a policy probe, not a full reproduction of removing
the feature: the [scheduler checks the flag at group selection][autogroup-h],
but [setsid still creates and attaches a group][setsid] through
[autogroup_create][autogroup-c]. Test fresh sessions per setting and
record the actual CPU-controller placement. The compile-out retains
CGROUP_SCHED and FAIR_GROUP_SCHED; it is not a cgroups-removal test.

[autogroup-h]: https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/kernel/sched/autogroup.h?h=v7.0.11#n32
[setsid]: https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/kernel/sys.c?h=v7.0.11#n1298
[autogroup-c]: https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/kernel/sched/autogroup.c?h=v7.0.11#n194

No change to kernel.sh, support policy or installed state is proposed
from bytes alone.
