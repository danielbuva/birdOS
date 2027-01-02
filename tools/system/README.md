# Device-specific source composition

The recipes build Linux, SYSTEM and its components from pinned source.
The default target and `release.sh` are for RG34XX-SP. Follow the
[device contracts](../../devices/README.md) for RG35XX SP. Keep writable
outputs, generated contracts, signed manifests and update identities
separate. A shared source cache may supply both builds.

To build on your own computer and install on your own handheld, start with [BUILDING](../../docs/BUILDING.md).

Every `system*` stage builds [bird-init](../../docs/SUPERVISOR.md) and
`bird-dev` into SYSTEM as PID 1 and its device helper. There is no systemd
variant.
Rebuild both frontends and affected providers before repacking. Test the
actual migrated profile as well as a blank seed. Compare the extracted
inventory to the manifest and repeat the handoff with each USB slot.

Name a build with `tools/system/version.py`, for example
`v0.1.0-alpha.1-iabd7fa4`, from the [VERSION](VERSION) file and the commit
([rules](../../docs/ALPHA.md#version-and-build-name)). The `v6.23-*` names left in
the guest rehearsals are lab fixtures that stand for older builds.

Private build and comparison path on an arm64 Docker host. An x86-64 host
needs working arm64 containers and, for the multilib stages, armhf
containers. See [cloud prerequisites](../cloud/README.md) before fetching
large source caches. No card, release,
signing keys, installed filesystem, extracted SDK or prebuilt target compiler.
The reference provider and deployment tools retain their independent checks.

```sh
tools/system/build.sh fetch
tools/system/build.sh check
tools/system/build.sh base
```

Fetch uses curl, shasum and Docker to cache the archives under
`kernel/work/composition` and the Buildroot downloads on a case-sensitive
Docker volume. Override with absolute BIRD_SOURCE_DIR and a fresh named
BIRD_SOURCE_VOLUME. Check verifies the top-level inputs already in that directory
and does not create the directory, fetch archives or require Docker. Run it
after fetch or when the pinned archives have been placed there. On a clean
checkout without the cache it stops before checking any archive. Base runs without
network access, checks the host package inventory, the requested Kconfig
settings and the aggregate SHA-256 of the sorted package download manifest,
then builds. Use a fresh volume after input changes and for repeatability
checks. A volume is a trusted local build tree, never a release input.
Run one writer per Buildroot volume. The builder locks its working directory
before refreshing the shared package inventory. The separate armhf and
arm64 builds can run together.

To verify a copy of those two source caches before starting a builder, use
a Linux host with GNU make, a C compiler, tar, xz, patch, shasum and Python 3:

```sh
python3 -B kernel/rocknix/tests/test-source-archives.py --inputs /copy/composition --cache /copy/cache
```

This runs the top-level check, recreates the patched arm64 configuration in
a temporary directory and hashes only the selected downloads. It never
fetches packages or trusts a previous build's inventory. Passing confirms
the source set, not the builder image, host packages or generated binaries.

PipeWire and wlroots exist only as archives that GitLab packs on request, and
Buildroot's mirror has neither. `compose.sh` fetches them itself, checks the
tar inside and packs it as the recorded hash expects, so another packing on the
server does not stop a build. A new version of either needs its tar's SHA-256
there.

The pinned [Buildroot](https://buildroot.org/download.html) archive digest
matched the checksum signed by 18C7DF2819C1733D822D599EA500D6EE9CB0E540.
This identifies the key used in the check. The checked-in digest pins our
input. The same release supplies the source URLs, package hashes, patches
and build order. Recheck all three locks (source archives, host and package
inventory) on upgrades. Review security fixes, licenses, firmware rights
and any kernel ABI change separately. See the [manual](https://buildroot.org/downloads/manual/manual.html).

`load-map.py` keeps the [load map](../../docs/COMPONENTS.md#load-map). A new package, or a
changed defconfig or Buildroot patch, needs `load-map.py --packages` with the two
`make show-info` outputs, and a row in `load-map.tsv` for anything new.

Inspect `/work/root` inside the volume. `packages.json` gives dependency,
version, license and patch details. `archives.sha256` lists individual
source digests. `legal-info/` covers the base. Native and compatibility
providers regenerate `extension-legal-info/` for the seven extra packages
and their dependencies without appending to the base manifest. Use
`extensions.json` for the additional choices. Verify `legal-info.sha256`
inside each report and audit application inputs separately.

The ROCKNIX archive supplies H700 sources, including the early init
template. The template has to reproduce the
existing upstream script SHA-256 before the birdOS overlay transforms it.

The base targets Cortex-A53 with GCC 14.4, glibc 2.41 and 6.12 userspace
headers. The running 7.0.11 kernel remains a separate input. Panfrost and
KMSRO serve the render and display devices. wlroots 0.19.3 and protocols
1.41 keep the kiosk API. XWayland stays off. XKB data is required even
without a keyboard plugged in. WirePlumber uses Lua 5.4. PipeWire handles
Pulse clients. Keep the ALSA fallback and Bluetooth and HDMI paths.

[mesa-builtins.patch](mesa-builtins.patch) changes when Mesa creates GLSL's
built-in functions: only when a shader misses the disk cache. It took 29 ms in
every OpenGL ES process, the kiosk and its client both.
[mesa-readpixels.patch](mesa-readpixels.patch) reads pictures back
[on the GPU](../../docs/EMULATORS.md#why-soulcalibur-and-f-zero-x-show-few-pictures).
[mesa-order.patch](mesa-order.patch) puts what a start runs at the front of the
driver, after the list in [mesa-start.txt](mesa-start.txt). See
[laid out by use](../../docs/SD_CARD.md#programs-laid-out-by-use).
[mesa-mapped-bo.patch](mesa-mapped-bo.patch) keeps a buffer mapped while it waits to be used again
([measured on A](../../docs/UPSTREAM_FIXES.md#measure-before-deciding)).
[mesa-upload.patch](mesa-upload.patch) comes with the next set: a program's picture goes to the GPU
[without a copy](../../docs/MESA_UPLOAD.md).
[mesa-counted.mk](mesa-counted.mk), [mesa-half.patch](mesa-half.patch), [mesa-index.patch](mesa-index.patch) and `mesa-counts.tar.xz` are on for build 24:
the driver [built from counts of real drawing](../../docs/MESA_COUNTED.md), `mesa_counted` in compose.sh.
[mesa-few-builtins.patch](mesa-few-builtins.patch), [mesa-few-configs.patch](mesa-few-configs.patch) and [mesa-few-steps.patch](mesa-few-steps.patch) are on too:
less work before [the first new shader and the first window](../../docs/MESA_FIRST.md), `mesa_few` in compose.sh.
[mesa-ready.patch](mesa-ready.patch) is on too: the driver can read programs that were [compiled with the build](../../docs/MESA_FIRST.md#compiled-with-the-build),
`mesa_ready` in compose.sh. [n64-programs](n64-programs) lists those of Nintendo 64 games.

[sdl2-mappings.patch](sdl2-mappings.patch) indexes SDL's controller mappings by
GUID. Upstream walks the whole list twice for each line of the controller
database, which cost about 28 ms in every SDL application. Order, priority,
CRC and version matching stay as upstream.
Both SDKs also skip a second Wayland teardown when EGL setup failed
after the old window was destroyed. The headless guest exercises this
path through SDL renderer creation. Use fresh prepared volumes for this
input change.

Both SDKs use libxkbcommon's own parser at build time to prepare the
immutable libX11 UTF-8 Compose table. The target compiler lays out the
nodes. The original text stays available for custom includes. File,
buffer, home and alternate locale paths keep the upstream parser and
precedence. The multilib guest compares every sequence, result and
keysym with the text parser and tests a custom `XCOMPOSEFILE` on both ABIs.

Treat `images/rootfs.squashfs` as an unprovisioned test artifact only.
Never boot or distribute the generic service defaults. USB-only SSH policy,
signed selection, hardware firmware, writable mounts, application providers,
failure handling and recovery all require integration before installation.

## Libretro providers

After base, use `tools/system/build.sh fetch-cores gambatte` then
`tools/system/build.sh cores gambatte`. Omit the ID for the complete
catalog or pass several IDs. Each row of cores.lock pins a tarball
digest, core, patch package, relative source directory, repository and
revision. The dot rows select the main sources. Additional rows populate
only the gitlinks needed for the selected builds.

Inspect `/work/cores/core-*/usr/lib/libretro`. Each finished directory
contains one stripped AArch64 core and its matching info file. A rebuild
refuses to overwrite a finished directory. These are candidate payloads.
The loader probe in tools/a53 tests a stronger condition than the export
checks here. Even a successful load says nothing about game accuracy, save
formats, accessories or graphics contexts. Preserve the existing packs
and per-core license restrictions until each replacement is reviewed.
Yabasanshiro runs [check-saturn.py](check-saturn.py) on its own objects: the
sound chip in batches must sound the same as in step, and a resumed game must go
on like one that never stopped
([evidence](../../docs/SATURN.md#saturns-sound-chip-in-batches)).
The PUAE recipe links a separate [timeout and retry
test](check-puae.c) to its objects. It uses the probe's legacy defaults
and a scratch blank disk. Only the test intercepts CPU execution.
Stella, Fuse, Gearsystem, Genesis Plus GX, Beetle PCE Fast and Gambatte run [check-continuity.py](check-continuity.py) after
their build: a resumed authored game must repeat every picture and sample
of the one that saved.
PCSX-ReARMed runs [check-pcsx-code.py](check-pcsx-code.py): an authored program changes its own code 3,000 times while the
second thread translates it, and the new code has to run each time
([evidence](../../docs/EMULATORS.md#playstation-two-faults-of-the-translator)).
Snes9x runs [check-snes9x.py](check-snes9x.py): authored files with wrong headers and odd sizes may
not end it, and interleaved ones must play
([evidence](../../docs/RETROARCH_LATENCY.md#a-snes-file-may-not-end-the-program)).
[check-runahead.py](check-runahead.py) asks seven cores the harder question: whether a state
restored on every frame changes anything ([results](../../docs/RETROARCH_LATENCY.md#run-ahead-and-preemptive-frames)).
The core build runs it on each core that [bird-exact.patch](bird-exact.patch) lets run ahead.

After the frontend, Gambatte and PUAE are built, run `tools/system/build.sh saves`.
It stops Gambatte during save publication and feeds Gambatte and PUAE
damaged states. It exercises four test cores that write files of their
own. It also links the built frontend objects to test-only hotkeys for RAM saves,
RAM loads, Undo Load and Undo Save. The test core can change its machine
and battery before refusing a restore. Check the final frame, both
battery copies and which point can still be undone.

### Core option ownership

Each upstream translation carried a full array of value pointers. The
dynamic loader fixed up even languages the player never selected. For
Gambatte, Beetle PCE Fast, Nestopia and Genesis Plus GX, cores.sh now builds the pinned
declarations with the host compiler and matching feature switches. Keep
the original English definitions. Generate just the differing fields as
code. Each requested translation gets a stable static table on first use.
The core still handles registration, localization fallback, changes to
available options and v1 conversion. No language files, launcher work,
new service or persistent cache. Static space for untouched languages
still costs virtual address space. Recheck RSS after switching languages.

core-options.sh checks the generated tables against the originals before
editing the build copy. C uses pthread_once in the existing glibc. C++
uses local static initialization. This includes NULL vs empty labels, every value
slot, category order, missing languages, a second lookup and Nestopia's
older overscan keys and shorter tables. Recheck host vs target defines,
mutation of the English tables and the lifetime of pointers on upstream
changes. In particular mGBA populates English color presets before
registration. Copying that runtime table into a translation can change
the original values. Keep other providers independent. To revert, remove the opt-in
case in cores.sh, rebuild the affected core directories from their locked
inputs and regenerate the relevant images and packs. Never edit an
installed pack.

**Optimization of CMake builds.** Buildroot's toolchain file takes a Release build's
`-O3` away, and a recipe that sets `CMAKE_C_FLAGS` without an `-O` got none at all
(Box64 and Box86, up to build 22). [opt-check.py](opt-check.py) stops a build whose
compile lines lack the level its recipe wants, and a host test asks for it after every
configure. PPSSPP and its SDL3 stay at `-O2` unless `BIRD_PPSSPP_O3=1`, until a
handheld has compared both.

## Firmware, kernel and early userspace

After base, run each build step once on the same volume. A recipe refuses to write into an older output.
`release.sh` removes it before a step runs again, but only in a volume where it has kept the base's record.

```sh
tools/system/build.sh fetch-boot
tools/system/build.sh firmware
tools/system/build.sh early
tools/system/build.sh kernel
```

After `system-full` run `tools/system/build.sh boot-test`. It builds a
temporary runtime from the checkout, source kiosk, kernel, BusyBox, root
images and generated early overlay. Use the existing launcher toolchain,
qemu-system-aarch64 and the pinned overlay generator. The source test
entry checks the built-in joypad and the independent BusyBox. The v1
manifest uses the closed source input set in `card.py`. The host parser,
specialized FAT verifier and offline rehearsal require that same set.
It covers the kernel configuration, built-ins list, built-in gamepad
source, actual autostart and init, kernel, DTB, BusyBox and both images.
The production verifier keeps its own exact set. Only the provider recipe
needs the PortMaster archive. This fixture has no production authority.
An explicit prior build directory is still accepted for FAT
comparison only. No test mounts a real card.

By default the panel-only DTB skips HDMI probing and route discovery.
For the alternate private fixture run `BIRD_HDMI=on tools/system/build.sh boot-test`.
This pairs the original verified board tree with the same SYSTEM, whose
audio session routes [HDMI sound](../../docs/HDMI.md) itself, before
stubbing volume in the guest. Keep
the configurator status untested pending physical hotplug and audio tests.
`BIRD_PROFILE=console-multilib` boots the image with both ABIs instead of
`console-full`, in either display mode.

The private fixture additionally runs a 2048 MiB handoff from verified FAT
through mount-storage, post-flash, the source SYSTEM, blank ext4 and real
PID 1. Check suspend policy and reject autostart step failures even if the
runtime marker exists. Keep tty0 before the diagnostic UART in QEMU. An
unavailable UART alone makes early console redirection fail on the actual
H700 Image. A FIFO peer stands in for launcher input, memory replaces the
data partition and the hardware exclusions below still apply.
The last part of the packaged `/init` runs as shipped, up to `switch_root`.
Its test card has firmware and hardware rules of the owner's, so `/init` calls
SYSTEM's overlay script. `--clean` leaves them out and requires the direct link
instead. `release.sh` starts the files it is about to sign both ways.

`changed-steps.py BUILT [NOW]` says which steps of `release.sh` a later commit needs, and why.

**Each emulator is built and kept on its own.** `cores.sh` builds every emulator with the text that
[core-recipe.py](core-recipe.py) makes of it: the script without the other emulators' patches,
switches and checks. `changed-steps.py --core-keys` hashes that text, the emulator's rows of
`cores.lock`, every file the text names, the Dockerfile and the base's commit. The `cores` step of
`release.sh` keeps an emulator whose key it was built with and builds the rest, so a changed patch
of one emulator builds that one. The key lies in the emulator's own folder, and the emulators are built
from a copy of the commit's files, not from the checkout. A new pair of volumes, or a base built again, builds all of them.
`BIRD_CORES_FRESH=1` builds them all again. `BIRD_CORES_PROVE=all`, or a list of names, also builds
the ones that would have been kept and stops if a file differs (`cores-proof.txt`).
For a fast build, `BIRD_CORES_BUILD="name name"` says which emulators changed: those are built,
and every other one that the volume holds is taken as it is and gets this commit's key, also in a
volume that holds no keys yet. Nothing proves that choice, so no published release is built this way.
[test-core-recipe.py](../../kernel/rocknix/tests/test-core-recipe.py) runs every emulator's steps
with stand-ins, from the whole script and from its own, and holds what they read to its key.

**Side by side.** `BIRD_SIDE_BY_SIDE=1` runs `boot`, `cores` and the building of `apps` at the same
time: each writes folders of its own in the volume and only reads the base, so they share the volume's
lock (`compose.sh`), which every other stage takes alone. The save checks of `apps` start the
emulators, so they wait for them, and so does `providers`, which installs libraries into the base. A
failed step ends the run once the others are done, so no container is left at work. It needs memory
for all three, and no build on the Mac has run this way yet.

**Kept steps.** `BIRD_KEEP=1` leaves out `boot`, `apps`, `providers` or `dsperate` when
`changed-steps.py` finds that no file the step or the base reads has changed since the volume's
output was made. Inside `providers`, the port libraries and the reader are each kept on their own.
A changed emulator also counts for `apps`, whose checks start the emulators. It is
for fast builds: a published release builds its steps.

**Checks beside the signing.** `BIRD_CHECKS_AFTER=1`, in a run that goes from `system` to `sign`,
goes on to make and sign the build while the guest checks of the whole SYSTEM still run. The starts in
the guest are still waited for. The run ends with the checks' verdict, and a failed one renames the
update file to `.failed`, so a build is installed only once the run has ended well. A release build
waits as before.

**A small change.** For a text, a font or a color, [small-fix.py](small-fix.py) takes the newest commit
on `main` to a signed update file with one command, in the volume pair of the last whole build:

```sh
BIRD_SOURCE_VOLUME=PAIR tools/system/small-fix.py --plan
BIRD_SOURCE_VOLUME=PAIR tools/system/small-fix.py OUT NUMBER FOLLOWS KEYS
```

It starts the host tests on GitHub and builds beside them, only the steps that `changed-steps.py`
names and then `system` and `sign` with all their checks. The file is called `.untested` until the
tests of that commit have passed, and stays so if they fail. A changed base is refused. It publishes
nothing, and the checks on a handheld come after it.

**Ahead of a release.** [prebuild.sh](prebuild.sh) builds changed emulators on the Mac while it
is quiet, one at a time, into the volume pair named with `prebuild.sh use`. It stops when the Mac
is used, and `release.sh` ends it at once and takes over. `install VOLUME` starts it every 15
minutes, `hold` keeps it off a volume, `uninstall` removes it. It is off until installed.

Inspect `/work/boot`. TF-A v2.12.0, U-Boot v2026.01 and the H700 patches
produce BL31, an SPL with live DRAM detection and a separate inline FIT.
Keep the combined compiler output out of installers. The recipe normalizes
the FIT timestamp using the reference builder's rule. Linux 7.0.11 uses
the tier-one config with the console in the built-in archive and the early
tools in a separate compressed archive. The independent build uses the
[board gamepad driver](#h700-gamepad) and the pinned DTB.
Boot sources also pin the Realtek Wi-Fi,
Bluetooth and shared configuration blobs and their license.

### START, the loader's part of a build

In build 22 and later (`START = 1` in card.py), host-tested. `build.sh start` compiles [START](../../docs/LOADER_LOCK.md#bird-boot-in-two-parts) in seconds, without
the network. With `START = 1` a build and a trial put it beside KERNEL and add `bird.start=1` to the selector, from which the second selector is made too.
A damaged file stops the build. Since build 26 it knows only a kernel in [two halves](../../kernel/bird-boot/README.md#two-halves-on-two-cores) (`halves=1` in start.sh, `held_core=1` in kernel.sh, both or none).
kernel.sh writes that file to `linux/names/KERNEL`. `Image.zst` beside it is for comparison. `bird.unfinished=1`
in the selector says that bird-ready clears the loader's count of unfinished starts once applications are ready.

### Early tools

Run `fetch-boot` before building a new early directory. Existing source
volumes can still test their original glibc archive. Only the source overlay
accepts the two pinned BusyBox builds. The installed reference and release
pins stay separate.

[early.sh](early.sh) uses the base GCC and kernel headers with a private
musl 1.2.6 sysroot. Keep the matching Buildroot security patches for musl
(MIT) and BusyBox 1.37.0 (GPL-2.0, see its bundled license notices).
dosfstools 4.2 (GPL-3.0+) uses its built-in CP850 table for the one early
check. The old glibc archive also used that fallback because it omitted the
gconv modules. Keep the pinned fortify-headers 3.0.2 (0BSD) for the checker.
Review all four sources and their notices together on upgrades.

The checker is patched where 4.2 loses data: a folder Windows had marked became
a file, a file of 4 GiB less one byte was cut to nothing (both upstream's,
`dosfstools-83name.patch` and `dosfstools-4gib.patch`), and repairing a long
name could write over what lay between its two clusters or drop the name
(`dosfstools-long-name.patch`, ours). [check-fsck.py](check-fsck.py) makes a
card image for each and the build runs it. `fsck.fat` checks the start
partition (BIRD) and nothing else on the handheld. Build 22 and later have these.

RetroArch is built without Cloud Sync (`HAVE_CLOUDSYNC=0`). Its one record of
what it last saw covers one save folder, and each system has its own here, so
it would delete the other systems' saves from the server. Own cloud, Backup and
RomM are our own programs and do not use it.

The archive shares a single loader and libc between the 88-applet BusyBox
and `fsck.fat`. The export map comes from both programs' actual imports,
including weak symbols, and the name lookups in musl's `ldso/dynlink.c`.
Recheck those lookups on any libc change. The build verifies the interpreter,
dynamic dependencies, PIE, RELRO, eager binding, stack protection, applets
and both startup paths. Before switch_root, initial configuration and repair
can also run SYSTEM's glibc BusyBox. Its interpreter symlink resolves inside
the mounted SYSTEM. Keep that root's loader and libraries together.

With the same overlay the complete gzip archive went from 1,705,339 to
969,083 bytes. Two clean builds reproduced the 370,311-byte base.
`boot-test` checks the fallback repair commands, wrong label, mounted alias,
direct path, release damage, SYSTEM handoff and HDMI/SD device tree
round trips. A separate 512 MiB guest
uses the generated selector's terminal limits and the independent early
archive to check consoles, UART count and Unix98 PTYs without legacy pairs.
For the gamepad fallback and SHA-256 worker checks, run
`sh kernel/rocknix/tests/test-bird-local-binary.sh "$guest"` with the
extracted guest directory containing `linux/Image` and `early/base.cpio.gz`.
The source guest passed at 512, 1024 and 2048 MiB. See the [B comparison](../../kernel/uboot-fast/jump/README.md#early-archive-comparison)
for the separate load and unpack experiment.

The optional [FAT table read-ahead experiment](../../kernel/uboot-fast/jump/README.md#read-ahead-during-the-fat-check)
reduced sector counts in the partition guest but increased the number
of requests on populated volumes. It is outside the normal recipe.

B/B in a RAM-only chroot, CPU0 at 480 MHz, clean 128 MiB FAT32, 120 files
and 51,926 of 130,040 clusters used. With the same `-p -a` command the
glibc checker took 125.29 ms [124.66–126.04] and musl at `-Os` took
159.48 [158.63–160.29]. The linked `get_fat` accounted for 459 of 1,189
checker samples on the read-only scan. `-O3 -flto=4` reduced the repair
command to 99.85 [98.98–100.94] for 10,683 more gzip bytes than `-Os`
(12 rotated trials per build). Median user cycles including chroot fell
from 45.9 M with glibc to 35.0 M (six counter runs each). Keep this choice
local to dosfstools. These isolated timings do not add to the boot saving.

The normal early check calls `fsck.vfat` directly after identifying BIRD
and verifying the initial mounts. On the fallback and forced repair paths,
[early-fsck.sh](early-fsck.sh) checks mountinfo by device number. An
unresolved `LABEL=BIRD` must match the FAT label before repair. An explicit
`/dev/mmcblk0p1` remains available for the already selected volume. An
unavailable or mismatched target returns 8 for the existing retry policy.
Run [test-early-volume.sh](../../kernel/rocknix/tests/test-early-volume.sh)
for damaged labels, aliases, argument handling and repair status.

### AXP717 drivers

The private Linux recipe pins the post-vendor AXP717 drivers and register header.
In 7.0.11 the USB health path used bit 5 as an address, reading power-on
status at 0x20. Battery health missed combined faults and its read-modify-write
could acknowledge unrelated events. Both drivers read 0x08 without
acknowledging it. Read the input limit live.
The standard [charge_behavior](https://github.com/torvalds/linux/blob/master/Documentation/ABI/testing/sysfs-class-power#L471-L484)
attribute exposes the live enable bit (0x19 bit 1) as auto or inhibit-charge.
This separates the requested mode from the direction reported by status.
Encode and decode the poweroff threshold in bits 6–4 of 0x24 and reject
unrepresentable requests. See the [AXP717 register tables](https://dl.100ask.net/Hardware/MPU/R818-DshanPI-ROSx/AXP717_Datasheet_V1.0_en.pdf#page=36).
The DT, protection thresholds, charging current, voltage and fuel gauge
calibration are unchanged. Reconcile these fixes at the next Linux update.
Host tests model the registers. Do not induce a hardware fault to test them.

### Battery and USB current

The old probe wrote the 1,024 mA board ceiling to battery register
0x62, then derived its software maximum from a different chip's
four-bit register 0x33. That could reject a valid request. It says
nothing about the current that actually flowed. Keep a successful DT
ceiling, read the live six-bit value and fail closed on setup errors.
USB detection can separately set a limit above the board's 1,500 mA.
Check at probe, after detection and on BC change, serializing with
the setter. Only lower an excessive value. The [AXP717 register table](https://dl.100ask.net/Hardware/MPU/R818-DshanPI-ROSx/AXP717_Datasheet_V1.0_en.pdf#page=38)
gives 100 + 50 × code in mA for 0x17. Leave the narrower configured
USB budget and the user's cutoff to the active power worker.

The gauge IRQ publishes a change only for a new valid percentage.
Disable that IRQ in system sleep and resample on resume. Software
standby keeps the worker live. Both workers check a new sample on
notification without echoing the same percentage. Keep the ten-second
powered fallback for missed events, input drift and reference kernels.
On suspended C at 480 MHz, simulated changes just after a tick cut
median event-to-control time from 9,994 to 0.73 ms at 70% and 9,966
to 0.69 ms at 68% (four per arm, held at 69%). The isolated fixture
substituted the event socket and supplies. Separate starts of the
actual binaries took 18.64 → 18.58 ms at 24 KiB PSS (16 per arm).
B resumed naturally at 68%
on the independent kernel. Verify IRQ delivery and physical current separately.

#### The limit while switched off

Decided 2026-12-24: the charge limit holds while the handheld is off too.
In build 20 and later, not yet checked on a handheld.

Stopping the charger does not last: the [AXP717 datasheet](https://dl.100ask.net/Hardware/MPU/R818-DshanPI-ROSx/AXP717_Datasheet_V1.0_en.pdf)
gives its enable bit (REG 19H) a system reset, so it is on again at power
off. The charge voltage (REG 64H) is kept as long as the chip has a cable or
a cell. So on SIGTERM, which every shutdown sends, `bird-powerstate` lowers
`battery/voltage_max`. No setting stops at a percentage.

| Limit | Charge voltage left | Roughly, from [BU-808](https://batteryuniversity.com/article/bu-808-how-to-prolong-lithium-based-batteries) |
| --- | --- | --- |
| 50 to 85, or passthrough | 4.0 V, the lowest offered | 73% |
| 90, 95 | 4.1 V | 85% |
| 100 | 4.2 V, unchanged | 100% |

The percentages are a general Li-ion figure, not measured on this cell. Our
gauge's 70% has [read 4.10 V](../../docs/UPSTREAM_FIXES.md) with charging
paused. If that holds, 4.0 V stops well below what the gauge calls 70, which
is safe but not the number set. B31 and B38
settle it. A flat battery still charges, up to that voltage. A cell already above it
is left alone, never discharged. Above 104% of the setting the chip reports
over-voltage, so a full cell gets the next setting up.

The kernel's driver sets the board tree's 4.2 V as it probes, at every start
of our kernel, as it always has. The worker also puts it back when it starts,
and tries again at every charger tick until it reads back, for a restart of
the service alone or a probe whose write failed. The voltage is never raised
above 4.2 V, the value every start had before. Power off gains two reads and
one write on the chip's bus, not timed.

Where the full 4.2 V stays, and a cable can charge to full while off:

- The power button held 6 s, a crash followed by a forced off, or an empty
  battery that cuts before a shutdown: no software runs.
- A chip that lost both cable and cell forgets the setting and starts at 4.2 V.

#### Fault ownership

Linux [reads HEALTH while preparing a uevent](https://github.com/gregkh/linux/blob/bb532bfaf7919c7c98caab81864e9ce2646e11e3/drivers/power/supply/power_supply_sysfs.c#L528-L594).
The old getters consumed the evidence before policy ran. At 68% the
simulated worker enabled after all five single faults, both with and
without packet delivery. Keep the PMIC latch as the shared record.
An adverse battery event prompts a check even at unchanged capacity.
The powered tick covers lost notifications. Health reads never clear it.

Only the [battery driver](axp717-charge.h) may acknowledge a charge
fault. Its battery attribute `charge_faults` reports decimal bits 0–3
and 5. On a charging request the active worker inhibits on a nonzero
or unreadable latch. After observing inhibit it can submit the exact
positive mask for review. A write cannot enable charging. A subsequent
sample must authorize that separately. Neither cutoff nor a USB limit
reduction depends on a successful fault read. Both charge commands
check presence, VBUS, thermal regulation and faults at the gate. A
USB increase also checks the latch. Keep STATUS-only kernels on their
existing checks. Pair the new control and fault interfaces on updates.

Review voltage faults only. Require two matching inhibited samples
10–30 seconds apart, active ADC channels, valid power and conservative
recovery ranges of 3.40–4.20 V cell, 4.75–5.25 V USB and 3.40–4.80 V
system. These ranges do not change normal charging or PMIC thresholds.
Discard the sample on failed validation, gate writes or suspend. Write
only the reviewed bits to clear. Never clear DCDC or temperature bits.
The board declares no battery thermistor. SoC temperature cannot qualify
a cell temperature fault. Keep fault injection confined to fixtures.

On closed C at 480 MHz with a socket pair and RAM supplies, adding
a latch read on top of three redundant property reads cost about
0.06 ms at 68% (12 per arm). With qualification at the driver, the
old → final medians were 0.617 → 0.575 ms at 68% and 0.682 → 0.670 ms
at 70% (24 per arm). Same-level hot notification to inhibit took
0.546 ms. A dropped notification waited for the fallback. Separate
unmodified worker starts took 18.89 → 18.82 ms at 24 KiB median PSS
(16 per arm). These tests exclude I²C, kernel IRQ and physical charging.

### USB host power

The two host controllers and MUSB share PHY0. ROCKNIX 0151 moved
VBUS control from individual power requests to cable routing. It
could enable an already powered port during a host ID change and
record a regulator vote even when enable failed. The independent
Linux recipe applies [our revision](h700-usb.patch) directly to the
pinned [Allwinner PHY](https://github.com/torvalds/linux/blob/v7.0/drivers/phy/allwinner/phy-sun4i-usb.c).
The detector owns the vote and the mux under the PHY lock. Notify
extcon after unlocking. Count only [successful regulator calls](https://docs.kernel.org/power/regulator/consumer.html)
and release on external power, peripheral ID, uncertain input or exit.

Require a new host ID, two negative supply checks, low VBUS and an
ID recheck before sourcing. The [AXP717](https://dl.100ask.net/Hardware/MPU/R818-DshanPI-ROSx/AXP717_Datasheet_V1.0_en.pdf#page=20)
can report no qualified input with voltage still on the wire. Use
less than [0.8 V](https://www.usb.org/sites/default/files/documents/usb-port_controller_specification_rev2.0_v1.0_0.pdf#page=75)
as a conservative additional check. Retry ambiguous reads and errors.
A falling voltage alone cannot rearm host power after cutoff.
Host tests exercise the actual decisions with substituted I/O. Check
accessory power, externally powered hubs, role changes and return to
charging on physical hardware before promotion. On C during SSH the
reference driver already reported peripheral mode with no VBUS vote.

### Clock transitions

The locked vendor snapshot predates [H700 0160 and 0164–0166](https://github.com/ROCKNIX/distribution/tree/197692608a91c4c474266384ce7f198554867858/projects/ROCKNIX/devices/H700/patches/linux).
In 7.0.11 equal-priority callbacks run in registration order. With CPU
and GPU running from their bypass parents, each PLL must toggle lock
enable and wait for lock before the mux restores the original parent.
Keep [0164 and 0166](h700-pll.patch) together. Check the linked probe.
Separate CPU-only and GPU-only links changed just the respective pair.
The gate-only 0165 link kept both original callback orders. It changes
the enable bit on twelve PLLs and powers them at probe. Keep that out
until the firmware handoff, unused outputs and rail effects are tested.
The PLL notifier still toggles bit 29. Its lock helper warns on timeout.
The mux has no ABORT handler. Simulated abort left it on bypass in both
versions. Check for a real veto path before relying on abort recovery.

The PHY needs an extra bus clock only for a PHY2 register access.
H700 supplies `pmu2_clk` but no `pmu0_clk`. The old release of the
optional PHY0 clock left 64 extra PHY2 references after 64 simulated
init and exit cycles. The [0160 correction](h700-usb.patch) left zero,
independent of CPU and GPU notifier order and USB role policy.
The kernel build [tests the patched clock paths](check-phy.c) including
each acquisition failure. These are host models and linked AArch64
checks. C's installed kernel lacks debugfs clock counters. No reset,
latency or energy inference.

### Codec power-up

[h700-codec.patch](h700-codec.patch) removes Linux's fixed 700 ms sleep when
the speaker powers up and skips a repeated clock search. Upstream put the
sleep there so samples reach the DAC before it is heard, which a low-latency
console cannot afford. [check-codec.c](check-codec.c) runs the patched clock
request through a moved shared PLL and a failed request. The
measurements are from the
installed kernel. Confirm onset and pops by ear before relying on it.

### The sound's position

[h700-dma-position.patch](h700-dma-position.patch) is Linux's own fix for the
crackle in every game: [what happened](../../docs/AUDIO_SESSION.md#the-crackle-in-every-game).
[check-dma.c](check-dma.c) asks the patched function for its position at every
moment of three trips round a buffer.

### The brightness lock

[h700-pwm-lock.patch](h700-pwm-lock.patch) takes a needless spinlock out of the
backlight's PWM driver. Asking for a clock's rate can wait, and waiting inside a
spinlock leaves the processor's counters wrong until the program's next sleep:
[what it did](../../docs/CRASH_LOG.md#the-brightness-lock). [check-pwm-lock.sh](../device/check-pwm-lock.sh)
provokes it on a handheld.

### A restart that comes back

[restart-sure.patch](restart-sure.patch): Linux starts the watchdog's count again and restarts the
chip itself. The loader's way could leave the handheld dark
([what it did](../../docs/POWER_OFF.md#ranked-what-is-left)). From build 23 on, not tried on a handheld yet.

### The menu's first picture

[h700-plane-address.patch](h700-plane-address.patch): a plane of the display engine that appears, or changes its
shape, waits a refresh for its picture's address, but only when that address is a new one. Without it the in-game menu showed something else for one
refresh at its first opening after a start ([how it was found](../../docs/GAME_MENU.md#the-flash-at-the-first-opening)).
Test: `test-plane-address.py`. For build 27.

### The idle graphics clock

[h700-pll-idle.patch](h700-pll-idle.patch): changing the graphics chip's speed while it was
idle waited 70 ms for a clock that is off, with the whole clock tree locked, and left a
warning in the kernel's log. Closing the lid does that. In build 22 and later.

### Pins asked for too early

[sunxi-pin-ready.patch](sunxi-pin-ready.patch): a driver that asked for a pin while the pin
driver was still starting got it without the bank's supply being counted, and giving it back
left the count one short. It is told to come again instead. In build 22 and later.

### A graphics buffer whose program is gone

[panfrost-gone-buffer.patch](panfrost-gone-buffer.patch): when a program was killed while the graphics chip still
worked for it, the chip's fault handler could take up a buffer that was already being freed, and it was freed twice. That can
damage any memory. It came up once, on handheld A on 2026-12-26, with test pictures that ran over the half second a job may take
("refcount_t: addition on 0", then "underflow"). Such a buffer now counts as not found. Linux itself has no repair yet.
From build 23 on. It compiles and was read by a second session, and has not run on a handheld.

### A core that hangs in a game

[hang-guard.patch](hang-guard.patch), off (`hang_guard=0`): the handheld restarts by itself and the crash log keeps the
reason. See [HANG_GUARD](../../docs/HANG_GUARD.md).

### The processor's voltage from the start

[cpu-first-volts.patch](cpu-first-volts.patch): the loader hands over at 1416 MHz and Linux begins with `performance`, which asks for
the same speed. Linux saw nothing to change, so the loader's voltage stayed until the first change of speed, and in a
game that is chosen before `bird-ready` sets `ondemand` that change may never come. The speed driver now sets the voltage of its table once
when it starts, from a queue beside the start, so the menu doesn't wait for the power chip. On the emulated board, begun as the
loader leaves it (1416 MHz, 1.10 V), a program that runs first finds 1.10 V without the patch and 1.15 V with it. In no build
yet, and it has not run on a handheld.

### H700 gamepad

The original [GPL driver](https://github.com/ROCKNIX/rocknix-joypad/tree/7647fdb0fc89cd69b284903bf7707e861df5dc7e)
supported both multiplexed ADC and serial controllers. Its callback
could undo a change to the polling interval. The separate ADC keyboard
also forwarded BTN_MODE through a global input pointer. On this board
BTN_MODE is already GPIO button 11. Keep the IRQ implementation and
analog math in `h700-gamepad.c` with the existing late registration,
17 debounced keys, center calibration and coherent four-axis frames.
No serial polling, global redirect or legacy GPIO, PWM or polldev
backports. External controllers still use their own drivers.

Build the driver with the launcher's generated device contract. Check
the compiled DTB and birdArch's udev profile against that identity.
The mux uses raw address bits in order 0, 2, 1, 3. The buttons use
[logical levels](https://docs.kernel.org/driver-api/gpio/consumer.html).
Presses report on their first edge and only releases wait 5 ms. Linux
input-core owns the stick interval, including pause at zero. The reasons,
guest timings and device checks are in [input latency](../../docs/INPUT_LATENCY.md).
Keep the memless FF callback atomic. The worker alone starts PWM.
Block new effects before canceling work and never pass the managed
pad as private storage to FF, which frees that argument on teardown.

The v1 manifest still carries `linux/rocknix-singleadc-joypad.c`.
The source overlay checks the actual driver against the checkout.
Keep the separate release-authority pins unchanged. The host callback
test exercises the driver with simulated hardware, including stale
work, error reads and close during suspend. C's installed evdev identity
and axis limits match. Electrical mux selection, button timing, rumble,
resume and recovery input still require the new kernel on hardware.

### Handoff checks

The 512, 1024 and 2048 MiB guests check FIT selection, LZ4 placement,
the linked decoder, Image, FAT, initial and configured policy and
rejection of same-size corruption. The instruction clock counts simulated
instructions. A separate 2048 MiB run continues from FAT verification
through the real SquashFS and ext4 mount hooks, FIFO acknowledgement,
switch_root, PID 1, application readiness, MPV and kiosk checks. Use an
in-memory substitute for the exFAT partition. The stand-in launcher
acknowledges storage, and the test disables the early watchdog's poweroff
so only the final assertion can signal success. The test checks late
suspend policy and startup failures even if readiness was published.
It replaces hardware workers, panel and gamepad. It cannot test SPL, EL3,
SD, live input, physical latency, power safety or signed migration.
Never install a guest artifact.

Before publishing each directory, run the A53 probe with the new dynamic
loader in the offline arm64 builder. Reject dependencies outside the target
and require immediate symbol binding. Flycast2021's GLES path demonstrated
why this matters. The pinned tree comments out the postprocessing bodies
and the definition of Render itself. Even the reference .so had the
unresolved symbol. The candidate restores all four bodies and requires
a fully resolved link. Exercise the optional PVR2 filter on hardware before
accepting it. All 35 candidates passed the metadata check on C in temporary
roots with the source libraries. This includes no game or GL context test.

The console configuration also enables aplay for codec preparation, Bash
for the profile and suspend scripts, jq and xmlstarlet for bezel and input
settings, and SDL2 Wayland, X11, Pulse and HID support for kiosk clients.
The dependency lock now covers 149 downloads.

## Source-built applications

After base, build Gambatte as above and run the following once.

```sh
tools/system/build.sh apps
tools/system/build.sh clients
```

The first builds /work/apps/root and records payload hashes and upstream
license files alongside it. It uses a private SDK copy so the two Lua ABIs
remain separate. MPV requires the LuaJIT headers as well as the library.
The build checks the included headers because playback can work with
every built-in Lua script failing. libplacebo needs Vulkan headers even
for OpenGL-only builds. No Vulkan runtime is selected. Keep seatd's socket
backend enabled alongside logind support. The console masks logind.

Both source frontends use the same resume and publication rules.
Apply the exit patch after the state writer. It expects Linux threads,
screenshots, PNG and procfs. The native default guest runs the built
frontend with a generated cartridge. Require raw and RZIP state, SRAM,
PNG, rejected input and failed-write checks before changing those inputs.

The runtime binds [managed core pairs](../../docs/COMPONENTS.md) after
application readiness. Fixed roots prepare the two digests once under
`/usr/lib/bird/core-id`. Split roots read them from the verified pack.
The runner exports the selected directory, basename and identity and
prepares the core's [save and state paths](../../docs/DATA_V1.md#managed-core-ownership). Scope both libretro
paths and disable the basename cache after override loading. Never persist
those session values. Check both overlay shadow cases through application
launch and resume on the actual frontend.

Listen and Watch share one [position format](../../docs/DATA_V1.md#playback-positions).
The previous shell migration tried to keep saved mixer and stream choices
out of subsequent playback. MPV 0.38's `watch-later-options` only restricts
what it writes. The normal read path still interprets the whole file and
deletes it before a successful exit. Source MPV now owns selection, file-local
start, explicit saves and completion in its existing load and unload path.
`card.py` binds `--bird-positions` at construction. Keep that wrapper and
MPV together in every source profile, including split media packs.

The retained provider instead needs `mpv-pos.so`, an MPV client hook,
and an inaccessible watch-later directory even if the hook fails. Its
client API cannot distinguish a default false save setting from a global
opt-out. On quit it conservatively defers to false for ambiguous overrides,
including an include directive. The SDK build checks the adapter against
the locked MPV and FFmpeg headers. The source profile ships no adapter.
The native default guest checks actual audio decode, seek, clean exit,
interruption, completion, opt-out and untouched originals in a private
mount namespace. Keep the old input file in the shared fresh STORAGE seed
for compatibility. Neither launch path writes it.

The second emits separate /work/clients/{retroarch,mpv}.tar roots with
adjacent JSON inventories. Use the [lab protocol](../retroarch/README.md#session-boundary).
The GB comparison uses the source Gambatte build and the fixed KMS preset.
Provide a writable disposable /storage and a matching passwd entry for
Mesa's shader cache. For MPV expose the existing seat socket, runtime
directory, a private IPC namespace shared with the controls, the input
config and disposable media and state, including .local/state/mpv.
Start the bundled kiosk as a separate supervised process. The private
roots are limited to these workloads. They omit general port, Xwayland,
font and optional output data. Keep the full base for compatibility work.

These clients use the source loader, libc, Mesa and audio libraries. C
still supplied the kernel, seatd, PipeWire server, udev, settings and
session supervision. The executable mapping audit is described in the
[optimizer guide](../a53/README.md#isolated-application-dependencies).

## Read-only system and guest

After base, apps, cores (all), kernel and early, run
`tools/system/build.sh system` then `tools/system/build.sh system-test`.
The first runs the board hook on Buildroot's disposable fakeroot tree.
Inspect /work/console/SYSTEM and manifest.sha256. This development image
includes all core candidates to test loading and overlay paths. It does
not replace signed selections, installable packs or the reference SYSTEM.
Keep it off physical cards.

The hook selects the existing 14 reviewed policy files and 16 masks,
the seatd and audio services, board drivers, radio firmware, H700 defaults
and compatibility scripts. The USB gadget rename stays in udev. Only
birdOS may start developer SSH. Ignore first-boot presets because PID 1
under systemd wrote unrelated service wants into user overrides. Copy
missing defaults on first use and publish the sentinel after a successful
copy. Existing configurations and library contents live outside the image.

`system-boot-order.txt` lists the image files the page cache holds when
C publishes the application contract. mksquashfs places them together, so
boot reads them in fewer, longer card requests: contract 1740 against
about 1820 ms on C (n=3, 2026-12-21). A stale line only costs that gain
(mksquashfs ignores missing paths). To refresh it, run on C right after a
contract `find /usr /etc -xdev -type f | xargs fincore -b -n -o RES,FILE`
from a oneshot ordered after `rocknix-autostart`, and keep the nonzero
paths, without the leading slash, each with priority 100. The files a
first Game Boy launch adds after that follow with priority 50 (one name per
hard-linked Mesa driver): a cold launch reaches sound in 1.32 to 1.36 s
against 1.36 to 1.40 s (n=3).

The ten lines on top have a higher priority because applications wait for
them or for a file they would share a block with. Files under 128 KiB share
compressed blocks in this order, and Linux reads and unpacks a whole block
for each. In build 18 the seven small files that hold up the start sat in
six blocks (222 KB packed, 580 KB unpacked). Now they fill three, next to each
other: PID 1 with two tiny files, `bird-ready` with `seatd`, and `bird-dev`
with the library list. Checked with mksquashfs 4.6.1 and files of build 18's
sizes. In build 20 and later. Keep these lines when you refresh the rest, and
check the sums when one of the programs grows: each group must stay under
131,072 bytes.

### Image size

[prune.sh](prune.sh), the hwdb line in console.sh and assets.sh leave out
what nothing on this device reads. Each name must exist, so an upstream
rename stops the build. Sizes are zstd SquashFS at the image's 128 KiB
blocks, measured in the cloud on 2026-12-21. The artwork is the pinned
input. The other rows used Ubuntu's arm64 systemd 255 and the data of kbd
2.6.4 as stand-ins, so expect a different number from our build.

| Left out | Before | After | Why nobody misses it |
| --- | ---: | ---: | --- |
| Touch and 3DS overlays, two XMB icon themes | 33.4 MB | 17.3 MB | No touchscreen. The default XMB icons stay for Ozone and on-screen messages |
| PCI, network-card, USB, ACPI, Bluetooth and FireWire names in udev's database, source and compiled | 3.2 MB | 0.1 MB | Only listings print them. The compiled file goes from 12.3 to 0.24 MB |
| systemd clients and helpers, unused udev rules, console keymaps and fonts | 7.1 MB | 4.1 MB | bird-init is PID 1 and there is no console login |

#### Second pass, measured on build 15

Build 15's real SYSTEM (296,181,760 bytes, 899 MB unpacked, 2026-12-23) was
unpacked and rebuilt with the same options. The rebuild without changes was
297.3 MB, with the four rows below it was 288.8 MB, so they are worth 8.5 MB. In build 20 and later.

| Left out | Unpacked | Why nobody misses it |
| --- | ---: | --- |
| PortMaster's x86-64 programs and LÖVE libraries | 11 MB, and the same again on the card at first use | Its scripts pick a program by `DEVICE_ARCH`, which is aarch64 here. Also left out of the PortMaster part |
| Python's `ensurepip` (the bundled pip) and turtle | 2 MB | Nothing calls them, and no start script in PortMaster's 1,553 ports does. No Tk, so turtle cannot draw |
| DejaVu Serif and ExtraLight | 4 MB | A serif request gets the sans face. Ports that want DejaVu bring a copy |
| `pci.ids`, `usb.ids` | 3 MB | Only listings read them |

Separately, `cores.sh` now packs the relative relocations (RELR) of the four
cores where they are large. Linked from the pinned sources with Ubuntu's GCC
13 and LLD, which is a stand-in for our toolchain:

| Core | File, before and after | In SYSTEM, before and after |
| --- | --- | --- |
| fbneo | 71.9 to 52.7 MB | 14.77 to 13.37 MB |
| mame2003_plus | 39.7 to 29.6 MB | 7.49 to 6.88 MB |
| genesis_plus_gx | 12.4 to 8.5 MB | 0.92 to 0.76 MB |

stella is included on the same grounds and was not linked in this trial. The
[earlier linkage control](../a53/README.md#direct-linkage-control) rejected a
global RELR flag: from a RAM root FBNeo's load went from 137 to 127 ms and
the others stayed within their spread. It did not include card reads, where
these files are now 19, 10 and 4 MB shorter to unpack. Needs a unit: cold
first launch of an arcade and a Mega Drive game, before and after.

**An address of their own (2026-12-23, on `claude/project-thread-cjmaol`, its line in the C library on main).** Packed or
not, the same pages were still read, unpacked, changed and copied at every start. On build 15 that is
3,350 pages of 4 KB for FBNeo, 2,964 for MAME 2003-Plus, 1,517 for Flycast and 184 to 296 for mGBA,
Genesis Plus GX, Stella, PUAE and Beetle WonderSwan. The recipe links these eight for one address, and
[one line in the C library](buildroot.patch) skips the table when a library lies where it was linked for.
If the place is taken, it loads elsewhere as before. ARM64 build with Ubuntu's GCC 13 and LLD, glibc 2.41, under
QEMU's user mode on this x86 host, so counts and not times: page faults while loading 3,195 to 19 (MAME 2003-Plus)
and 1,644 to 20 (Genesis Plus GX, before its option tables were cut). Those 12 and 6 MB also no longer
count as the game's own memory. Address randomization is lost for these cores only. Owed on a unit:
cold and warm start and memory of an arcade, a Dreamcast and a Mega Drive game.

Looked at and kept: the SSH client and util-linux tools (the Terminal app is a
command line), PipeWire's spare modules (audio checks need a guest first),
disk repair tools, `swapon` and `pw-metadata` (ports run them), and `usr/lib32`
FFmpeg ([choices](../../docs/CHOICES.md)). The largest items left are optional
parts: KOReader, PortMaster, PPSSPP, the arcade cores and DraStic. PortMaster's
Chinese, Japanese and Korean fonts are 17 MB packed, a choice for a build with
fewer languages.

Kept on purpose: `systemd-sysctl` (udev runs it for each new network
interface), `systemd-hwdb` with the input rules (user rules are compiled
with them), and every unit file (small, and early startup binds over some
by path). `/etc/nsswitch.conf` no longer names systemd, so an unknown user
or group is not looked up through its library. Removing the security-key
rule saves udev a process for each HID interface that is plugged in.

zstd level 22 instead of the default 15 was rejected: 0.8% smaller, but
3 to 6% slower to unpack (x86 host, 128 KiB blocks, three alternated pairs).

Needs C, on the next SYSTEM build: the image size, the application contract
and first-game times against the previous build, a USB pad and a USB sound
device plugged in, Wi-Fi with name lookup, and Bluetooth pairing.

A single link exposes base modules and firmware when no additions exist.
Keep the upstream merge and depmod path for overrides. Precompile the
board hardware database into the image. Only nonempty user rules trigger
a writable rebuild. The compiler sees /run as /etc/udev within that unit
so it writes the same /run/hwdb.bin as the birdOS cache helper.

The independent root enables `--charge-policy` on the existing
powerstate worker. The runtime directory marks an active owner for
Tools and the optional screen-off guard. A user-installed or masked
charge-limit unit retains precedence. The same uevent subscription
and capacity sample serve charging and the low-battery warning.
Inotify handles saved edits. The powered timer is disarmed on
disconnect and the warning retains its own cadence. An unreadable
connection discards the saved USB budget and keeps the retry timer.
Reconcile the enable bit only on divergence. Preserve the previous
decision at 69% for a saved 70% ceiling. Never enable on a failed
control read or unhealthy supplies. Older kernels retain the status
interface. A retained local service can use the new control as well.
On H700 the MUSB gadget passes its power request to the generic USB
PHY, which has no AXP717 setter. The limiter checks the live PMIC
ceiling on its powered tick. It bounds a configured 500 mA birdlink
even with a DCP label or a later increase. It defers restoration during
enumeration or suspension. See the
[lab policy](../../DEV_WORKFLOW.md#screen-off-charging).

Every USB supply event starts a fresh look at the input limit, even when
it still says online. A quick replug can arrive as one such event, and
charger detection can lower the limit after it. For ten seconds after the
event a changed limit does not end the check. Later reductions stay.
A lost event socket or failed wait restores the saved limit before exit.
`test-powerstate.sh` runs the worker's own loop through these cases in
simulated time. On the previous worker both replug cases stayed at 100 mA.
Neither has been observed on a handheld.

### Power owners

| State | Awake | Standby |
| --- | --- | --- |
| Charge enable, faults, health | Kernel AXP717 driver | Same |
| Charge ceiling, passthrough, USB input limit | `bird-powerstate --charge-policy`, or a local charge-limit unit | Same |
| Power light | `bird-powerstate` | `bird-standby` |
| Lid, power and volume keys, brightness | `bird-fixed-controls` | Lid and power only |
| Panel power, mute, stick polling, online CPUs | Their normal defaults | `bird-standby`, from a RAM record |
| CPU and GPU governor | `bird-ready` at startup, with the saved setting (the start-up scripts when it hands over), then the supervisor and the content runner | `bird-standby` |
| CPU ceiling and GPU hold of a [power mode](../../docs/GAMING_STACK.md#modes-in-the-launch-owner) | `bird-scope run` during a game, restored from `/run/bird/perf.state` on exit or by `bird-scope recover` | Left in place; standby changes only governors |
| Timed shutdown, or [deep sleep](../../docs/DEEP_SLEEP.md) in its place | None | `bird-standby` |

The lid switch reports only changes. So that a start with the lid already shut
goes to sleep, `bird-fixed-controls` also reads it once, 10 s after it starts,
and sends a shut lid on as a close. Host-tested only.

The power light is green, and red at or below a level: 35%, or the choice in
Settings > Power & sleep > BATTERY LIGHT. The charge
alone decides, on the cable or off it, with one percent of slack on the way
back to green. It is steady, as on the Game Boy Advance SP.

Settings > Power & sleep has a row for each color: POWER LIGHT
(`Bird/state/power-light`) for the green one and BATTERY LIGHT
(`Bird/state/low-light`: a level, or `off`) for the red one. Both are on by
default. With both off no light comes on. They take effect once
`bird-powerstate` runs, after storage, so the light is on during the start.
Failure blinks and the screen time warning still blink. The charging light is
not driven by birdOS.

At the red light's level (35% when that light is off) "Battery low. Plug in."
also shows, once until the cable comes: by RetroArch in its games, by
`bird-kiosk` for DS, PSP and ports, else as the menu's toast. It is sent from
the battery check there already is, and takes no button. Apps that draw the
screen themselves don't show it; the menu does when you're back.

`bird-powerstate` writes no LED while `/run/bird/standby.state` exists, so
standby can't save a color that changed under it. The next battery check after
a wake corrects the light, up to 40 s later on battery.

At power-on the loader lights it. The source of both loaders now drives the
green pin (PI12), so the next loader written shows green from the start, and
blinks green if it cannot read its files. Loaders written before light red
(PI11) until Linux's device tree turns on green.

`bird-powerstate` writes neither governor. It used to set a default at its
start, beside `bird-ready`, and could replace the saved setting.

`bird-fixed-controls` asks evdev for Select, Start and Menu only. On a
Linux 6.12 guest with a virtual H700 pad, 1,000 stick frames woke the old
binary 1,000 times and the new one never, n=3. 200 A and D-pad events went
from 200 wakeups to none. Select+Start still woke it four times and ran the
exit helper once. A kernel that refuses the mask keeps the old behavior.
This is scheduling work, not a measured battery saving.

### Power decisions for the pre-release pass

- **An input left at 100 mA** (changed 2026-12-26). A crash or forced off above
  the charge limit leaves the PMIC there through reboot and power-off. It was
  left so because no data link proves a higher budget and the chip's charger
  label is not proof. But nothing then raised it on a wall charger until a
  replug, and a handheld nobody is at can sit on its charger and run down. Now
  a start, or a replug, that finds 100 mA with a healthy cable waits ten
  seconds and sets 500 mA, never more, if a host is configured, or if there is
  none and the chip detects a charger. The label is still not proof: an
  ordinary port wrongly labeled a charger would be asked for 500 mA.

  | On the cable | `usb_type` ([driver](https://github.com/torvalds/linux/blob/master/drivers/power/supply/axp20x_usb_power.c)) | Data link | Input after |
  | --- | --- | --- | --- |
  | Wall charger | DCP | None | 500 mA |
  | Computer, running | SDP, or DCP as a Mac has been called | Configured | 500 mA |
  | Computer, asleep or enumerating | SDP | Suspended or unfinished | 100 mA, as before |
  | Charging port of a hub or computer | CDP | Any finished or none | 500 mA |
  | Cable without data wires, or an odd supply | Expected SDP or unknown | None | 100 mA, as before |
  | Cable that sags below 4.75 V | Any | Any | 100 mA, as before |

  The labels in the table come from the USB charging detection method and the
  driver. None was read on a handheld with a real charger.
- Restoring a saved limit needs 4.75–5.25 V. The PMIC is rated to 5.5 V, so
  a charger above 5.25 V stays at 100 mA. Measure real chargers first.
- The menu polls the sticks at 100 Hz but ignores them. Pausing the poll
  removed about 300 ADC interrupts/s on C, but not reading them showed no
  battery difference on B. A kernel pause that needs no restore was
  [guest-tested and not merged](../../docs/IDLE_POWER.md#sticks-rest-without-a-reader-not-merged).
- Linux has no registered CPU idle driver and no qualified deep sleep.
  Both need a [trial loader](../../docs/DEEP_SLEEP.md).

The native handoff runs `check-charge.py` on the exact card binary
with regular files in a second isolated root. No device mounts enter
it. The same check on suspended C passed at 480 MHz. With twenty
interleaved starts per arm the older worker, new default and combined
owner used median 20, 24 and 24 KiB PSS. Child CPU including Python
chroot setup was 10.26, 10.51 and 11.44 ms. C's separate installed
Python limiter used 11177 KiB PSS in one idle snapshot. Keep these
measurements distinct from installed boot or energy savings.

### Software standby

The reference helper loads the full profile to find governors, input
devices, the audio server and a shutdown deadline. Its process list
misses direct sessions and its timer can outlive wake. The independent
image verifies all three policy hashes during construction and ships
one `bird-standby` worker. Keep the original script for the optional
policy installer, custom providers and older wrappers. Only the old
path uses the startup transform.

Use the verified policy at close. A legacy guard requires the active
local limiter, a native guard its own charge-ready marker. Both keep
waiting with USB power at the cap. The worker reads the two delays once
and uses the actual foreground publication. It owns its timer, input
grabs and private wake FIFO only while asleep. Monitor hotplug and
session publication while the lid is closed, including early boot.
Power and lid remain available. No change to the launcher's event loop.

Skip opening the two wake inputs and recheck names on the descriptors
we grab. Stop analog polling only on the exclusively held H700 identity
and physical path. Save the interval and sysfs inode before mutation.
Leave a disabled, replaced or reconfigured poller alone. Restore the
recorded value on wake, worker recovery and ordered foreground exit.
Release serially before CPU bring-up. The fixed controls can exec the
existing native resume entry when a snapshot is present. A failed exec
falls through to the wrapper. New closes still verify the provider.

When the shutdown timer runs out, use deep sleep instead if the loader
offers it. Today's does not, so nothing changes yet. Never on a cable, and
only with the native charge owner. `system.suspend.deep=0` turns it off. See
[deep sleep](../../docs/DEEP_SLEEP.md).

Blank before waiting for audio and cancel stale setup on wake. Keep
the panel, governor, LED, online CPU and mute recovery state in RAM.
Record the index, name and port of an unmuted sink before muting it.
Pass the open standby record to the wake worker. Under the volume lock
read the latest preference without saving it. Verify the same record,
selected route and every channel before unmuting. A replacement output,
missing preference or failed gain check leaves the mute in place.
Retain the dim-panel strike and publish readiness after restore. For
timed shutdown, thaw the application and require both foreground exit
and no unresolved [birdArch saves](#foreground-save-completion) before
requesting ordered poweroff. The guest tests run the built worker in a
separate chroot with no real manager, sysfs, panel or input devices.
Exercise timer expiry only there. Check live controls separately.

### Virtual service checks

The diskless QEMU test uses the linked kernel, early BusyBox, a loop-mounted
read-only SYSTEM and memory-backed FLASH and STORAGE. It checks PID 1,
D-Bus, udev data, the user service namespace, storage aliases, six overlays,
first configuration, the application contract, socket ownership, a Pulse
connection and eager frontend loading. Generated video must trigger a Lua
playback callback with null outputs. A second boot tests user firmware,
hardware rules and preservation of existing configuration. No network
interface, host disk, external card image or reference release is required.
Only a successful test powers off. Failures time out on the production
kernel because it lacks the virtual UART. To diagnose locally enable only
SERIAL_AMBA_PL011 and SERIAL_AMBA_PL011_CONSOLE in a separate kernel copy.
Never install that kernel.

This test substitutes for the screen, input daemon, power worker and
hardware-specific setup steps. It bypasses the bootloader, release selection,
physical storage setup, real ROMs and signed update. Run the separate boot
fixture for verification and damage tests. Hardware and provider parity,
including optional assets, remain independent gates.

### Device replay

Linux finds about 830 devices before PID 1 starts and a game uses some twenty.
`bird-dev` [restores the recorded records](../../docs/SUPERVISOR.md#device-events)
of the built-in ones. udevd replays everything else after the application
contract, or four seconds later when a game was queued. Nothing is dropped.
[coldplug.sh](coldplug.sh) writes the systemd units of the earlier two-step
replay, which bird-init does not read.

### Audio session

[audio.sh](audio.sh) fits WirePlumber to this device. Bluetooth audio moves to
a second instance, `wireplumber-bluetooth`, which only
[headphones](../../docs/BLUETOOTH.md) start. The main instance keeps routing, volume and defaults. The
speaker codec gets a fixed profile instead of a search through surround,
digital and capture layouts. Keep the stereo-fallback sink. The dedicated
bird-speaker and bird-headphones paths enable DAC, put mute and volume on
Line Out and switch the speaker amplifier according to the headphone jack.
The generic path could report RUNNING with no DMA progress on B.
WirePlumber normally persists each mute change. While the standby
record exists, skip saving muted built-in routes so a temporary mute
cannot become the next boot preference. Keep the previous route state.
During early close the volume script still waits for a concrete sink,
then defers to the wake worker that owns the record. Never unmute a
previously muted speaker on boot. HDMI and USB sound cards still use
the general search. With Bluetooth on, the
two instances together use about 2 MB more than one did. A real Bluetooth
headset has not been tried with the split.

Neither sound server loads the portal, JACK detection, profiler, X11 bell or
device factory modules, and neither asks for a bus. The main WirePlumber
instance has no bus either. At boot there is none to find. In a QEMU guest this
took 0.8 MB off the three processes ([idle memory](../../docs/IDLE_MEMORY.md)).
`pw-top` needs the profiler and shows nothing without it. Composition fails if
upstream renames one of these blocks.

SYSTEM also carries the proposed replacement for WirePlumber and
pipewire-pulse, [bird-audio.c](bird-audio.c) and `bird.conf`. Nothing starts
it yet. See [one audio process](../../docs/AUDIO_SESSION.md).

### Startup units

These units applied to systemd. bird-init uses
[its own table](bird-init.h), and only the RetroArch mount options still come
from here: the build fails if they stop matching that table.

[units.sh](units.sh) removes the eight reviewed system generators from the
finished root. Early init already mounts the fixed layout, `/etc/fstab` is
empty and the signed updater owns offline changes. The board uses no GPT
auto-discovery, TPM, generic command-line jobs or console login. Developer
SSH still requires the USB owner key and explicit opt-in. User unit links,
accessory discovery and recovery from verified media are unchanged.
An unexpected generator stops composition for review.

It also stops pulling in credential and password-prompt units, varlink
sockets, huge pages, message queues and the update marker. First-use helpers
no longer start a process to learn they are done. One process mounts
RetroArch's six writable views. The supervisor waits for its storage instead
of for the sound server and the bus. `seatd` loses its sandbox because its
only clients are root processes. Every other service keeps its own. Removing
those too gained nothing measurable.

The [private seed](../../docs/STORAGE.md) contains an empty machine-ID
file. The builder already chose the service set, so PID 1 can generate and
sync a local ID without reapplying all presets. Missing or `uninitialized`
files on older cards still need recovery. The source commit service checks
the real mount and uses a non-recursive bind to reach the backing file
beneath the transient ID. Only the first-boot marker can be replaced.

The multilib guest covers an unconfigured tree, retained overrides and
the intact seed. Check the backing ID, not just the visible mount, and run
the first managed game without preparing settings through a previous game.
The seed supplies the fixed panel files required for early profiles.
The real readiness and owner checks still run before every launch.

### Isolated trial on a handheld

[trial.sh](trial.sh) starts a complete SYSTEM with its own PID 1 on real
hardware, from RAM, without a restart or a card write:

```sh
mkdir kernel/work/trial
BIRD_SOURCE_VOLUME=<volume> tools/system/trial.sh compose kernel/work/trial
python3 -B tools/system/check-boot.py kernel/work/trial kernel/work/trial/fixture --ram 512
python3 -B tools/system/check-system.py kernel/work/trial --handoff --multilib
BIRD_TRIAL_RUN="<identity-checked runner>" tools/system/trial.sh send kernel/work/trial Replay.gb
BIRD_TRIAL_RUN="<identity-checked runner>" tools/system/trial.sh run source 20 'systemctl --failed'
```

Check the retained panel fixture before sending it. Compose uses the matching
armhf volume for the ABI probe. Both RAM trees alias `ROMS/ports` to
`ROMS/Ports` as on exFAT. Only the new source tree gets the fresh layout A
managed-save marker. The host checks the source SYSTEM and seed against
the retained manifest. It rebuilds the stock seed with the same verified
defaults using unsquashfs and e2fsprogs. Stream each seed into its own sparse
RAM file. Mixing the two gives the installed reference the new first-run
profiles. Keep these trees separate from the real DATA partition.

[trial.py](trial.py) pauses the launcher and the installed audio, input and
power services, gives the new system its own cgroup, mount, PID, UTS, IPC and
network namespaces, and restores every changed knob, sysctl, mixer and
service afterward. [trial-early.sh](trial-early.sh) takes the place of
initramfs `/init` and sources the release's real mount-storage.sh. Mount
namespaces share devtmpfs inodes. Use a private tmpfs and recreate only
the device nodes a trial uses so udev cannot change installed permissions.
Exclude attached loops. Card, console, watchdog and memory devices are
null nodes, CPU online files are ordinary files, the charger is read-only,
and power and SysRq writes go nowhere. The
gate requires external power, at least 20% battery, good health, safe
voltages and temperature, and the live 70% limiter. The installed CPU
mask (CPU0 alone or all four CPUs) must stay fixed. A trial ends after
ten minutes at most. Only the inner shell expands variables in commands.
A failed command fails the trial after restoring the installed services.

For a queued action the observer checks the foreground scope for a known
provider process. It records CRTC framebuffer changes and the first
advancing PCM pointer separately. The compositor can flip before the
client draws. Observer CPU time covers the sampling loop only.

For settled menu measurements add `--idle` after SECONDS with no queued
action. Starting 12 seconds after both contracts, the host samples the
trial's process list and proportional memory (KiB) twice, five seconds
apart, before starting a probe inside the guest. Check the process lists
for remaining one-shot work. Use the change in cgroup CPU microseconds
over the measured interval. This excludes kernel memory and the installed
system. The profile marker, application contract and audio sockets are
separate milestones. A socket alone does not prove usable audio.

It uses the installed kernel and that kernel's modules. It cannot show a
loader, our kernel, a real restart, cold entropy or a person's view of
light and sound. It needs about 800 MB of free RAM, so a 1 GB unit cannot
run both arms. Remove `/tmp/bird-pid1` when done.

### Foreground save completion

Both independent scope launchers supply the manager's invocation ID.
Before entering play, birdArch claims a private directory under
`/run/bird/unsaved-ID`. Only a completed close can remove its own claim.
A killed process can leave an empty claim. Failed cartridge publication
and failed automatic state publication each count, even if the other
succeeds. A failed close returns 74 and attempts to retain each missing
output as ordinary raw or RZIP bytes in RAM. Zero denotes the state and
positive numbers denote cartridge parts on the first attempt. Use each
`.path` to identify its `.data`. The pair can include held progress.
No replay over live saves. Core-private files still need their own checks.

A periodic battery rename can become visible before its directory sync
fails. After that failure birdArch rechecks the resolved parent even for
byte-identical saves in this process. This keeps a later comparison from
silently clearing the fault. A transient failure can finish on close.
A persistent one must retain the claim and attempt RAM recovery.

A large state takes seconds to compress and write. RetroArch holds
`/run/bird/saving-ID` from the start of its exit save until its writers
finish, and `bird-scope stop` then waits up to 20 seconds instead of four
before it kills. A stuck game without that file is still killed at four.
On B a Dreamcast state reached the card 4.1 and 4.2 seconds after the signal,
later than the old kill, and one exit was killed mid-save. The fix passes the
real scope check with live, finished and stuck saves in a cgroup2 container.
In isolated runs on B, 12 of 12 exits (six Dreamcast, six N64) saved without
a kill. The Dreamcast exits took 4.24 to 4.41 seconds, past the old limit.
Six kills sent by the test in the middle of a save each left a complete state
that loaded. They also left unfinished `.bird-save-*` files of up to 9 MB,
which nothing removes yet. The fix is installed as part of v6.23-ic1f945a, with
[saving behind the menu](../../docs/RETURN_PATH.md#saving-behind-the-menu).
The emergency chord keeps its own shorter limit.

A claim with a `job` file belongs to the [background
writer](../../docs/RETURN_PATH.md#saving-behind-the-menu). The timer and menu
wait for it, with the screen already dark, before they power off.

The timer and menu refuse ordinary shutdown while any other claim remains.
[Recover over USB](../../DEV_WORKFLOW.md#recovering-a-failed-game-save).
An emergency cutoff, loss of power, exhausted RAM or a kill before
capture can still lose progress. A hold alone proves no bytes survived.
The host checks inject failed cartridge, state and combined writes,
kill the writer and check a later healthy owner. A multilib guest with
the isolated frontend and timer, real scopes, simulated lid and mock
power dispatch blocked three full exFAT closes and allowed a writable
control. Check the complete build and export path together next.

## One game, one process

The supervisor first calls `bird-scope run REQUEST`. [bird-run.h](bird-run.h)
owns fixed RetroArch, PSP and port sessions and the built-in player and
reader. Exit 75 leaves the request for the script. Examples include a live
compositor, an fMSX BIOS copy, unmanaged saves, custom profiles or binds
and the first launch that repairs `retroarch.cfg`.

The split build reads only the selected game
after the profile gate. The verified release inventory must list the bound
table. The first launch checks the open archive and attaches that same
file to a read-only loop. Reuse requires the same kernel mount, receipt,
two SYSTEM links and exact metadata. The first native use of an existing
shell mount verifies its backing file. An absent legacy contract keeps
the shell route. A broken or unauthorized one consumes the request and
stops. `system-packs-test` uses a disposable table and the real archive,
including conflicting files in the writable overlay.

On a configured panel the built-in player and reader can start bird-kiosk
from the profile contract while audio services start. Require the exact
display exports and final export link or wait for full readiness. Keep the
MPV wrapper, one input owner and the position adapter. Check both spellings
of Ports and recheck for an existing KOReader script, installation or
dangling link just before exec. Leave split media to the verified route.
The built-in KOReader initializes SDL video, input and events. It can
open a book without
starting audio or requesting a volume restore. The guest stops WirePlumber
and withholds general readiness. It checks that a book leaves audio alone
and the next song starts it. It also forces a kiosk failure.

An early selection can need a service job before the foreground job.
The manager accepts one subscription per connection. Reuse its
`JobRemoved` match when audio has to start, then require the scope's
exact job, unit, pidfd and invocation. The guest forces WirePlumber
inactive before a launch to exercise both jobs on one connection.
The audio job wait includes the runner's signal descriptor. A termination
during startup withdraws the request, including when a readiness event
arrives with it. The child stays gated until the final cancellation check.
The guest also holds a real job across cancellation and checks for no exec.
The volume worker gets the exact launch token. A delayed worker loses
authority when that lease expires. Reap it before returning to the menu.
See [audio ownership](../../ACTIVE_PATH.md) for the gain and mute rules.

The independent SYSTEM builds [bird-gain](bird-gain.c) against its Pulse
client. One call reads every channel, mute and the selected output. One
key action uses a single connection for the write, readback and conditional
unmute. Beside a game that opens, `bird-gain restore TOKEN` only looks, at the saved level,
the output and the codec's jack and speaker switches. Nearly always nothing has to
change, and one program replaces the script's shell and five (on C 13.6 instead of
56.5 ms, 44 ms less processor time). Otherwise it becomes `bird-volume.sh restore` under `timeout`. A restore also checks the observed
index, name, port and lease.
It reads the lease again after the gain reply, with the same owner, armed
and start-time rules as `bird-volume.sh`, before releasing mute.
Boot preserves mute. Close acts immediately on an audible sink. When
the sink is muted, the bounded observer joins any outstanding writer and
checks the same standby record and route again before deciding whether
a mute is needed. A timeout or replaced route cannot grant wake authority.
Wake joins the volume lock and reads the latest
level in this process. Honor the last value for each key with system,
bare and global precedence. Missing or malformed levels cannot authorize
an unmute. A guest-only link of [the gain helper](bird-gain.c) replaces
one write with a failure, a success reply without a gain change, or a
switch to another output already at the requested gain, or holds the reply
while the owner disarms, exits or loses its lease. Those outputs must
stay muted. The guest also removes disposable outputs and holds
a restore after reading 30%. Expiring the lease, saving 35% with a key,
or both must leave the new state untouched for both lease formats.
The stock wrapper uses named pactl requests when the helper is absent.

PPSSPP, DraStic, MPV and the built-in reader need the kiosk compositor, which
also draws the volume display. The owner starts it as its own child before the
audio work. The kernel kills the kiosk if the owner dies, and the kiosk holds
`/run/bird/kiosk.lock` while it lives, so recovery knows when the panel is free.

The owner opens the display socket itself and passes it in
`BIRD_KIOSK_LISTEN`. These four speak only Wayland, so they start beside the
kiosk and their connections wait in the kernel until it serves them. If it
dies or is not ready in 5 s, the owner stops the scope and returns a failure.
Ports may bring X11 or probe the display, so they still wait for the panel.
Build the kiosk and `bird-scope` together: an older kiosk ignores the socket.

`start_ppsspp.sh` rewrites the same lines of `ppsspp.ini`
on each launch. The owner does it too, once, when one differs, and copies the
settings for the first PSP game on a card ([bird-psp-ready.h](bird-psp-ready.h)). It
declines when `system.cfg` sets any PSP, performance, achievement or cloud backup
option. The script handles that launch, and such
a game keeps no place when it is left. Up to build 20 that was so for the first
PSP game on every card.

DraStic runs [start_drastic.sh](start_drastic.sh) inside the scope. The owner
supplies the environment and settings path, so the starter skips
`/etc/profile`. Profiles, save folders and the five DS settings stay with the
starter. A per-game DS entry, performance option or missing component declines.

DSperate is the open second choice for DS ([bird-dsperate.h](bird-dsperate.h)), a part that a person
adds. Its program is the switch: without `/usr/bin/dsperate` nothing here changes. It plays when `play-choices`
names it for the game or for DS, or when the card has no `DraStic` folder. It draws to the panel itself,
so no compositor starts, and it uses the save file in the folder where DraStic has it. Two different saves
of one game in DraStic's two old places start nothing, as with DraStic.

A port is any `.sh` in `Ports`, with no list of known ports. The owner adds
nothing to a port and changes none of its files. For the first port of a
boot it runs `prepare-ports.sh` beside the display's and the sound's start
([bird-port-ready.h](bird-port-ready.h)); only the first copy of PortMaster to
a card goes through the script. Builds up to 21 sent every port there: the menu
writes `ports`, the table below `Ports` (found on C, 2026-12-25). Stardew Valley keeps its own script
path. `gptokeyb` turns the pad into keys. After Select+Start it sleeps for 3 s
before it ends, so the owner kills it once nothing else is left in the scope.
With build 21 the menu waited 3.06 of 3.20 s for the scope to empty, twice (C, 2026-12-26). It
and `gptokeyb2` can't end the game themselves
([who is asked](../../docs/RETURN_PATH.md#who-is-asked)).

Every port sources PortMaster's `control.txt`.
[portmaster-control.txt](portmaster-control.txt) replaces ROCKNIX's copy. It
states the fixed device facts instead of detecting them, but only for the
`device_info.txt` versions it knows (0.1.15 and 0.2.9). Any other version
detects as before. It also looks up the built-in pad in the controller
database. ROCKNIX reads an EmulationStation file that birdOS does not have, so
ports got SDL's guess, with A/B and X/Y swapped. A PortMaster update ends by
copying this file back from `/storage/.config/PortMaster`, and
`prepare-ports.sh` restores it once per boot.

The folder table is generated from `rocknix_tuple` and `retroarch_binary` at
build time. The profile environment is a fixed table, because sourcing
`/etc/profile` gives the same result on every launch. A profile file that the
system did not write declines.

It needs no guard service. Its child waits on a pipe, enters the scope by
pidfd and can exec only after the exact invocation is on record. A dead owner
therefore leaves nothing or one recorded scope. `bird-scope recover` ends
that scope through the normal exit path and then drops the lease. An owner
killed before it recorded the scope can leave the manager an empty unit that
stays active, so recovery stops that too. The
supervisor calls it while a lease blocks the menu, and `essway.service` calls
it when it stops. The kernel's `cgroup.events` reports the last process
leaving, so nothing stays connected to the bus during play.

[check-run.py](check-run.py) runs whole sessions in the disposable guest with
a stand-in frontend, PPSSPP, DraStic, port and kiosk: status, arguments, environment against
`/etc/profile`, log stages, exit control, signals, a surviving descendant, a
kiosk that fails, every decline, and recovery after killing the owner
throughout a launch. The production kernel has no serial console, so when a
guest restarts or times out, `check-system.py` prints the journal from its
memory. Only a power off passes. The check does not hold up `rocknix.target`,
which restarts a boot after 45 s.

## Foreground owner

The existing per-app scope keeps descendants under the same lifetime as
the foreground. Its shell owner publishes a pending token before launch.
The common source root provides `bird-scope` on demand. No service,
boot work, new library dependency or idle process. With the same apps
and kernel, the native SYSTEM grew by 4096 bytes for a 14224-byte client.
Keep this in the base across pack choices.

The child waits on two short-lived FIFOs. Only after the runner has
published the exact PID and start time to its crash guard can the child
start its scope. Under bird-init `bird-scope` makes the cgroup itself, with
[no request to PID 1](../../docs/SUPERVISOR.md#milestones). The manager
protocol below is its systemd path, where the child asks the [systemd manager](https://www.freedesktop.org/software/systemd/man/latest/org.freedesktop.systemd1.html)
to start the scope with its own pidfd. Require the matching successful
job, invocation and system slice. Only after the runner publishes that
identity under lock can the same child exec the app. Close both channels,
preserve literal arguments and pass INVOCATION_ID. A missing confirmation
fails closed. Never retry an ambiguous launch with another provider.

After adoption use the invocation object, even for Kill.
Observe UnitRemoved and recheck. Queries return 0 for active, 1 for
confirmed gone and 2 for unknown, including mismatched identity. Only
confirmed absence releases ownership. Allow over four seconds after TERM
before escalating a still-active invocation. An exit needs no lock to
read an active record, and a live owner [removes its own](../../docs/RETURN_PATH.md).
A pending record remains locked through final revalidation. A rejected bootstrap before the
second permission has no application children. Reap it and retire its
own pending record without adopting an existing same-name scope.
Retain named recovery for the older shell provider.

The native guest exercises an ordinary app, surviving descendants, a
pending record, name reuse, manager failure and a TERM-resistant child.
The same disposable check ran on C.

The pinned manager resolves the 128-bit suffix on the first Unit
property read. Require the same Id, LoadState and ActiveState. Only
the exact missing-invocation error or confirmed inactivity proves exit.
Keep the shared bus. Building the manager's private connection for each
short request cost more on C.

For standby, take the runner's publication lock, validate the complete
active record, pin its v2 freezer file and check the invocation and
group against the manager before writing. The reference hybrid layout
also exposes v2 under `unified`. Its manager declined FreezeUnit.
An already frozen group stays under its original owner's control.
A private RAM lease records the invocation, device and kernfs inode
before freezing so wake can recover without D-Bus. Serialize this with
stop through the final manager reply. Thaw only the leased group before
TERM so its save gets the normal grace. The disposable guest and C tests
include a detached descendant, a separately stopped process, a pre-frozen
scope, a stale invocation, manager loss and a completed save while exiting.

## Storage and optional compatibility providers

The system step also runs the existing seed builder against the actual image's
13 hash-checked defaults. Inspect STORAGE next to SYSTEM. The override guest
decompresses and mounts a disposable copy of this ext4 image. Never replace
a configured volume. The first guest separately exercises the empty-profile
case. The compatibility fields in os-release and the /roms and /system links
allow the existing ports to identify their paths. NAME and ID identify birdOS.
All profiles and the private layout rehearsal use the same
[fresh STORAGE v1 pin](../../docs/STORAGE.md) as the compatibility build.
After changing the seed recipe, reconstruct it from scratch on both hosts.
The former arm64 source-only digest `95763881` predates the explicit ext4
feature set and signed directory hashes. It carries no upgrade authority.

For a broader guest comparison on the same volume, **after** the basic
image and clients, run the following steps.

```sh
tools/system/build.sh fetch-providers
tools/system/build.sh providers
tools/system/build.sh port-libs
tools/system/build.sh fetch-reader
tools/system/build.sh reader
tools/system/build.sh dsperate
tools/system/build.sh system-full
tools/system/build.sh system-full-test
```

This adds seven locked codec and SDL packages after the base so optional
headers cannot change the baseline compile. It stages PPSSPP with SDL3 and
SDL3_ttf linked in and the source FFmpeg, OpenBOR, Box64, gptokeyb, inputfilter, control-gen, list-guid,
oga_controls and the DraStic touch shim. Buildroot must finalize SDL before
checking each executable with the target loader. OpenBOR must omit the
SDK RPATH. Check /work/providers/manifest.sha256 and /work/console-full.
The full guest checks those library paths and imports the Python and SDL
provider modules in the expected ports directory. It does not establish
gameplay, input or accessory parity.

OpenBOR opens one selected PAK before SDL. The engine's independent
asset seeks use the open descriptor through procfs. Only the original
basename reaches title and save code. Reject stems over 246 bytes rather
than truncating a controls filename. Never clean or populate Paks or
fall back to a second catalog. Keep per-title settings or link missing
ones to the seeded master. The game owns its keyboard helper and drops
the old one-second exit delay. Both provider builds link the engine to
`check-openbor.c` and run it in a disposable profile.

OpenBOR claims the [foreground hold](#foreground-save-completion)
during publication. A failed write keeps the hold and attempts a RAM
copy. Retry by saving again to that destination. The engine stages the
difficulty table and companion script before replacing either. Hard
links beside them, `Title.sav.old` and `Title.sNN.old`, keep the old pair
until both names changed. Failure before the level rename restores the
companion. When the game or the power ends in between, the next start of
that title does so before the engine reads anything: one lookup when
nothing was left. `check-openbor-pair.c` ends and fails every step.
A level, score, settings or button file that is cut off or of
another version of the engine gives way to the next one, and a copy stays beside it as
`NAME.damaged`, then `.damaged2` and so on ([bird-aside.h](bird-aside.h)). A level's scripts
are kept with it under the same number. If the name and suffix would exceed 255 bytes,
the copy keeps its full name in a folder called `.damaged`, `.damaged2` and so on.
A file that the card can't read is never replaced: what the
game saves then waits in RAM, and the menu says so after the game. Empty control
lists are valid. Unchanged small settings and scores skip publication
unless a sync is still outstanding.

The managed-provider contract still requires the pinned PortMaster release.
Use the shared configurator bootstrap, compare the shell and Python entry
points and modules to their tagged sources, then check the installed tree
with the runtime verifier. The full and multilib images expand the archive
at construction. SquashFS shares identical file bodies. On first use
`prepare-ports.sh` copies the two largest directories alongside the rest
of the tree in private staging. All three copies and verification of the
destination must finish before publication. Existing cards keep their ZIP
bootstrap and installed checkpoints. The private start helper requires the per-boot and installed checkpoints to agree.
It never deletes a provider, re-extracts it or rewrites EmulationStation
metadata. Leave the existing installation and configurator packs unchanged.

Keep the following artifacts private pending source, license and security
review. A digest establishes identity only.

* DraStic is the preferred DS emulator and no build carries it: the person
  [adds their own](../../docs/DSPERATE.md#adding-your-own-drastic). The build
  fails if a file of it turns up ([check-no-drastic.py](check-no-drastic.py)).
  Only the full provider set installs [start_drastic.sh](start_drastic.sh), our
  settings and the touch library. Keep the working directory in the profile.
  Switching providers must never rely on replacing a player's profile.
  The build checks the starter's save directories, failures and mapper lifetime
  with temporary files. [check-drastic-save.c](check-drastic-save.c)
  exercises the arm64 glibc adapter built into the touch shim.
  Keep optional DS cores separate.
* PortMaster's sealed payload includes precompiled helpers, libraries and
  runtimes. The separate /work/providers/reader tree reproduces the selected
  KOReader port import, including HarbourMaster's signature line. Never copy
  this over books or installed settings.
* Box64's and Box86's guest bash and GCC libraries come from Ubuntu
  packages (x86.tsv, x86-libs.sh); 38 of the original 48 legacy
  port libraries still use upstream binaries from the compatibility
  inputs. SDL comes from the source build.
* Box86 also stages an i386 bash and five guest libraries from its pinned
  source tree. Replace guest binaries after validating the same ABI and
  license coverage. Neither emulator needs an executable host stack.

### Native applications without compatibility imports

The full profile combines standalone emulators, an imported reader port,
managed ports and x86 compatibility. PPSSPP and OpenBOR also work as
separate build targets. After the common SDK, boot, cores, apps and
clients, run the following alternative in a private build volume.

```sh
tools/system/build.sh fetch-native-apps
tools/system/build.sh native-apps
tools/system/build.sh fetch-reader
tools/system/build.sh reader
tools/system/build.sh system-native
tools/system/build.sh system-native-test
```

The native stage selects 6 of the 14 provider inputs before download
and builds the same seven SDL and codec extensions. It skips the Box
trees, x86 guests, legacy library bundle, proprietary DraStic, PortMaster
archive and GUI source, and old KOReader import. Keep the native reader,
PPSSPP data, OpenBOR and the common controls. Check the separate
/work/native-apps/manifest.sha256. The image and provider guest checks
do not need the full product. The independent reader fetch still needs
its own archives. Build it once per SDK. After `system-native` run
`tools/system/build.sh native-boot-test` for the layout A panel fixture,
specialized provider policy, checked default seed and PID 1 handoff.
This path needs neither the full SYSTEM nor the port compatibility tree.

With both full and native images present, run
`tools/system/build.sh native-update-test`. The **private** layout A
fixture starts from full and signs a native target. Specialize
the content runner before signing. Reject DS, managed ports and an
ambiguous or imported reader before display and audio setup. Recheck
reader ownership at dispatch. Never silently move a save to another
emulator or a book to a different profile. Test damage, interruption,
revert, repair, guest handoff, retirement and signed reinstallation of
full with the original runner and SYSTEM. Keep existing storage intact.
No public picker, production pairing or default provider changes.

For a **measured native selection**, pass the same independent plan used
with `compose-selection`. Keep its complete provider build roots in the
same private volume. The boot check needs no proprietary compatibility
environment; run the second command only when an authorized full baseline
is already available.

```sh
tools/system/build.sh native-boot-test native.json
tools/system/build.sh native-update-test native.json
```

The opt-in host readback needs squashfs-tools and GNU-compatible `nm`
with ELF support, plus temporary space for the extracted provider subset.
It independently hashes the original app, per-core and reader outputs
from the read-only build volume, checks the projected files against
`manifest.sha256`, and ties them to the actual compressed image. These
are trusted local inputs, **never** download-side receipts. See
[component bindings](../../docs/COMPONENTS.md) for the trust boundary.
Without a plan the original guest tests do not assert language identity.

In the comparison the native stage ran offline on the existing SDK
with the full providers, imported libraries and old trial directories
hidden. Only the 21 selected provider inputs were present alongside
the common archives. PPSSPP was the sole difference among 228 common
regular files. Its binary embedded 347 build paths. Buildroot ignored
the environment CFLAGS. Set the file prefix map in PPSSPP's own build
and check the generated compiler rule. All 228 files then matched the
full stage. At 87ec7ee the native SYSTEM was 224980992 bytes, or
220532736 with en/es/fr. In the source assemblies
all 10612 native regular files still match full. Full holds 98 more
regular files. SYSTEM is 317382656 → 224731136 bytes. No whole-device launch,
memory or battery result follows.

On disposable extractions exercise the image's userconfig-setup with
a fresh ext4 seed, empty profile, then pre-existing language directory.
Use separate storage for each case. Copy missing PPSSPP defaults with
the start script's cp. Preserve the linked or custom directory. Add
sample preferences for the reader, PPSSPP and legacy providers plus a save.
Switch only the read-only tree from full to native en/es/fr and back.
All 195, 207 and 207 file digests and link targets respectively stayed
fixed. German followed SYSTEM through the link. The custom directory
remained independent. These are host controls with paths redirected
into scratch space. No installed media was exercised.

### What ports expect everywhere

`port-libs` also builds three pieces for the base, listed in `out/base`:

| File | Size | In SYSTEM (zstd-19) | Who needs it |
| --- | ---: | ---: | --- |
| `usr/lib/libopenal.so.1` (openal-soft 1.25.2) | 1.34 MB | 0.51 MB | 31 ports directly, 72 on the LÖVE runtime, and the setup screen of 177 |
| `usr/bin/zip` (3.0, Buildroot's patches) | 0.22 MB | 0.09 MB | 348 start or setup scripts |
| `usr/lib/libSDL2_gfx-1.0.so.0` (1.0.4) | 0.07 MB | 0.03 MB | 10 ports |

The counts are from PortMaster's 1,553 ports on 2026-12-23, by text search, so
approximate. They are in the base because a port that sets its own library path
drops `compat`. No birdOS program links or opens them, so they cost no memory,
time or battery outside a port. They are not in `system-boot-order.txt`.
`portmaster-control.txt` sets two .NET variables instead of adding ICU.

Without these, 6 Feet Under closed at once on C (build 13): its setup needs
all three of OpenAL, zip and the .NET setting. With them from RAM it prepared
itself, played sound and drew 60 pictures a second (2026-12-23, n=1). The three
binaries came from a separate build with these options. The `port-libs` step
itself has not run with them yet; they took about 75 s at three CPUs.

The 32-bit compatibility pack provides its own `libopenal.so.1` and
`libbz2.so.1.0` under `usr/lib32`. GameMaker ports may require both before
the first picture. The two ABIs share [the OpenAL build](port-openal.sh)
and the same input archive. Both use PipeWire. [The armhf step](armhf.sh)
also builds the bzip2 library and checks both runtime names and dynamic
tags. None of this runs during startup.

Still missing, each for four ports or fewer: libGL, libXxf86vm, libXcursor,
7z, rsync, bc, patch, file and perl.

### Port library ownership

Legacy ports can opt into /usr/lib/compat. Do not add it to the global
loader path. The reference also supplies dependencies outside this
directory. Copying its upstream package alone left 11 SONAMEs missing
in the independent root. On C/C with a disposable copy of the original
private libraries the target loader reported 12 failures. Opening each
file with RTLD_NOW in its own unprivileged process found 13. The old
Theora encoder expected an already-loaded decoder to supply
th_comment_query_count. The new encoder declares the decoder directly.

Run fetch-providers to cache the extra 13 archives from the pinned
Buildroot recipes. The offline port-libs step requires providers.
It copies the cross environment into a disposable container, references
the completed SDK build prerequisites read-only and links just the 13
verified archives into private download directories. Buildroot locks
each package even on a cache hit. Preserve no lock files between builds.
All 36 compatibility manifest entries matched the earlier build. This keeps optional headers
and plugins out of other consumers. Retain the package licenses in
/work/port-libs/licenses and the matching GCC sources and runtime exception.
The compatibility path uses the existing compiler's libgomp sources for
SoX. An independent build without OpenMP loaded but changed its threading
contract. Keep threaded operation pending a matched resampling test.

* Reuse the source libogg, libopus, libcom_err and liblzma through four
  relative links. Build Theora decoder and encoder, GSM, LAME, OpenJPEG
  and WavPack. Check all ten against the older dynamic symbol names,
  versions, types and object sizes. Remove SDK paths from the new objects.
  ABI checks alone cannot establish behavioral compatibility.
* Keep the old VA libraries together and retain Snappy. New versions
  lacked older exports including va_FoolCreateBuffer and C++ symbols.
  Revisit as groups with actual port clients. Keep input, audio, loader
  overrides, offline use and settings common to all ports.
* Add Xfixes, Cairo, Pango and its Cairo and FreeType bindings, libgcrypt,
  libgpg-error, mpg123, Speex, VDPAU and libgomp. These support linking.
  They do not establish hardware decode, radio or rendering capabilities.

C/C loaded all 59 paths with the target loader and eager binding.
The full and multilib guests fork a clean child per path. The sets add
1,458,176 compressed bytes versus the incomplete images. Every regular
file outside usr/lib/compat matched the respective control by SHA-256.
The packs base stays separate. Recheck on any provider, SDK or ABI
change. Real launch, codec output and license review remain necessary.

For seven previously loadable paths a separate C/C RAM trial timed
fresh unprivileged process creation through eager load, close and exit.
USB, blank 4 and CPU0 at 480 MHz at both endpoints. Use wait4 directly,
BAAB ABBA ×4, 16 per arm. A first timeout-based harness polled for exit
and inflated WavPack to 19.57 → 20.14 ms medians. Keep the direct wait
results below, in ms median [range]. Three long candidate observations
were consecutive across different libraries, calls 194–196 of 224.
Endpoint checks cannot distinguish contention from loader work. No
latency or memory win established. Measure inside an actual port before
promotion.

| Library | Imported | New composition |
| --- | --- | --- |
| Ogg | 16.448 [15.999–16.975] | 16.453 [15.912–17.837] |
| Opus | 17.225 [16.654–17.771] | 17.100 [16.649–17.742] |
| FLAC with Ogg | 17.833 [17.351–18.481] | 18.032 [17.338–18.317] |
| LAME | 17.208 [16.649–17.987] | 17.382 [16.712–17.943] |
| GSM | 16.427 [15.869–16.928] | 16.326 [15.887–33.014] |
| WavPack | 16.635 [16.153–17.289] | 16.904 [16.633–39.810] |
| OpenJPEG | 17.655 [16.990–18.027] | 17.708 [17.105–27.704] |

### Language resources

Compose the UI resources in a private native, full or multilib image before
SquashFS. Unset BIRD_LANGUAGES keeps all languages. For an isolated
English, Spanish and French installation use the following on a volume
ready for system-full, without an existing console-full.

```sh
BIRD_LANGUAGES=es,fr tools/system/build.sh system-full
tools/system/build.sh system-full-test
```

The list selects **availability**. English remains the offline fallback.
It never sets a player's preferred UI or game language. Use en for
English alone. Use all for the original multilingual repertoire, including
languages unique to one provider. languages.py maps 54 private choices to
the pinned identifiers. Each active reader menu choice and each PPSSPP INI
has a route. A choice may have only one provider. Preserve an untranslated
provider's English fallback. Use the internal key duri for the PPSSPP entry
dr_ID. Spanish keeps both PPSSPP variants.
Keep Belarusian, Danish, Indonesian and Malay catalogs for saved reader
preferences without activating hidden menu items. Eight more reader
catalogs without menu entries or a corresponding PPSSPP resource remain
in all. Invalid tags, duplicates, unmapped menu choices and missing source
catalogs fail composition. Recheck coverage when updating either provider. Use existing verified input trees for offline
recomposition. Each variant must have a fresh output directory. Keep the
languages record beside the manifest. No public Pages controls, downloads
on boot, new processes at idle or changes to installed trust.

* KOReader normally parses PO text into tables when changing language.
  reader-catalogs.lua runs the pinned target LuaJIT and original gettext
  on the AArch64 builder. Serialize sorted tables and its existing plural
  function using that exact VM. Check every string and context in both
  directions plus 1,005 plural inputs per language before dropping the
  build copy of the PO files. Retain the upstream license and pinned PO
  sources. Regenerate on any reader, ABI, LuaJIT or locale change. Never
  accept independently supplied bytecode. Load only from fixed read-only
  SYSTEM paths with restricted names. Other domains retain their parser.
  On selective builds omit missing menu entries. If a saved language is
  unavailable, keep its preference but use English direction and plurals.
  The original changeLang cleared tables but retained the last plural
  function on early return. On C after Japanese, 0, 1 and 2 all produced
  the singular. After Arabic, 1 produced the plural. Restoring the existing
  default on reset fixed both explicit English and missing catalogs after
  Japanese, Arabic, French and Russian.
  The pinned menu offers vi and vi_VN but only vi has a translation.
  Hard-link the prepared file so either saved ID works offline. Selective
  Vietnamese menus offer the primary ID. The full menu stays unchanged.
  The full manifest gained one path, the same 185008-byte file, with
  no change in compressed size or the ext4 seed.
* PPSSPP enumerates its available INI files in /usr/config/ppsspp/assets,
  so the languages in SYSTEM are the ones it offers. First use copies only
  the settings and cheats. Cards from before build 18 hold a copy of the old
  assets, which PPSSPP asks only for a file that SYSTEM lacks. Do not delete
  it on upgrade. It can hold the owner's own translations.
* RetroArch and the cores retain their compiled languages, including
  option fallback independent of catalog selection. The launcher still
  uses its own embedded labels. Preserve C.UTF-8, numeric locale, keyboard
  layouts, content fonts, subtitle and audio tracks, game languages,
  dictionaries and accessibility. One book can need several scripts. The
  empty test root without URW Nimbus Roman failed to render even the HTML
  fixture. Among the original 76 regular TTF, TTC, OTF and CFF files in
  full, no two had the same SHA-256. Compare coverage and shaping before
  sharing fonts. Desktop translation, active preference propagation and
  physical glyph coverage are separate acceptance work.
  Avoid forwarding UI choice through LANG or an unconditional INI edit.
  A game's console follows the menu's language since build 20, see
  [Languages](../../docs/LANGUAGES.md#in-games).
  KOReader also derives keyboard and font defaults from its preference.
  PPSSPP's GetPSPLanguage uses sLanguageIni when GameLanguage is auto.
  RetroArch passes user_language to RETRO_ENVIRONMENT_GET_LANGUAGE.
  Trace these consumers before separating UI defaults from emulated state.

See the [reader measurements](../a53/README.md#prepared-language-catalogs).

Optional offline host reproduction, with the four existing SHA-pinned
archives `providers/{ko.tgz,koreader-translations.tgz,ppsspp-2.0.2.tar.xz,reader-luajit.tar}`
under the local source directory (no automatic fetch):

```sh
python3 -B kernel/rocknix/tests/test-selection.py --language-inputs "$BIRD_SOURCE_DIR"
```

This requires Python with the tar data filter, make, a host C compiler,
Clang/LLD, SquashFS tools and ELF nm. It compiles the **reader** VM
(not the common app VM), runs the real catalog generator twice with
a no-op logger, checks the application UI files and reads the resulting
SquashFS back alongside inert ARM test stubs. Two clean x86-64 builds
matched. For `all`, 52 PO bodies (36,475,655 bytes) yielded 12,084,390
compiled bytes and 45 PSP INIs. For `be,en,es,he,tl,vi`, four PO bodies
(2,860,154 bytes) yielded 1,003,999 compiled bytes and eight INIs; the
saved Vietnamese alias shares the compiled body. English kept no external
reader catalog and one INI. These are uncompressed host catalog sizes,
not a target VM, entire image, boot or application test.

To replay with **AArch64 user-mode emulation**, supply a trusted matching
glibc sysroot on an isolated Linux host with `aarch64-linux-gnu-gcc`, its
binutils, host GCC and `qemu-aarch64`. For example:

```sh
python3 -B kernel/rocknix/tests/test-selection.py --language-inputs "$BIRD_SOURCE_DIR" --aarch64 /usr/aarch64-linux-gnu
```

The fixture compiles the pinned reader LuaJIT for Cortex-A53, runs the
catalog generator in two processes, places the actual VM and translations
in the test SquashFS, then rechecks every extracted reader file before
running gettext. With GCC 14 and QEMU 10 the three locale fingerprints
matched the host. The readback loaded 53, five and zero reader IDs
respectively. KOReader's pinned menu names both `vi` and `vi_VN`; its
translation archive contains only `vi`, so the saved-language alias
must resolve to the same body. Belarusian is retained but hidden.
PPSSPP's `assets/langregion.ini` identifies `tg_PH` as Tagalog; the reader
has no corresponding PO. After each catalog, both the missing choice
and explicit English cleared the old text and plural rule. This exercises
the reader language path only, not the full frontend or H700 hardware.

For an independent replay with project libraries, use a fresh directory
containing `lib -> usr/lib` and only the corresponding `usr/lib` files
from a trusted local SYSTEM: `ld-linux-aarch64.so.1`, `libm.so.6`,
`libc.so.6`, and (for a normal GCC 14 build) `libgcc_s.so.1`. The test
checks the AArch64 ELF mappings, invokes that loader with its cache
disabled and requires its exact dependency paths before running scripts.
The minimal base without libgcc correctly refused the normal VM. For
that **test only**, setting `TARGET_LDFLAGS=-static-libgcc` linked the
compiler support into the VM and reproduced the same three fingerprints.
This does not add a reader or make that base a complete native image.

The multilingual full image took 319594496 bytes with PO catalogs and
316018688 with 52 prepared catalogs. With PO, selecting English, Spanish
and French reduced full to 311681024. In multilib, the same selection
reduced the prepared build from 353611776 to 349163520 bytes. These
controls predate the port library repair. With the repaired set the same
comparison was 355069952 → 350621696 bytes. The blank
STORAGE hash matched throughout. On C in two disposable chroots, keep the
same German preference and PPSSPP profile through all → selected → all.
The actual KOReader changeLang branch reported Sprache → Language → Sprache
with 42 → 3 → 42 entries. PPSSPP's German file disappeared and returned
through its existing link. Both settings and the link stayed byte-identical.
Linking PPSSPP's VFS and I18NRepo from the provider build on C gave
Einstellungen → Settings → Einstellungen for the Dialog category. The
native, full and multilib tests build check-ppsspp.cpp outside SYSTEM and also
check a missing language and an explicit fallback. Use a fresh process
each time. A failed reload inside a running process keeps its previous
language. Interactive rendering, existing user translation directories
and installed rollback remain separate gates.

### Read without an imported port

KOReader 8f71c0044 uses the upstream Linux build and 45 locked inputs,
including its private LuaJIT, patched MuPDF, CoolReader, fonts and translations.
The source rock supplies the pinned nested lua-Spore archive. Its upstream
mirror failed during acquisition. Check licenses and security updates across
that entire dependency set before promotion. The offline build checks a
reference raster, lays out a second document and exercises SDL hotplug with
the real KOReader event queue. Check both raw and mapped controllers.
Each mapping event acquires a reference, even if SDL returns the same
controller. Release the previous one after selection. Four removals on C
had left four deleted evdev descriptors open. The same RAM trial now keeps
only the live pad. The full guest repeats the input checks on read-only
SYSTEM. See tools/a53/README.md for comparable engine trials.

The reader view passes the key of the first painted page to DocCache at
close. Hints and lower pages no longer choose it by recency. An evicted
or invalidated tile stays uncached. This affects disposable pixels only.
The reader still saves book position and annotations separately. Defer
the disk index to a tile lookup and sort only when a new entry puts
the cache over budget. With 512 entries a Linux arm64 LuaJIT fixture
that used no tiles went from two directory walks and 2052 metadata
queries to zero. The build checks reopen, eviction and a missing file.
Check real PDF scroll, annotation changes and return on card.

On Wayland the reader owns its gamepad on the video thread. Opt in to
[event-driven input](sdl2-gamepad.patch) only there. Poll the existing
display, hotplug and H700 descriptors together. On input alone cancel the
prepared Wayland read before returning to SDL's pump. Use normal polling
for other pads, missing monitors, sensors, timed effects and delayed guide
buttons. SDL still owns repeat, signal delivery and timeout accounting.
Use a fresh AArch64 base for this patch. Provider guests drive two uinput
cycles and check the virtual-controller fallback under the headless kiosk.

On C in RAM, five alternating trials per arm, a stationary page went from
4,681 to 2 voluntary switches in five seconds. Rediscovery after a 250 ms
absence went from 2,760 to 15 ms. Across 100 turns per arm, median time
from test press to a changed framebuffer was 20.57 and 20.04 ms. The first
press after five seconds was slower in this sample (29.47 to 31.58 ms).
With separate one-second pauses, 80 turns per arm, median and p95 were
21.27/28.79 and 20.02/28.32 ms. These are synthetic input and scanout
observations. Measure battery use and physical button-to-light separately.

The Read handler validates the selection before dispatch. On an intact
storage view with no port script or data tree the full image uses the
existing managed scope and Wayland kiosk directly. GNU env changes working
directory only in the child. Writable settings live under
/storage/.config/koreader and book metadata stays with the book. The H700
raw joystick uses the existing port bindings. Generic controllers retain
the upstream path. A keyboard-less kiosk may have no keyboard focus, so
enable SDL background joystick handling only for this scoped client.

Keep the verified port path for existing or partial installs and the
reference image. Never retry a failed reader by launching another one.
Test existing port data, migration, accessory input, sleep, visible layout
and physical page turns before changing the default image or picker.

### PortMaster's programs from source

PortMaster's zip brings GPL programs without their source. `portmaster-tools.sh`
builds gptokeyb, gptokeyb2, libinterpose (from the pins in `providers.sources`)
and our own `sdl_resolution`, aarch64 in `providers` and armhf in `apps-armhf`,
and they take the zip's places. `oga_controls` and `retrodeck/` are left out:
preparing ports copies our `oga_controls`, and the other is for RetroDECK.
`portmaster-provider.manifest.tsv` names the sums of our builds. After a change
to a pin, the two files or the SDK's compiler, `providers` stops, writes the new
manifest to `providers/portmaster/` in the volume and says what to do. Source
for 7-Zip 24.09, whose `7zzs` stays PortMaster's build, is a locked input too.

### Hard-float compatibility

With the same BIRD_SOURCE_VOLUME, run (the providers build takes PortMaster's
32-bit helpers from apps-armhf, so it comes after it)

```sh
tools/system/build.sh fetch-armhf
tools/system/build.sh armhf
tools/system/build.sh apps-armhf
tools/system/build.sh providers
tools/system/build.sh system-multilib
tools/system/build.sh system-multilib-test
```

The first three commands use a separate volume ending in -armhf. The
101-archive SDK targets the same Cortex-A53. It builds Box86 and supplies
the 32-bit libraries that ports load. No 32-bit RetroArch or libretro core
is built: GBA, PlayStation and DS use mGBA, the AArch64 PCSX-ReARMed and
DraStic. Saves and states that gpSP, DeSmuME or the 32-bit PCSX wrote stay
on the card, untouched.
Box86 and Box64 need ncurses' terminfo symbols when running their bundled
shells. Checking only their versions missed that dependency.

Only the combined image imports this tree. Generate a single ABI-aware
loader cache offline with the native SDK's ldconfig. Mesa, PipeWire, SPA
and ALSA need their plugin search paths compiled for /usr/lib32. Test
those imports and both
x86 shell interpreters in the guest. The retained binary exceptions
remain private. This does not prove JIT correctness, rendering, physical
input, audio or compatibility with saves. Keep the existing optional pack
and signed installation until those comparisons pass.

### Configurator selections in the private root

After the 64-bit SDK, apps, cores and kernel, run

```sh
tools/system/build.sh system-packs
tools/system/build.sh system-packs-test
tools/system/build.sh select-packs shared music movies
tools/system/build.sh select-packs empty
tools/system/build.sh select-packs again sys-gb music
```

Build the base clients and cores with the base SDK. Adding provider
headers can affect feature detection. The subsequent **image** order
is independent. Buildroot keeps optional packages installed in its
target, so the fakeroot hook now chooses which runtime libraries go
with each provider set. The base and packs roots need none of the
seven extra packages. Native keeps SDL2_ttf and the Ogg,
Vorbis decoder and VPX libraries for OpenBOR. Full and multilib keep
every extension for ports, including dynamic lookup. Check literal
library references before splitting the packs. Revisit the choices on
provider changes, especially runtime construction of library names.

With the 1848cf0 frontends, reassembling base after all extensions
matched the 9210 unchanged regular files from the early build. Only
the reviewed frontend, charger drop-in and suspend variant differed.
Packs fell from 120885248 to 119685120 bytes. Native fell from
224989184 to 224722944. All 36 pack files, pack manifest and writable
seeds stayed byte-identical. Both guest profiles passed with defaults
and overrides. This is storage and construction evidence only.

### Source provider contract

Runtime producers own the fixed board policy, built-in providers,
their ABI and their immutable resources. Configurator, distribution
and update work consumes these outputs. Keep these interfaces compatible
and coordinate schema or ownership changes here before changing a reader.

* The private profiles emit SYSTEM, a **blank** STORAGE seed and
  `manifest.sha256` for regular files. Keep the seed separate from
  existing data. The file inventory alone does not authenticate an
  update or describe symlinks. The private fixture IDs and keys have
  no standing in a deployed release.
* Core and media selections use the existing `components.resolve`
  option IDs, `split.providers` ownership and `build_pack` payload
  writer. Keep `packs-manifest.json` schema 1 and release binding.
  A core's ELF and info belong together. Listen and Watch share MPV
  bytes but have separate launch permission. Materialize routes only
  for selected options and verify hashes before mounting.
* UI resources currently compose through `BIRD_LANGUAGES` and the
  tags in `languages.CATALOGS`. Preserve English fallback, independent
  user preferences, fonts and content language. Full compatibility
  includes proprietary inputs. Keep this a distinct choice from native.
* Linux consumes the board DTB and a matching kernel and module set.
  Coordinate size, load address, DTB or storage handoff changes with
  the pre-Linux owner. HDMI selection still needs the matching DTB.
  Keep the [boot contract](../../docs/BOOT_CONTRACT.md), including
  existing frame limits, until a reviewed transition. The source
  kernel currently supplies an 8533152-byte LZ4 frame and a
  16064520-byte Image. Changing the block size would require new
  signed hashes, loader compatibility checks and measured first-input
  readiness. The Linux runner consumes no timing hints from the loader.
  For P1b, the new raw Image (`f46f996b3b39`) through the SDK's zstd
  1.5.7 `--single-thread -19` gave 6262637 bytes twice, one frame,
  8 MiB window, no dictionary, SHA prefix `b294a64c6351`. Decompression
  matched the Image byte for byte. This is a packaging comparison.
  The kernel stage now writes both, and the card gets `Image.zst`
  ([state](../../docs/BOOT_STAGES.md#next-boot-work)). `Image.lz4` stays for the
  guest's test firmware.

The signed selection round trip passed with real SquashFS on arm64
Linux and the Mac. For the configurator owner, reselecting media
immediately after importing another card can act on the previous
selection. In Chromium the cartridge-menu assertion failed twice in
the full browser suite at ecb2785. Waiting for the new card's release
in `#addon-status` before each selection passed all 11 cases and five
repeats in an isolated test. Check this boundary in
`test_published_pack_size_checksum_and_release`. Keep launch permission
based on the loaded plan, independent of the shared MPV bytes.

Before SquashFS compression, the source staging tree supplies all 35 core pairs
and MPV directly to the configurator's LZ4 writer. Read back each payload
before replacing its leaves with the existing on-demand links. See
/work/console-packs for the base SYSTEM, STORAGE and private packs.
Each new selection gets its own directory, checked inventory and shell
routes. IDs come from the Pages catalog. Only supported core and media
routes are selectable here. Standalones, Read and port environments still
require a different composition. No Pages metadata or user data changes.

The lab selection matches C's GB and Listen scope. Both service guests
require no initial mount, failure on missing and damaged packs, reuse
of Gambatte through the cores overlay, denial of unselected Watch even
with shared MPV and successful MPV playback to null outputs. Keep the
reference split digest and signing policy separate.

Use a saved [source selection](../../docs/COMPONENTS.md) instead of
retyping provider IDs. The first command is read-only and needs no Docker
volume. Only invoke the second or third with the matching prerequisites
above. Split selections reuse the existing `system-packs` output; a fixed
profile invokes the existing native, full or multilib image recipe.

```sh
tools/system/build.sh check-selection bird-selection.json
tools/system/build.sh compose-selection split.json travel
tools/system/build.sh compose-selection fixed.json
```

Pick a fresh name for a split selection. A fixed profile takes no name;
its recipe owns the output path. A conflicting `BIRD_LANGUAGES` stops
before composition. The request only selects packaged UI resources, not
an application preference. It cannot change game language, fonts, input,
subtitles, book resources or writable profiles. Keep the recipe and its
catalog revision with the build; a plan alone does not pin its inputs.

### Source update and reader repair

After system-full, system-packs, firmware and early, run
`tools/system/build.sh update-test` with the panel default. The tool
specializes both launchers for layout A and an empty embedded catalog,
removes the developer writer and binds exact pack routes to the content
runner. The source root already owns the fallback save policy. Require
the second card-side wrapper to be absent. Keep the wrapper and its
source check for installations with the original SYSTEM.

The test uses an ephemeral key and private schema, with a separate verifier
instance restricted to the pinned kernel, panel tree and the two local
root digests. The reference updater must reject this contract. No loader,
card, persistent key, deployed selection or release configuration changes.
A valid signature does not establish supply-chain trust in the initial
local build. Both sides must already be trusted lab outputs.

Rehearse full to GB and Listen on ordinary temporary directories. Both
source rehearsals pack the signed target, verify and extract the local ZIP
and install those extracted files. The GB and Listen selection is checked
against the source split SYSTEM, not the reference digest. No website or
TUF server is used by these local build tests. Reject tampered inventory.
Interrupt at first file, runtime, boot, verification
and activation. Revert, retry, restore a damaged pack, repair a missing
selector and run the restored target through FAT to service and pack
checks before simulated acceptance. Preserve a save-profile sentinel
and the entire original seed. This checks software restart behavior only.
Physical FAT/exFAT persistence, key management, actual loader compatibility,
state migration and external repair remain separate gates.

`tools/system/build.sh multilib-update-test` covers the profile with both
ABIs. Build system-full, system-multilib and system-packs first, then a
second multilib image with fewer languages:

```sh
BIRD_LANGUAGES=en,es,fr BIRD_IMAGE_SUFFIX=regional tools/system/build.sh system-multilib
tools/system/build.sh multilib-update-test
```

It moves one disposable layout A through six signed updates: full to
multilib, fewer languages, GB and Listen packs, GB only, GB and Listen
again, then multilib reinstalled under its first name. Each step refuses a
different selection, a damaged file and the reference trust domain, stops
at six points, reverts, installs again, restores a damaged kernel, SYSTEM
and pack and repairs a missing selector. The restored release boots to its
services before acceptance, except GB only, because the pack guest plays
media. A legacy Game Boy save is copied to its managed owner first. After
every step the real runner must find the latest progress, the originals and
owner files must be unchanged and the installed STORAGE must be identical.
The saves are synthetic bytes and no core loads them here. check-migrate.py
covers real cores reading moved saves.

For a private layout A image,
add `--spare PREFIX OUTPUT` to the multilib rehearsal. The optional check
uses the card lab's FATtools environment and local filesystem checker.
It takes the last restored multilib release and a fresh seed. After the
ordinary synthetic FAT checks, the 2 GiB guest attaches the staged card
to a loop device and requires both the read-only FAT and writable exFAT
mounts before continuing through the source services. Only populated
sectors travel in cpio. The remaining space is sparse inside the guest.
A pass creates no production update pairing.

### Settings and controls

The direct launcher cache avoids the upstream settings generator on a
hit. On a miss, the upstream profile repeatedly started awk and sed to
resolve one key from the same input. The source profile indexes ordinary
settings once per generator, before loading user profiles. Keep the first
occurrence and the platform, system, bare, global lookup order. Title
rules and nonstandard keys retain the upstream path. The fixed board
identity comes from the checked DTB. The generator still owns filter,
platform and per-core policy. Only the filter decision writes
context scaling. Keep the wrapper for exceptional cases.

The upstream generator parallelized individual choices. Twenty-five
background functions wrote shared output, including a temporary executable
script for editing the base config. Call them in order. Use literal Bash
destinations for indexed values, keeping command substitution for title
rules, unusual values and user profile overrides. Pass exact removal
expressions directly to sed. This preserves unrelated netplay and shader
keys and removes the temporary program. A failed edit stops generation.
Retain the cache, the distinct exceptional launch path and upstream
platform policy. See [settings comparisons](../a53/README.md#retroarch-settings).

Automatic buttons belong to the attached pad. The independent generator
passes only the automatic/manual choice. Direct sessions use that same
preference in memory. On connection, apply the selected profile's
modifier or Select, shoulders, Start, X, Y and triggers before per-game
overrides. Do not turn the Select index into the binding hold duration.
A missing modifier, incomplete shoulders or a collision disables automatic
Save and Load. Clear conflicting device actions too. A global `nul`
alone selects the old profile default. Manual controls remain on disk.
The stock generator still writes button numbers, so the script keys that
cache on the input records and effective profile, including absence.
A change during stock generation stops the launch.

Gambatte used to test a literal filename and truncate the actual options
file. Preserve existing options, only replace selected palette fields on
explicit configuration and publish via a sibling file. The packs guest
checks manual binding preservation, first occurrence, per-title precedence
and unrelated options. The native guest checks real fixed-slot contents
across an automatic shoulder swap with a virtual pad. See tools/a53/README.md for
the isolated miss and hit comparisons. No installed default changes.

The original client test archive only needs RGUI and the built-in pad.
SYSTEM needs alternate menus, hotplug profiles and display overlays.
assets.sh checks the C reference path and content inventories
after applying board mappings. A change to any of the 517 profiles requires
rechecking the best match. The only H700 name and ID match scores 50.
No other shipped profile ties it or has a more specific physical match.

After [fetching the seed sources](../../docs/STORAGE.md), compare the
fixed shell mapping with the same locked distribution archive using
`python3 kernel/rocknix/tests/test-fixed-controller-profile.py --sources "$BIRD_SOURCE_DIR"`.
This checks the upstream XML independently. It does not replace testing
the installed XML, user remaps or the physical controller.

Both ABIs compile the pinned H700 profile against RetroArch's own bind
declarations via h700-pad.py. The udev driver must identify H700 Gamepad
484b:14df on rocknix-singleadc-joypad/input0. Require the standard overlay
and a readable empty user directory on every connect. Any other case keeps
upstream scoring. Keep the shipped file for manual, accessory and shell
hotkey consumers. The callback resets previous bindings before applying
defaults and reloading user remaps. See the [one-file control and compiled
comparison](../a53/README.md#compiled-controller-bindings).

The service fixture carries SYSTEM inside initramfs. For the 1 GiB
guest use ramfs for that transport. With the original archive still
reserved, the default tmpfs truncated the 356,413,440-byte image
during unpack. The kernel reported an invalid SquashFS index at mount.
This is independent of card boot, where the image stays on storage.

The original fallback used a separate save wrapper because the installed
root was immutable. In the private image wrapper.py inserts the direct
runner's save policy into the pinned runemu script at build time. Preserve
legacy destinations without a marker and reject unknown profiles. Pass
shader and netplay choices as arguments. Only inspect option tokens after
the ROM path. Give the generator a session-local netplay mode instead of
editing system.cfg on each fallback. An empty session masks stale bare
netplay.mode entries. Retain higher-priority title, platform and system
settings, global fallback, and normal standalone generator behavior.
Keep the direct cache format.
The guide path remains available. The reader executable still needs
integration. Do not delete adjacent NVRAM or switch a fan, another CPU
cluster or a second panel. The guest captures argv with a stand-in
frontend. This checks routing and preservation, including a synthetic
Atomiswave dispatch, without testing that platform's gameplay.

The upstream profile's process-wide EXIT trap could turn a failed launch
into success. Lock the configuration directory within one edit subprocess,
publish one sibling rename and leave the caller's cleanup intact. The
guest races two writers and interrupts one before publication. Other
writers must share the lock. This cannot prove durability across power
loss or compatibility with arbitrary external config editors.

On C/C closed CPU0 480 MHz, isolate the wrapper's mode-selection block
from the preceding image and this one. Use the same source Bash, functions,
per-invocation chroot, RAM seed and all four ABBA/BAAB blocks. Eight runs
per condition in ms, median [range]. Absent 49.17 [48.73–50.01] → 29.24
[29.01–30.66], stale client 95.61 [94.29–164.63] → 30.02 [28.97–30.64],
host 106.39 [105.93–107.46] → 30.72 [30.49–31.16], client 106.56
[105.52–106.80] → 30.67 [30.19–30.97], spectator 106.65 [105.79–107.54]
→ 30.58 [29.99–31.01]. Keep the slow stale edit. All candidate files kept
their bytes and inode. The packs guest checks both setting readers,
host and client argv, masking stale mode and a ROM named with --host.
This excludes generator time from the device comparison. No multiplayer
connection, spectator experience or ordinary direct startup gain established.

### Fullscreen media

The inherited player used fbwidth and fbheight to provide a landscape
geometry hint. Both started fbset and awk. The runner already selected
the display owner. Pass that choice to the player. bird-kiosk configures
fullscreen toplevels from its active output, so omit the hint for kiosk
only. Keep Sway and one-argument launches unchanged. The guest checks
real MPV wlshm playback at 1280×720 on a headless output using generated
Y4M, Lua playback-restart and no framebuffer or geometry flag.

On C/C, original installed wrapper vs this one with the kiosk argument,
CPU0 480 MHz, blank 4, private mount namespace, RAM /tmp. Source the real
/etc/profile, substitute a log for set_kill and stand-ins for controls and
MPV. Check every argument, status and cleanup. Exclude one warm-up pair.
Three ABBA BAAB blocks, 12 each. Wrapper through exit took 167.325
[166.477–169.974] → 123.987 [121.239–125.337] ms. First audio, first
video, seek and return remain separate measurements. Check physical panel,
rotation, HDMI and video overlays before promotion.

### On-demand networking and USB

The reference mounts /var as tmpfs. OpenSSH needs its empty privilege
separation directory after that mount. Keep the board tmpfiles rules
and the IWD policy that assigns DHCP and IP configuration exclusively to
NetworkManager. Preserve the early storage hook's 2 s IWD stop limit.
IWD 3.0 schedules a 1 s shutdown callback, so a 1 s service deadline
races it. The guest that bypassed mount-storage reproduced this timeout.

Use the signed wireless-regdb 2026.09.03 and license from the pinned
SDK recipe. The H700 kernel still requires its own trusted signature.
The boot and restored-update guests use no external network. Check
a keyless start and a throwaway owner key, USB DHCP service and SSH over
a private veth pair, degraded Wi-Fi without a radio, teardown with an
unbound SDIO fixture and SFTP afterward. An unmanaged gadget must stay
outside NetworkManager. Require no failed units. This tests neither a USB
controller nor radio association, country selection, DHCP on a physical
link, DNS, time synchronization or actual file durability on the card.

The private image keeps BlueZ state at /storage/.cache/bluetooth via a
service-local bind. [bird-bluetooth](../../docs/BLUETOOTH.md) switches it and
pairs devices, and nothing else stays resident. The handoff guest verifies the
bind, the switch and a clean stop without an adapter. Never automatically
unpack an older backup over live bonds. Check accessory pairing, reconnect and
transitions on hardware before promotion.

The SDK already builds SBC, FastStream and Opus plugins. The 64-bit
apps step adds the reference AAC, LDAC and aptX choices to the server
using the same pinned PipeWire source. Both client ABIs share it. Keep
codec headers out of the general sysroot and FFmpeg. Preserve notices
in /work/apps/licenses. Distribution and license review remain open.
The [offline probe](../a53/README.md#bluetooth-encoder-control) checks
the stripped plugins and the guest loads them from the final image.
This does not prove codec negotiation on a real Bluetooth link.
