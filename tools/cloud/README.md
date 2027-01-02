# Cloud VM

Run host tests, rootless builds and QEMU guests on a cloud Linux VM. A VM
has no path to the handhelds or the Mac. Results come back as commits on
`main`. Nothing built on a VM is installed or release provenance until it
passes the same checks and device trials as a Mac build.

## Bootstrap

```sh
git clone https://github.com/danielbuva/birdOS && cd birdOS
tools/cloud/bootstrap.sh setup     # what it can install, then doctor
tools/cloud/bootstrap.sh doctor    # what this VM can and cannot run, and why
```

With root on Debian or Ubuntu, setup installs clang, lld, the ASan runtime,
SquashFS, e2fsprogs, dosfstools, cpio, zstd, lz4, QEMU (system and user)
and Docker, starts `dockerd` and registers qemu-user for arm64 and armhf
containers. Without root it skips package-manager and Docker setup, installs the pinned
Python modules and Chromium under the user, and still attempts to place the
pinned U-Boot source and ROCKNIX test inputs. These can involve large downloads;
setup is not an offline or read-only check. For rootless compiler and QEMU
experiments, see the [verified toolchain](rootless-toolkit/README.md), which is
not a substitute for the canonical Buildroot builder.

Doctor checks every host in the source locks, plus Buildroot's mirror, the
builder image's Ubuntu snapshot, Docker Hub and Playwright's browser CDN.

| Missing | What it blocks |
| --- | --- |
| Docker daemon and arm64/armhf containers | The canonical Buildroot SDKs, applications, cores, SYSTEM and STORAGE build stages, including their container-based fetch steps. So `boot-test`, update guests and `trial.sh compose` too. The offline `build.sh check` of an already populated source cache and the selection-plan helpers do not require Docker. |
| Source hosts | Fetching. Later stages run offline |
| qemu-system-aarch64 | Guest boots of a kernel and early archive |
| Test inputs, U-Boot source | 12 host tests that used to need the Mac's `kernel/work` |

On x86-64, arm64 builder containers run under qemu-user, several times
slower (not measured).

## Rootless lanes

These work without Docker, given a cross toolchain such as Debian's
`gcc-aarch64-linux-gnu` unpacked under `$HOME`:

- `./run-host-tests.sh`, with explicit skips for missing test inputs, tools or facilities. A rootless run alone is not full coverage.
- Linux 7.0.11 from `tools/system/boot.sources` with the tier-one config,
  for kernel configuration and size experiments.
- The early archive (musl, BusyBox, `fsck.fat`), TF-A and U-Boot, from the
  same locks.
- QEMU guests of that kernel and early archive, including `bird-init`.
- Two-build byte comparisons of those outputs.

A rootless build uses another compiler than the pinned Buildroot SDK. Its
bytes and sizes are evidence about the recipe, not the canonical output.
Say so wherever a result is recorded.

## Does a core start a game

[core-try.py](core-try.py) loads one libretro core built on the PC with one file and saves a picture. On
2026-12-24 it showed ScummVM, EasyRPG, Atari ST (EmuTOS), Atari 8-bit, Quake, ZX81, Uzebox, Arduboy,
CHIP-8, WASM-4 and Doom drawing. Not shown drawing: X68000, Odyssey 2 and Channel F (no free BIOS), Cave
Story, SuperGrafx, Sega Pico and Mega Duck (no free test content fetched), Vircon32 (needs the GPU).
LibreQuake's `full` release does not start in our Quake core as it ships.

## Recipe source-preparation audit

From a Linux host with GNU tar/patch, rsync, host C/C++ compilers, Python
and the already acquired source cache:

```sh
python3 -B tools/cloud/check-recipe.py --inputs kernel/work/composition
# Optional: --scope kernel|console|apps|cores|all; --kernel-profile default|panel-rates|panel-light
# For apps: --app-component frontend|mpv|all
# For cores: --core gambatte --core nestopia (default: all locked roots)
```

The preparation functions stay inline in the production recipes; the
audit's shell invocation returns from sourcing them before production
setup, then calls only the named preparation functions. The kernel
uses its explicit preparation-only branch. There is no new external
shell helper outside the existing recipe identity.

The kernel audit verifies `boot/linux.tar.xz` and `patches.tgz`; the
console audit needs only `patches.tgz`. Both check the existing source
locks before creating their writable tree. It does not
download, change the cache or use the installed system. The production
`kernel.sh` source-preparation path is the one executed: vendor patch
order and substitutions, post-vendor hashes, local strict patches,
driver checks, DTS and firmware inputs, source transformations and both
opt-in panel patch branches (separate trees). Each patch is named in the
output before execution; the original patch exit and hunk diagnostics
fail the audit. The production no-argument build and its default panel
choices are unchanged. One temporary tree is removed before starting
the next profile.

The console script audit extracts only the source inputs for
`001-functions`, `setsettings.sh` and `runemu.sh`, installs them with
the production modes, and invokes the same production source hash
checks, normalization, patches, wrapper-generation checks and syntax
checks. It does not execute the generated scripts or simulate the
compiled DTB: the actual build retains that check in its grouped
manifest. The audit is independent of the staging SYSTEM.

The application audit uses `source.tgz` and `patches.tgz` for frontend
preparation, and `mpv.tgz` for MPV. It invokes the source preparation
shared with the production recipe: extract inputs, apply vendor patches
with the existing 0004 context normalization, apply the ordered local
frontend series, copy headers, and generate the H700 table; or apply
the MPV patch, copy headers and normalize the Lua includes. Git's
discovery ceiling is the disposable work tree, so a cache under the
repository cannot accidentally change how `git apply` interprets paths.
The audit does not extract the large asset archive. The actual build
retains that installation, the SDK adapter check, the session/rewind
checks and the configure, compile and link steps in their previous order.

The core audit verifies `patches.tgz` and every selected root and
submodule lock before any core scratch tree. With no selection it uses
all root rows in the order of `cores.lock`. Vendor patches are extracted
once, and source trees are built one at a time using the same lock
slot order, generic/aarch64 vendor patch globs, option normalization,
host core-options generator/check, local patch series and pre-build
source edits as the production core recipe. The generator uses only
the checked-in host code and the pinned bundled headers; no core
build is started. The metadata and libretro probe inputs
(`info.tgz`, `source.tgz`), SDK compiler flags, configure/compile and
target checks remain in the full build, not this patch audit.

These slices stop before kernel Kconfig/compilation, the rest of
console assembly and application/core target compilation. The host
tests `test-check-recipe.py`, `test-check-recipe-console.py`,
`test-check-recipe-apps.py` and `test-check-recipe-cores.py` use tiny
trusted patch/selection fixtures, changed context and incorrect cache
identities, without source downloads. Each requested scope validates
its complete required cache before staging that scope; the combined
scope also verifies the union of all requested inputs before staging
any tree.

Verified host source-preparation replay (2026-12-22, candidate base
`8dc13a7`): kernel default and both individual panel variants,
console, MPV, frontend, and four locked cores (Gearsystem,
Yabasanshiro, Snes9x, Beetle PCE Fast) all passed twice from the
same exact pinned cache. Wall time 54s then 49s; temporary trees
removed. Expanded replay from 47/53 verified core archive records
covered 31/35 complete core owners plus all six other source-prep
scopes twice (56s then 59s, zero failures). A default all-scope run
failed before staging on six unavailable input archives (three
PicoDrive slots and PUAE, Stella and VICE). This is not a full
35-core replay or a target build. Candidate complete Linux host
suite: 139 passed, 0 failed, 15 explicit skips in 515s. No SDK or
target build inferred.

## ARM64 supervisor guest

With an AArch64 `Image` built with the QEMU `virt` PL011 console,
the extracted source-built early root, and an AArch64 glibc directory
containing `libc.so.6` and `ld-linux-aarch64.so.1`:

```sh
bash tools/cloud/check-bird-init-guest.sh IMAGE EARLY_ROOT GLIBC_LIBDIR
```

The script defaults to `aarch64-linux-gnu-gcc` and
`qemu-system-aarch64`; `CC`, `BIRD_GUEST_SYSROOT`, and
`QEMU_AARCH64` select other installed tools or sysroots. Use the same
guest root and invocation for an untrimmed kernel and any trim
candidates. The test creates its own initramfs, uses no virtual disks
or networking, and releases its temporary files on exit. The
[supervisor guest notes](../../docs/CLOUD_SUPERVISOR_GUEST.md) describe
the fixture and what it does not verify.

To include the native `bird-scope` client in the same check, set
`BIRD_GUEST_SCOPE_BINARY` to the AArch64 `bird-scope` build and
`BIRD_GUEST_SCOPE_LIBDIR` to the matching Debian AArch64 directory with
`libsystemd.so.0` and `libcap.so.2`. The supplied glibc directory must
also have `libm.so.6`. The client and those libraries are copied only
into the disposable guest.

## Charger start guest

Starts and power offs around the [charger start](../../docs/CHARGER_START.md), with its switch off and on, in about
a minute. The kernel needs PL011, PCI SDHCI, FAT, inotify and cgroups built in: an `allnoconfig` with those, built
from the pinned version in a few minutes, is enough.

```sh
python3 tools/cloud/check-charger-start-guest.py IMAGE AARCH64_STATIC_BUSYBOX
```

## Page-table guest

`check-va39-guest.sh IMAGE48 IMAGE39` boots two kernels that differ only in
[bird-va39.config](../../kernel/rocknix/trim/bird-va39.config), both with the PL011
console. It maps memory the way each emulator does, compares page-table memory and
times fork, exec and page faults, in under a minute. A third argument adds a folder
of programs. [Results](../../docs/KERNEL_SPECIALIZATION.md#three-level-page-tables).

## ARM64 growable-card guest

`check-grow-guest.py` runs the layout-A growable image assembler, the
production AArch64 `bird-grow` and the existing early card-mode grow
entrypoint, with a disposable SD card in QEMU. The image contains fixture
data and a placeholder prefix, not a bootable hardware release. Use the
pinned Linux version and a guest-only config (no production kernel change).
For an isolated filesystem/kernel experiment, verify the Linux archive
against `tools/system/boot.sources`, unpack it, apply
`kernel/rocknix/trim/exfat-dir-plug.patch`, then in the kernel source tree:

```sh
make ARCH=arm64 LLVM=1 KCONFIG_ALLCONFIG=/absolute/birdOS/tools/cloud/grow-guest.config allnoconfig
make -j6 ARCH=arm64 LLVM=1 Image
```

With an AArch64 static BusyBox and the host tools listed above, run from
birdOS (the kernel and BusyBox paths are inputs, not production artifacts):

```sh
python3 tools/cloud/check-grow-guest.py /path/to/Image /path/to/busybox
```

For a bounded partial replay use `--sizes 8 256 --max-cuts 2`. The
full default uses six card sizes (8 through 256 GiB) and every before/after
`pwrite` boundary. A scratch-only traced binary stops at the selected
boundary; QEMU is killed on the serial marker and the next guest runs the
unmodified card-mode grow helper. The runner checks the resized partition,
all staged file digests and an independent `fsck.exfat -n`.
Card and check images are sparse regular files, always deleted by the
temporary-directory owner. Choose `--work-parent` on a local sparse
filesystem; use `QEMU_DATA` for an unpacked distro QEMU resource directory.

These are process/kernel write-boundary cuts, not an SD controller cache
model, physical torn-sector test, complete production kernel boot or
measurement of handheld latency. The direct kernel boot does not execute
a loader or change any real card.

**Verified guest, 2026-12-22:** locked Linux 7.0.11 archive SHA-256
`e56c8356dda01136a6041c6ef832bd0ec99bd2d35dff97832aa5ec10ed014304`,
with the birdOS exFAT directory plug patch and this guest-only config.
Clang 19.1.7, QEMU 10.0.13 TCG, AArch64 Debian BusyBox 1.37.0,
exfatprogs 1.2.9. Resolved config SHA-256
`9aef02cb881cf8b6feb131bd44903d953ce0f6120e5cc0b9fbd4285f5e293b08`;
6,344,712-byte Image SHA-256
`c6794469e85958ec2e3b2984ee5da4598aa3efbed1ab1f45e3b354892ec0add4`.
The same layout-A fixture had seven files and 66 directories.

| Virtual card (GiB) | Successful before/after write cuts |
| --- | ---: |
| 8 | 10/10 |
| 16 | 10/10 |
| 32 | 10/10 |
| 64 | 10/10 |
| 128 | 10/10 |
| 256 | 12/12 |

All 62 interrupted first starts recovered on the next guest boot; all
136 guest starts (normal, traced and cut/recovery) used the actual SD
block device; each complete recovery had the resized partition, the
seven matching file digests and clean exFAT. The production card-mode
entrypoint removed the one-shot tool after successful recovery. This
checks kernel-managed partition resizing and real filesystem reads,
separately from host torn-write simulation. Full production kernel and
physical-card power loss remain outside this evidence.

## Pinned test inputs

Some host tests read two trees that used to exist only on the Mac:
`kernel/work/rocknix-system-exact-20260701` (files from the stock
SYSTEM) and `kernel/work/rocknix-official-initramfs-20260701`.
[test-inputs.manifest](test-inputs.manifest) lists every path, SHA-256,
executable bit and link. Its own SHA-256 is the digest `bootstrap.sh` pins.

Bootstrap places the trees from `$BIRD_TEST_INPUTS` (a tar of both) or a
release asset `cloud-test-inputs-20260701.tar.xz`. Without either, it verifies
and unpacks the pinned official DDR4 image without root (about 1.2 GB to
download, 5 GiB free recommended). It keeps only the manifest inputs and
removes the download and extraction scratch.

If you already unpacked SYSTEM and the initramfs, run:

```sh
python3 tools/cloud/test_inputs.py assemble SYSTEM_ROOT INITRAMFS_ROOT
```

It refuses any file that differs. The U-Boot archive comes from its locked
codeload URL into the path the tests expect.

**Host, Dec 20, 2026:** the official DDR4 image rebuilt both exact
manifest trees on rootless Linux (no compiler involved). Twenty-six
SYSTEM files are library aliases whose contents come from the matching
versioned files in the same squashfs. No extra source files were needed.

With both in place, an x86-64 cloud container passed 85 of 89 host tests
(2026-12-20). Not covered there: the two Chromium suites (its network
refused the browser download; CI runs them) and the macOS-only `lockf`
section of `test-bird-usb-host.sh`. `test-powerstate.sh` fails on Linux on
untouched `main`.

## App store guests

`check-apps-guest.py IMAGE ROOT` adds, opens, updates and removes a small app on an emulated card, with lost
connections, a hanging server, a full card and 22 cuts of the power. `run-apps-guest.py IMAGE ROOT SYSTEM PACKAGES
KEY.pub OUT` does it with what `tools/apps/release.sh` built: each app has a machine of its own, is added in the
store, opened from there, used with buttons, and leaves pictures. Neither says anything about speed, sound, the
graphics chip or a real network. The unknown pad and Wi-Fi chip are stand-ins.

IMAGE is Linux with `grow-guest.config` and `apps-guest.config` together and `kernel/rocknix/trim/exfat-dir-plug.patch`,
`make ARCH=arm64 LLVM=1`. ROOT and SYSTEM are arm64 packages of Ubuntu 24.04 unpacked over each other with
`apt-get --download-only` and `dpkg-deb -x`. ROOT: bash, busybox-static, coreutils, curl, libsystemd-dev. SYSTEM: xvfb,
libsdl2-2.0-0, python3-minimal, libpython3-stdlib, libdrm2, libpulse0, xkb-data, x11-xkb-utils, libstdc++6, mpv.

`check-after-game-guest.py IMAGE ROOT` plays from game to game on the same machine and checks what installed apps do
after a game: only those that are set up, not before their turn, nothing left before the next game, and work that a
switch-off cut short made up for once. `--times N` compares switch-offs with and without them.

`check-store-writes.py IMAGE BUSYBOX` (those of [Update writes](#update-writes), ten seconds) cuts the power after every
write of an update and a removal, and fails if a name is ever on the card while its blocks are marked free. Run it when
`bird-store.h` creates, renames or deletes differently.

## Rescue guest

[check-rescue-guest.py](check-rescue-guest.py) runs the shipped `bird-rescue`
on an emulated SD card with real FAT32 and exFAT, including power cuts. It
needs no root. Its header lists the inputs. An Ubuntu arm64 kernel works with
its `nls_iso8859-1`, `nls_utf8`, `exfat`, `cqhci`, `sdhci` and `sdhci-pci`
modules, decompressed and passed in that order. It takes about two minutes on
four cores.

## Update writes

[check-update-writes.py](check-update-writes.py) loses power after every single card write of
an install, a go back, a keep and a repair, the same with an added
[theme](../../docs/FRONTENDS.md#choosing-one-and-keeping-it) chosen, and choosing, changing, renewing and leaving one, and deleting and adding an [optional part](../../docs/CHOICES.md#delete-or-add-one-part-on-the-handheld) (`part-delete`, `part-delete-last`, `part-add`, `part-install`), and an update that moves the emulators into SYSTEM or out of it (`part-into-system`, `part-out-of-system`), and an update whose file brings a look and a language (`along-install`). It checks what the loader, the check at start and
the next update make of each card
([results](../../docs/ONE_BUILD_UPDATE.md#power-cuts-between-two-writes)). Run it for every change
to how the updater or the rescue tool writes. With `--start` it also starts Linux from the worst
cards through our own U-Boot proper, or with `--bird-boot DIRECTORY` through [bird-boot](../../kernel/bird-boot/README.md)
in front of it. About 25 minutes on four cores with it, 10 without:

```sh
python3 -B tools/cloud/check-update-writes.py \
    --start QEMU UBOOT_DIRECTORY BOARD_IMAGE RG35XX_SP_DTB dosfstools-4.2.tar.gz -- \
    IMAGE PYTHON_ROOT BUSYBOX
```

[check-system-place.py](check-system-place.py) `IMAGE PYTHON_ROOT BUSYBOX [ROUNDS]` installs on
exFAT cards full of holes and counts the pieces SYSTEM ends up in: with a save written meanwhile,
with little room, with no hole that fits, and after power cuts.

IMAGE is Linux 7.0.11 from allnoconfig with [grow-guest.config](grow-guest.config) and
[update-guest.config](update-guest.config), everything built in. It also serves the two guests
above. BOARD_IMAGE adds [board-guest.config](board-guest.config). QEMU and UBOOT_DIRECTORY are
those of the [boot order guest](#boot-order-guest). `--only NAME` checks some of the runs,
`--keep DIR` leaves the cards and logs. `--shuffle` is another check: the guest gets a card with a
write cache, and the host builds the cards with one or two writes since the last flush missing, or
one there too early. It takes hours for all cases, so name them with `--only`. `--pack new` (or `old`, `both`) makes
[bird/ one file](../../docs/BIRD_PACK.md#power-cuts-while-it-is-mounted), mounted while the updater works. `--since COMMIT` gives the old
build the updater and rescue tool of COMMIT, and adds what it does by itself.

The `try-` cases have a loader that gives a new build one try and an updater that knows it
([LOADER_SAFETY](../../docs/LOADER_SAFETY.md)). The clock chip's word is a file there.
[check-trial-guest.py](check-trial-guest.py) looks at the other half: when does the new build count as
running? The emulated board has the real watchdog, word and card, and bird-init, supervisor.sh and the updater are
the real ones:

```sh
python3 -B tools/cloud/check-trial-guest.py QEMU TRIAL_IMAGE RG35XX_SP_DTB SHELL_ROOT IMAGE PYTHON_ROOT BUSYBOX
```

TRIAL_IMAGE is BOARD_IMAGE with [trial-watchdog.patch](../system/trial-watchdog.patch), WATCHDOG, SUNXI_WATCHDOG,
WATCHDOG_OPEN_TIMEOUT=90, DEVMEM, CGROUPS, MEMCG, FHANDLE and MULTIUSER.

With **real signed builds** it is one command, on the Mac too. It needs Docker and nothing else:

```sh
tools/cloud/update-writes-docker.sh PUBLIC_KEYS NEW_BUNDLE [OLD_BUNDLE]
```

NEW_BUNDLE is installed beside OLD_BUNDLE with its own updater, played on, taken back, installed
again, kept and repaired with its own rescue tool. The bundles are mounted read-only and every
card is emulated. The last line of a pass is `PASS`, and no line begins with `FAIL`. A build up
to 15 fails: its updater and its rescue tool have the
[old faults](../../docs/ONE_BUILD_UPDATE.md#power-cuts-between-two-writes).

## First press

[check-hang-guard.py](check-hang-guard.py) hangs a core on purpose in 22 ways and looks whether the handheld restarts when it
should and only then ([HANG_GUARD](../../docs/HANG_GUARD.md)).

[check-card-pulled.py](check-card-pulled.py) starts a finished build on the same handheld, chooses Quit > Shutdown and takes
the card away meanwhile: it has to end in off ([why](../../docs/POWER_OFF.md#a-card-pulled-after-the-dark)).

[check-first-press.py](check-first-press.py) starts a finished build on the emulated handheld and opens Recent and presses A
as soon as the card's files are there, for the early first game (B42 in the handheld checks).
It goes through the build's own Linux, early archive, release folder, SYSTEM and supervisor to the menu, the game and
back: without the early game, with it, with a power cut in it, and with a press before the files are there. On the
Mac it is one command with Docker, after the build is signed:

```sh
tools/cloud/first-press-docker.sh BUILD STORAGE
```

BUILD is the signed folder, STORAGE the Docker volume it was built in. The build's files are only read:
[early-press.c](../bench/early-press.c) and the check's other files go behind the early archive in the emulator's
memory. [The observer](press-begin.c) starts beside the real `/init`, binds its stand-ins when SYSTEM
appears and follows `/run` into the new root. It works with either continuation. The first menu request
comes from the early launcher's log. A supervisor log printed earlier can describe the second game.
The `tester` case sends the first key as soon as the menu publishes its frame. It opens
Input Tester from the standard Settings layout, waits for its connection and opening guard,
holds B and checks the return to an interactive menu. This uses the real application.
Run it on its own with `ONLY=tester`. Every case prints a line `PASS` or `FAIL`, and the last line is the result. The board has no GPU, so a small
stand-in takes RetroArch's place and counts how often its game was played. Its clock counts instructions of all
four cores, so times show the order and not the handheld's speed. About ten minutes on a cloud machine with four
cores, half of them for filling the card once. The five cases passed there on 2026-12-24 with build 18's Linux
and SYSTEM and main's programs, with `bird/` as a folder and packed, also inside a container. A missing switch
file and a save that is not written each gave `FAIL`. Passed again on 2026-12-25 with PSP as a part and Recent opened from Home,
since the Menu button opens the quick panel after build 20. No run on a Mac or with build 20 yet.

[check-emulator-ahead.py](check-emulator-ahead.py) uses the same board and card for an
[emulator read ahead](../../docs/APPS_READY_PATH.md#an-emulator-before-its-game-is-chosen), with a build that has PSP as a part. The arguments are the same. Passed on
2026-12-25 with build 18's Linux and SYSTEM, main's programs and PPSSPP moved into a part.

## A build through one loader file

[check-loader-build.py](check-loader-build.py) starts a finished build from an emulated card through exactly the loader
files it is given, before a build or a loader goes onto a handheld. bird-boot is taken out of the file itself, and
everything after it comes from the card: the build's Linux, early archive, SYSTEM and supervisor, up to ready
applications. Nothing is added, so no button is pressed. Not in it: the boot ROM, the first stage, BL31. On the Mac,
with the inputs of [the first press](#first-press):

```sh
tools/cloud/loader-build-docker.sh BUILD STORAGE LOADER...
```

Each line says whether bird-boot or U-Boot started Linux. A loader in two parts needs `START=FILE` for a build that brings no `START` of its
own; without it the check wants U-Boot. A loader with a second copy is started from each copy.

## Parts guest

[check-parts-guest.py](check-parts-guest.py) starts a signed build whose big emulators are parts
([CHOICES](../../docs/CHOICES.md)) on the same emulated card, up to the menu, and plays, deletes and loses parts.
`release.sh` runs it on the files it has signed, before they count as a build. By hand it is one command with Docker:

```sh
tools/cloud/parts-guest-docker.sh BUILD STORAGE [PROBE]
```

Four starts of one card, each a line `PASS` or `FAIL`: `menu`; `all` (PSP played last: only its part is attached, no
service failed, PPSSPP finds its libraries, a Game Boy and an arcade game run, then PSP is deleted and says so);
`gone` (the next start without PSP); `lost` (a part's file is missing). PROBE is `check-ppsspp` of
`system-multilib-test`. No core and no PSP game runs, since the board has no GPU and RetroArch's program is a stand-in.
Passed on 2026-12-25 in the cloud, without the container and without PROBE, with `ef074e63` merged with `main`, build 20's emulators and
its Linux. With a damaged PSP part it gave `FAIL`. No run in Docker or on a Mac yet.

## Play trace guest

[check-play-trace-guest.sh](check-play-trace-guest.sh) runs
[play-trace](../a53/README.md#play-trace-isolated-lab-only) on four emulated A53
cores against a load with known answers: a spinning thread, a 200 Hz one, a pair
that wake each other, and pictures with every tenth held too long. It needs an
AArch64 `Image` with `PERF_EVENTS`, `ARM_PMUV3`, `DRM_VKMS`, PL011 and devtmpfs
built in, and takes about 40 s:

```sh
bash tools/cloud/check-play-trace-guest.sh IMAGE
```

QEMU counts cycles while a core sleeps, so its counters and costs mean nothing.

## Idle cores guest

[check-cpu-idle-guest.sh](check-cpu-idle-guest.sh) checks who uses the
[idle power-down state](../../docs/IDLE_POWER.md#idle-cores-that-power-down) and
counts what a sleep and a wake cost. It needs the default kernel with
[h700-cpu-idle.patch](../system/h700-cpu-idle.patch) and
`SERIAL_AMBA_PL011_CONSOLE`, `dtc` and `fdtoverlay`, and takes a few seconds:

```sh
bash tools/cloud/check-cpu-idle-guest.sh IMAGE
```

No core loses power there, so it says nothing about energy or time.

## Kernel bug checkers

[debug-kernel](debug-kernel/README.md) builds the release's kernel with KASAN and lockdep, or with KCSAN,
and drives its drivers on the emulated board. Run it for a change to a kernel patch or the gamepad driver.

## TV guest

[h700-tv.patch](h700-tv.patch), on top of the board patch below, adds the HDMI port, a TV and the
sound hub to that board. [check-tv.py](check-tv.py) plugs the TV in and out while a program draws
on the panel, and compares what two kernels tell the display when no module is loaded:

```sh
python3 tools/cloud/check-tv.py QEMU DTB IMAGE MODULE_TREE OLD_IMAGE
```

About three minutes. DTB is the ordinary panel tree, IMAGE has `tv_out=1` ([HDMI](../../docs/HDMI.md)).

## Boot order guest

[h700-qemu.patch](h700-qemu.patch) adds an RG34XX-SP board to QEMU 8.2.2. It
has the registers the kernel touches before `/init`, a power chip on a bus
that takes as long as its clock says, and a TF1 card. The unchanged kernel
logs the same probe sequence there as C did before the change
(`kernel/boot-logs/dmesg-C.txt` at 6526175).
Build that QEMU, then compare a kernel with its replacement:

```sh
python3 tools/cloud/check-boot-order.py QEMU DTB OLD_IMAGE NEW_IMAGE
python3 tools/cloud/check-overlay-upper.py QEMU IMAGE DTB   # a kernel with known_upper=1
python3 tools/cloud/check-random-ready.py QEMU IMAGE DTB    # a kernel with trng=1
python3 tools/cloud/check-card-refuses.py QEMU IMAGE DTB    # a kernel with write_errors=1
python3 tools/cloud/check-card-1v8.py QEMU IMAGE DTB        # a kernel with card_1v8=1, and QEMU with the patch below
python3 tools/cloud/check-exfat-links.py QEMU IMAGE DTB     # a kernel with folder_links=1
python3 tools/cloud/check-exfat-map.py QEMU IMAGE DTB       # a kernel with map_later=1
```

`H700_PMIC_TELLS=49:0b` starts the board with a message in the power chip, as after the Power button: `49` is a status
register in hex and `0b` its bits. `H700_LEFT=3001030=b8003601` leaves a register as a system before this start did, here the
graphics chip's clock at 660 MHz. An installed build begins like that and a start from memory doesn't.

It fails when a built-in device gets another number than
[dev-table.txt](../system/dev-table.txt) records, at any of three bus speeds.
Run it for every change to driver order, probing or the device tree. Its times
rank two kernels. They are not device latency.

For the quicker pieces of Linux's start (`start_code` in kernel.sh) a second script compares
memory, `/sys` and events. RECORDS_IMAGE is the new kernel's tree built once more with
[page-records-check.patch](page-records-check.patch), or
[early-records-check.patch](early-records-check.patch) if it has `early_records=1`, with [less-early-check.patch](less-early-check.patch)
over it if it has `less_early=1`, and checks every page record:

```sh
python3 tools/cloud/check-start-code.py QEMU DTB OLD_IMAGE NEW_IMAGE [RECORDS_IMAGE]
```

`python3 tools/cloud/check-tree-walk.py KERNEL_TREE TREE.dtb...` compares the unpacked device trees of `tree_once=1` on this computer, in three seconds.

For the memory card at 1.8 V ([CARD_1V8](../../docs/CARD_1V8.md)) the QEMU source takes
[h700-card-1v8.patch](h700-card-1v8.patch) after `h700-qemu.patch`. The variable `H700_1V8` turns it on and names the faults to
plant. The list stands at the top of `hw/sd/h700-1v8.c`. Without the variable the board is as before.

The board also has the panel, an NV3052C on its GPIO bus. For any change to the
panel driver, or to how a loader hands the panel over, build with
`panel_early=1` and run:

```sh
python3 tools/cloud/check-panel-wake.py QEMU IMAGE DTB REVISED_PANEL_DTB
```

It fails on a broken reset or wait, on different set-up commands between two
wakes, when the trial waits can't be set on a running system, when a panel the loader woke is touched before its first picture, and
when the screen does not come back after it was switched off.

The same board starts Linux from a card through **our own U-Boot proper**: its
real card driver, FAT, extlinux.conf, zstd, device tree and jump. Run
it for every change to proper:

```sh
tools/cloud/build-proper.sh UBOOT_TGZ DIRECTORY panel-wake
python3 tools/cloud/check-loader-start.py QEMU DIRECTORY IMAGE DTB REVISED_PANEL_DTB
```

Not in it: the boot ROM, the first stage, BL31, the pinned compiler's bytes.

[bird-boot](../../kernel/bird-boot/README.md) has the same check with more
ways to go wrong. The board's watchdog restarts it, and `H700_CARD_FAULT=SECTOR`
makes a read stop. The card keeps its state over a restart, as a real one does.
It takes about ten minutes, or three with `ONLY=REGEX` in four processes:

```sh
python3 tools/cloud/check-bird-boot.py QEMU DIRECTORY UBOOT_TGZ IMAGE DTB REVISED_PANEL_DTB
```

To compare what two loaders leave to Linux, `H700_STATE=FILE` writes every
register that is not zero at the hand-over and `H700_PMIC=1` prints each write to
the power chip.

`H700_CARD=onn` (or `kioxia`, `sdu1`) gives the board's card the waits measured on our three cards, and
`H700_CARD_BAD=stop@SECTOR` a fault. Both are off by default
([what is in it, how far off it is](../../docs/EMULATED_CARD.md)). After a change to the card in the patch:

```sh
python3 tools/cloud/check-card.py QEMU
```

### The boot card during the split start

Use the two-kernel setup of [check-bird-boot.py](check-bird-boot.py) with
[the extra QEMU patch](../../docs/EMULATED_CARD.md#the-switch-on-the-boot-slot).
Use the two **panel-only** DTBs produced by
[`make-hdmi-off-dtb.py`](../../kernel/rocknix/trim/make-hdmi-off-dtb.py).
The raw display tree can start HDMI probes before the intended card sample.
Generate the fallback archive with both `SPLIT_CARD=1` and
`WHOLE_SECOND=/path/to/second.cpio` in the test environment below.
The generator exits with `written`. Append that archive to the output of
`usr/gen_init_cpio usr/default_cpio_list` and link the whole Image with
`CONFIG_INITRAMFS_SOURCE` set to the combined file. An ordinary fixture
lacks the selector read required after a restart. Build a **test** split kernel
from the same source. After the usual patches apply [late-card-test.patch](late-card-test.patch)
in the Linux tree and pass both `CFLAGS_bird-late.o=-DBIRD_LATE_TEST` and
`CFLAGS_sunxi-mmc.o=-DBIRD_LATE_TEST` to make. In a scratch copy of the
repo append [late-card-cases.txt](late-card-cases.txt) to
`tools/kernel-split/handheld-cases.txt` before linking `timed` with
`order.py --middle=0`. The test's own mounts and serial output can otherwise
reach a block before the requested fault. Leave that list out of a regular build.

Keep the usual `SESSION`, `TWO_PARTS`, `HALVES`, `ZSTD_HALVES`, `MIDDLE`,
`START_FILE`, loader and pair settings. Point `SPLIT` at this link and
`WHOLE` at the matching whole Image. With those variables exported, run

```sh
IN_TWO=1 CARD18=150 SPLIT_CARD=1 python3 tools/cloud/check-bird-boot.py QEMU DIRECTORY UBOOT_TGZ IMAGE DTB REVISED_PANEL_DTB
```

For a quick regression try `ONLY='TF1 absent once$'`. The kernel
before `246a9ee79` could lose the disk. Leave out `ONLY` to try
each piece Linux must read, or select a few with e.g. `ONLY='TF1 .* block 24 piece '`.
The block numbers belong to the link. A test that misses its target fails.
When two pieces begin on the same sector, a waiting core can ask for
the second one first. Match both the sector and byte count. The trace
must show that command before each missing answer. Reject a plan
where both pieces have the same start and length. The controller
alone cannot tell them apart.
`ONLY='TF1 last retries '` combines three negative samples and six
unanswered reads at the first and last pieces in each order. The
same kernel must finish, without using the restart.

Use `ONLY='TF1 Linux'` for the emulated power transitions. With both
kernels present, the test driver must announce that the wake and final
notifiers are installed while code remains on the card. The guest then
requests a freeze or a shutdown. Fourteen timeouts on the last piece
must prevent the freeze, leave the disk readable and let Linux finish.
If the test never arms, the guest reports a failure without freezing
or powering off. These tests use the emulated board only.

The first line for TF1 counts the payload in 512-byte sectors. The
front file and the archive prefix each round up. Linux starts each
block at the containing sector, so a shared sector can be read again.
The whole loader's backup copy is excluded. This is a prediction for
a good start. The test checks every Linux transfer against it. It does
not count filesystem metadata, the loader, the whole kernel or the
test's later read of the selector.

To compare the ordinary links, drop both test flags and the added
list, then run `ONLY='TF1 good$'` with each regular `SPLIT`. Include
the files' byte sizes. Two links can cost the same sectors even when
they compress to different sizes. The tests named `timeout block`
also work without a kernel test hook. Those named `before PF6`,
`between PF6`, `after PF6` and `absent at block` need the test link.

For instruction counts on that same good start, build the optional
QEMU 8.2 plugin against the tree used for the emulated board.

```sh
cc -std=c11 -O2 -fPIC -shared -I"$QEMU_SOURCE/include/qemu" tools/cloud/count-card.c -o /tmp/count-card.so
IN_TWO=1 CARD18=150 SPLIT_CARD=1 ONLY='TF1 good$' SPLIT_COUNT=/tmp/count-card.so \
    python3 tools/cloud/check-bird-boot.py QEMU DIRECTORY UBOOT_TGZ IMAGE DTB REVISED_PANEL_DTB
```

Use the same compiler, guest, card profile and clock for both links.
The plugin counts each A64 instruction that begins execution, across
cores, in the named functions of `SPLIT/vmlinux`. Inspect the link for
inlining. A helper can move into its caller. The `guard` rows cover
the changed functions with GCC 14 and `other` includes their polling
and I/O helpers. A first instruction hit can include a loop back to
the top. Compare retries, calls and trips around each wait as well as
the totals. A change in how long the emulated card takes to answer
can add thousands of polls. These counts cover the test's own early
archive and its clear of the unfinished count. The counts give
neither elapsed time on the handheld nor the cost of a full boot.

[split_card.py](split_card.py) gets the addresses from that kernel and
the FAT image made for that start. Its reference is the actual packed
file, including unaligned block boundaries and the duplicate middle
part for U-Boot. Check the whole plan against the command log, the
actual order of the errors and the samples, and Linux's count of checked
blocks and read errors. A finished start must mount the volume read-only
and read the selector. When retries run out, check the reason, the
watchdog, the loader's count and the disk on the recovery start too.
`ONLY='TF1 exhausted after clearing the count$'` also tries the clear
again on another core as soon as the failed start has been counted.
It must get `EBUSY` with the count intact, even if the timer has time
to restore a lost count before the next start.

A separate case, `ONLY='TF1 close DATA before recovery$'`, needs
`mkfs.exfat` and the same test link. Use the matching test archive
when building the whole Image. This case gives the synthetic disk
a second partition, 64 MiB of fresh exFAT. It never opens a host
device. With a one-byte file open and unlinked, the small PID 1
calls `syncfs` and waits on a blocked SIGINT through signalfd.
The card withholds 16 replies at the last late piece. Require the
shutdown request, the last close, an ordinary unmount and the count
for the whole kernel in that order. The recovery kernel has to
read the selector. After the emulator exits, inspect both boot
regions and all allocations in place. A warning-free log alone
cannot pass this test. Keep the separate exhausted-background
case with no listener. It must still reach the whole kernel.

This guest uses a small /init. It tests the disk and the kernel. The
menu and the application contract need a separate start.

### User instructions before PID 1 takes over

[The init counter](count-init.c) measures
[the interval between the two init programs](../../docs/APPS_READY_PATH.md#from-the-first-init-to-the-final-one).
Build it on a little-endian Linux host with the same QEMU 8.2 headers
as the card counter. Give it the **uncompressed executable files**
from the guest, `/init` in the first archive and `/usr/lib/systemd/systemd`
in SYSTEM. The latter is `bird-init`. These must be fixed-address A64
executables. Do not give it a kernel, another link or the archive itself.

```sh
gcc -shared -fPIC -O2 -Wall -Wextra -Werror -I"$Q/include/qemu" tools/cloud/count-init.c -o /tmp/count-init.so
```

Use the same H700 guest with these extra options. Keep the serial
port on a file separate from the card trace. Set `H700_TF1_TRACE=1`
and capture standard error. Run one virtual machine per trace.

```sh
-accel tcg,thread=single -icount shift=2,sleep=off \
-plugin file=/tmp/count-init.so,init=/tmp/early/init,supervisor=/tmp/system/usr/lib/systemd/systemd
```

All cores share a single TCG thread. Count each execution below
the kernel mapping, beginning with the entry to `/init` and stopping
before the entry to `bird-init`. This covers **all** processes in
that interval. A child entering `/init` again increments `entries`
without restarting the count. `svc` includes attempts to invoke
system calls, including ones that fail.

Require one `INIT begin`, one `INIT end` and one `INIT checked`,
in that order. The last line gives the totals. An incomplete trace
has no result. The plugin matches entry addresses and instruction
sequences, including the second basic block of the supervisor on
the same core. This depends on the startup assembly. Recheck the
lengths if it changes. Count TF1 commands 17 and 18 between the
first two marks as reads, 24 and 25 as writes. The length is in
bytes. For a trial, separate the trial sectors from the ordinary
card. Check the menu, application file, late reads and timing rules
of the card independently. This counter cannot establish readiness.

## Audio guest

[audio_guest.py](audio_guest.py) boots PipeWire on an emulated Cortex-A53 with
a dummy sound card, without root or Docker. It compares the
[birdOS audio session](../../docs/AUDIO_SESSION.md) with WirePlumber. It needs
`qemu-system-aarch64`, an AArch64 GCC and about 1.5 GB in
`kernel/work/audio-guest`. Remove that directory afterward.
[pipewire_build.sh](pipewire_build.sh) builds a PipeWire version from source for
its `compare` mode and for `BIRD_PIPEWIRE=TREE audio_guest.py check`.

## Press to sound guest

[press_guest.py](press_guest.py) runs the pinned RetroArch and SDL in the audio
guest, presses a button and times the change at the card
([results](../../docs/AUDIO_SESSION.md#what-the-guest-shows)). It also needs `cmake`,
`make` and `pkg-config`. QEMU counts instructions as time there, so guests can
share a busy host. All cases take about 15 minutes on four cores; name some to run fewer.

## Bluetooth guest

[headset_guest.py](headset_guest.py) plays a tone to an emulated Bluetooth headset and checks
what arrives ([results](../../docs/AUDIO_SESSION.md#bluetooth-headsets)). It writes about 2 GB to
`kernel/work/headset-guest`; remove it afterward.

[bluetooth_guest.py](bluetooth_guest.py) pairs an emulated gamepad with
[bird-bluetooth](../../docs/BLUETOOTH.md) and BlueZ in the same kind of guest.
Allow a few minutes per guest boot. It writes to `kernel/work/bluetooth-guest`.
Remove that directory afterward. Run `python3 -B tools/cloud/bluetooth_guest.py le`
for the HID-over-GATT report-map cases. Both guest scripts use the Ubuntu
archive keyring; on a rootless host set `BIRD_GUEST_UBUNTU_KEYRING` to a
trusted, readable copy if it is not installed in `/usr/share/keyrings`.
APT signature verification remains enabled. No guest network device is needed.

## Frame path guest

[check-frame-path-guest.sh](check-frame-path-guest.sh) shows what becomes of a
program's pictures under a bird-kiosk: which GPU jobs the kiosk adds, and why a
buffer could not go to the panel. The results are in
[FRAME_PATH](../../docs/FRAME_PATH.md). `mesa-cost` in place of a game counts
the instructions one Mesa needs ([MESA](../../docs/MESA.md)). Its pieces are in
[frame-path](frame-path):

| File | What it is |
| --- | --- |
| `vkms-sun4i.patch` | Linux 7.0: a display with our planes' formats, linear and contiguous only, called sun4i-drm |
| `panfrost-stub.c` | A pretend Mali-G31 that takes jobs and draws nothing. Copy it into `drivers/gpu/drm/vkms` |
| `guest.config` | The kernel's defconfig |
| `game.c`, `mesa-cost.c` | The programs it runs |
| `kiosk-scanout.patch` | The proposed kiosk change. Not in the build |
| `mesa-builtins-26.3.3.patch` | Our start-up patch for a newer Mesa. Not in the build |

ROOT is an unpacked arm64 Ubuntu with wlroots 0.19, seatd, Xwayland, xkb-data,
SDL2, Mesa, MPV and busybox-static. Unpack another Mesa's packages under
`opt/m24` in it and set `MESA=/opt/m24` to use that one. The kiosk is
[build-bird-kiosk.sh](../../kernel/rocknix/build-bird-kiosk.sh)'s output. A run
takes about 10 s.

```sh
export INCLUDE=headers MESA=/opt/m24   # EGL, GLES2, KHR, SDL2 and gbm.h
bash tools/cloud/check-frame-path-guest.sh IMAGE ROOT KIOSK game 60
FILM=film.mkv bash tools/cloud/check-frame-path-guest.sh IMAGE ROOT KIOSK \
    mpv --vo=gpu --ao=null --hwdec=no --frames=60 /run/x/film
```

The pretend GPU's times mean nothing. Only the path and the counts do.

## Storage

Keep sources in one verified cache and builds in `kernel/work` or a
temporary directory. Remove extracted trees and build directories when a
result is recorded. Commit hashes and sizes, never binaries.

## exFAT replace check

`check-exfat-replace.py IMAGE` loses power while a save is replaced the way
[bird-save.h](../system/bird-save.h) does it, with that file's own code: a new file, `fsync`, rename over the old one, `fsync`
of the folder. IMAGE is the Linux of the [update checks](#update-writes) with the exFAT
driver under test. 24 folders hold a save behind 6 to 17 other files, half of them with a hole
before it, and each save is replaced twice. The host then builds every card with up to two writes
since the last flush missing. The save has to be there once, whole, old or new, on blocks marked
used. The worst cards go on in the guest with three more saves. About a minute. Result (guest, Linux
7.0.11, 2026-12-24; in brackets with every write in order, as cards without a write cache store them):

| Driver | Cards | No save of the name | Two of them | On blocks marked free | A new file on such blocks | Later saves, then an older one is read |
| --- | --- | --- | --- | --- | --- | --- |
| Builds up to 18 | 3,135 | 39 (8) | 38 (1) | 90 (2) | 102 (49) | 0 of 24 |
| One flush before the old name goes ([proposal](../save-model/README.md#power-cuts)) | 3,116 | 0 | 204 (101) | 75 (1) | not looked at | 18 of 24 |
| [exfat-replace.patch](../system/exfat-replace.patch), builds 19 and 20 | 3,026 | 0 | 0 | 0 | 108 (51) | none to try |
| The same with [exfat-new-file.patch](../system/exfat-new-file.patch), after build 20 | [below](#exfat-replace-check) | 0 | 0 | 0 | 0 | none to try |

With two files of one name Linux reads the first one it meets, and a later save replaces only that
one. The other, older one can come first the next time.

The patch writes two sectors of the folder at the rename and waits for them, where the `fsync` of
the folder wrote most of that anyway: 390 card writes instead of 333 for 48 saves. Not timed on a
handheld. States and saves are written by a program of their own after the menu is back. A file that
its program never synced is replaced as before.

**A new file on blocks marked free** (found 2026-12-25). Linux wrote a new file's own entry before the map of used
blocks. A cut in between leaves the half-made save under its own name (`.srm.bird-save-…`) on blocks that the next
file gets too. PPSSPP's saver deletes such a leftover when it opens the folder, and that marks the other file's blocks free. The third file then shares them.
Nothing of this was seen on a handheld. `exfat-new-file.patch` puts the map first for every program that calls `fsync`,
without a write more. A file that never gets an `fsync`, or whose entry Linux writes by itself before it, is as before.

**A program that empties its file and writes it again** is in the check since then: `Settings.ini` in each folder,
48 times, with the saves of the table (534 card writes, 630 with the first version of the patch):

| Driver | Cards | A new file on blocks marked free | Emptied file left empty | Emptied file on blocks marked free |
| --- | --- | --- | --- | --- |
| exfat-replace.patch alone, builds 19 and 20 | 3,392 | 96 (48) | 0 | 228 (57) |
| The first version, for some hours on `main`: the emptied entry went first too | 3,342 | 0 | **204 (101)** | 96 (3) |
| exfat-new-file.patch | 3,092 | 0 | 0 | 108 (55) |

The last column, and a mix of old and new bytes (8 cards, 4 in order, with each of these versions), are gone with the patch below. One
thing no driver can do: a cut after the file was emptied and before its new content is written leaves it empty. Such a
program has to write beside its file and rename, as ours do.

**A file deleted just before a save** (`Deleted 1.gba`, 48 times, and 100 more at once; and 48 that were moved,
renamed or replaced without a sync first, 16 of each). Its freed blocks reached the card
before its name went, so a cut could bring the name back on free blocks. It harms when another file got the blocks and the
returned one is then deleted or written over, for example a state slot that came back: that frees the other file's blocks.
[exfat-deleted-name.patch](../system/exfat-deleted-name.patch) frees the blocks only when the changed entry is on the card.
Every `fsync` and `sync` writes all entries anyway, so it needs no order of its own: the blocks follow in the background,
or after 40 seconds when nothing is synced. (Guest, 2026-12-25; without the patch first, last the one in the recipe.)

| Driver | Card writes | Name back, blocks marked free | Name back, blocks already another file's | Emptied file on blocks marked free, or damaged |
| --- | --- | --- | --- | --- |
| with exfat-new-file.patch | 790 | 1,376 (374) | 4 (2) | yes, see above |
| its first form, which wrote the folder's block before the map (c9b91de7, in no build) | 845 | 0 | 0 | the same |
| exfat-deleted-name.patch | 717 | 0 | 0 | 0 |

The first form was timed on A from memory (14 starts, medians): the same small save again took 50 ms instead of 18, 100 deletes 29 ms
instead of 7. This one waits for nothing. It writes less here because a replaced save's blocks go with the next save's.
After a single save or delete the map of used blocks is written once more later, in the background.

- **What a cut costs now:** the blocks of files deleted since the last sync stay marked used until a disk check. `fsck.exfat` 1.2 says nothing about
  them, so the check counts them itself: after a clean end, and after six programs that write, empty, cut, rename, delete and sync at once for 40 seconds, none is lost.
- **A full card:** deleted files count as free space at once, and the writer that needs them puts the names on the card first.
- **A refused block:** the check has the card refuse the block of a deleted name once. The next save says so, the three after it go through, and those blocks stay used. The same when a `sync` or `syncfs` meets the refusal first: it or the next `fsync` says so (f09e3916 told nobody; found by the supervisor).
- **A sync or power off** right after a delete takes one step more, first the names and then the map.
- **With our own programs** (2026-12-25, one kernel with this patch and `exfat-folder-pages.patch`): this check, whose saves are written by `bird-save.h` itself, the code RetroArch and PPSSPP save with, and the [updater's](#update-writes) install, keep, add and delete an emulator pass, and an update that brings a look, about 90,000 cuts together.
  A copy of the whole trial build 8d04ab9c with the patched kernel also passed in the guest: all 94 modules, four starts with parts, one of them deleting
  the PSP part, and five starts with a press right after the menu, one with a power cut and the earlier save still there.

**A save must not hold up a game that loads.** The first version on `main` kept the partition's lock during its writes. With a card
of 20 writes a second, a program that looked for files during 20 saves waited 2,028 ms together, against 1,036 without the patch.
The lock is not held any more: 1,021 ms (guest, once each, a throwaway program).

## Room for saves check

`check-exfat-room.py IMAGE` loses power while [bird-room.h](../system/bird-room.h) holds room on a card, gives it to a save and holds it again
([Room for saves](../../docs/DATA_V1.md#room-for-saves)). IMAGE is the Linux of the exFAT replace check. The danger is a held file on
blocks that are marked free: a save gets them too, and deleting the held file frees them for a third. Half a minute. Result (guest,
Linux 7.0.11, 2026-12-27; in brackets with every write in order):

| Driver | Cards | A save not whole | Held on blocks marked free | On blocks of another file |
| --- | --- | --- | --- | --- |
| Without exfat-new-file and exfat-deleted-name | 461 | 0 | 6 (3) | 4 (1) |
| As in the recipe | 364 | 0 | 0 | 0 |

87 of the 364 cards went on: the held file was deleted, everything free was written over, and each save was as before.
Since the same day the save that finds no room takes the held file itself, through [bird-save.h](../system/bird-save.h): the same 364 cards, no fault.

## exFAT append check

`check-exfat-append.py IMAGE` loses power while a large DOS save grows in place, with [dos-save.h](../system/dos-save.h) itself. IMAGE is
the Linux of the exFAT replace check. exFAT keeps no chain for a file that lies in one piece. When another file lies right behind it, growing
writes a chain for the old part too, and changes the entry. If the entry reached the card first, the old saves were gone, note or no note.
Linux writes entries by itself, so an `fsync` of the program's own only makes it rarer (6 of 2,600). `--folders` does the same with a folder of 200 files
that needs a second piece. There such a chain leads to a free block, and Linux then turns the card read-only. Three minutes, `--folders` one.
Result (guest, Linux 7.0.11, 2026-12-26; in brackets with every write in order), with another program that calls `sync` all the time:

| Driver | Cards, large save | Old save lost | Cards, folder | Folder damaged |
| --- | --- | --- | --- | --- |
| Without [exfat-chain-first.patch](../system/exfat-chain-first.patch), all builds so far | 4,384 | 94 (12) | 49,656 | 2,605 (24) |
| With it | 4,528 | 0 | 10,544 | 0 |

The patch puts the chain on the card before the entry changes: one write and one flush, once in the life of a file or folder. The exFAT replace check passes with it.
Nothing of this was seen on a handheld.

`--slow 10` times saves on a card of 10 MB a second and kills them every quarter second. The old or the new save was always there:

| Save | The game stands still | Leaving waits, written behind the old end | Written as a new file |
| --- | --- | --- | --- |
| 8 MB | 0.2 s | 0.8 s | 1.8 s |
| 32 MB | 0.5 s | 3.3 s | 4.2 s |

## exFAT pieces check

`check-exfat-pieces.py [--ahead-only] OLD NEW [ROUNDS]` compares two Linux images, without and with [exfat-chain-ahead.patch](../system/exfat-chain-ahead.patch) and
[exfat-one-piece.patch](../system/exfat-one-piece.patch): files in many pieces have to be read right with no more reads than before, a file whose length is given at once has to lie in
one piece when the volume has room for that, and a damaged table has to give the same bytes and errors with both. 16 rounds take three minutes.
Results: [SD_CARD.md](../../docs/SD_CARD.md#a-large-file-in-many-pieces).

## exFAT rename check

`check-exfat-rename.sh LINUX` uses scratch exFAT images under User-mode
Linux built from the kernel source under test. It checks a clean baseline,
requires a unique terminal guest success (no failure, panic or timeout),
and runs strict read-only `fsck.exfat -n`. Its existing rename cases stop
after their directory sync. An additional ordinary lifecycle case checks
create/reopen, rename/move/delete, a well-formed UTF-8 name, multiple
directory entries, and bounded full-space refusal followed by retry while
retaining previous and unrelated bytes. The ordinary case unmounts
normally; it adds no interruption points. See
[the prior guest evidence](../../docs/CLOUD_SAVE_BOUNDARIES.md#cause-and-fix-2026-12-22).

The host test `test-exfat-rename-host.py` checks the terminal marker rules
and exercises the small ordinary operations in a temporary host
directory, without mounting or filling a volume. This is a fixture check,
not an exFAT/UML or handheld result. The ordinary guest lifecycle has not
been run in this slice.

If the host cannot run UML, use the same normal lifecycle helpers on the
existing QEMU SDHCI guest path (the pinned ARM64 guest-only kernel with
built-in exFAT/VFAT/SDHCI, static BusyBox and AArch64 static compiler):

```sh
python3 -B tools/cloud/check-filesystem-normal-guest.py IMAGE BUSYBOX \
    --kernel-sha256 EXPECTED_IMAGE_SHA256
# Optional: --filesystems exfat vfat
```

The Image is verified before staging, and both guest input digests are
reported. Each selected filesystem uses a fresh 64 MiB scratch card
with a read-only baseline check, normal operations, clean unmount,
unique completion markers and a strict final read-only check. No cut
case or repair is added. The host-only contract test
`test-filesystem-normal-guest-host.py` exercises command sequencing with
mocked boot/filesystem tools, marker/refusal checks and C syntax; actual
ARM64 compilation and guest results are still pending.


## Idle attribution (task 76, analysis/host tool)

When a disposable Linux analysis guest already has Python, collect two
read-only snapshots in the same boot, at the two ends of a bounded
workload window. The collector needs no perf, root, tracing kernel option,
timer or resident service:

```sh
python3 -B tools/cloud/idle-attribution.py capture > before.json
# Run the chosen static-menu, long-title scroll, gameplay or return window.
python3 -B tools/cloud/idle-attribution.py capture > after.json
python3 -B tools/cloud/idle-attribution.py compare before.json after.json
```

Use matched work and trace-off controls; record capture duration bounds
and workload phase. The output compares PID/TID/starttime within the same
boot and reports user/system ticks and voluntary/involuntary context
switches **separately** from per-CPU interrupt counts. Disappeared/reused
and newly seen identities are reported, not inferred to have exited or
started during the window. Reads are non-atomic; short-lived/omitted
tasks and changed IRQ rows or CPU sets are not silently counted as zero.
A restricted or empty IRQ file is unavailable. Matched totals cover only
observed unchanged identities; no scheduler wakeup count, latency,
physical battery or GPU measurement follows. Retain the existing richer
play-trace sampling when perf/trace access is appropriate. Do not install
this observer into SYSTEM or add work to boot.

## Themes

`check-themes-guest.py` chooses an added [theme](../../docs/FRONTENDS.md#choosing-one-and-keeping-it) on a FAT and exFAT card.
Every start boots the archive that the card's own selector names. It covers going back, a crash in the start and later, an update and
a removal of the theme, a damaged archive, a theme file the person converted (tried first, left for good after a crash), a look's digits, and power cuts
while choosing. About eight minutes. PYTHON_ROOT must not share symbolic links with ROOT (`cp -rL`).

`check-welcome-guest.py` starts a new card as the page writes it
([the welcome](../../apps/welcome/README.md)): the welcome, then the chosen theme with nothing of ours between, the theme
written into the start afterward, and power lost in the welcome. Same arguments.

## PPSSPP's speed limiter

`check-psp-limiter.py PPSSPP-TREE` runs the tree's own `DoFrameTiming` with seven made-up games, some of which flip twice for one
picture as one action game does. A game that fits into its time must reach full speed and need no skipping. It fails without our change.

## What a game's start runs

`no-gpu.c` and `start-list.py` record the functions of a RetroArch start on Panfrost, without
a GPU, for the layout of both programs:
[Programs laid out by use](../../docs/SD_CARD.md#programs-laid-out-by-use).

## Carrying a save to another emulator

`save-carry/check.py CORES [WORD]` takes a folder with this computer's builds of gambatte, mgba, gearsystem, genesis_plus_gx and
picodrive, made from [cores.sh](../system/cores.sh)'s sources and patches. Self-made cartridges fill their save memory with a numbered pattern, the
real `bird-carry` brings it over, and the other core checks it, there and back ([SAVE_CARRY](../../docs/SAVE_CARRY.md)). Under a minute.
Needs `z80asm` and `binutils-m68k-linux-gnu`. WORD picks cases by name. Run it when one of these cores or its save patches change.
