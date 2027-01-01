# Rootless cloud toolchain (host evidence)

Step 0, verified on the x86-64 Debian 13 (trixie) Dot cloud, December 28, 2026.
This is a rootless experimental toolchain, not the pinned Buildroot SDK,
a canonical SYSTEM build, or a hardware result.

The ordinary official Debian archive request succeeded. Existing Debian
archive keyring verification with sqv 1.3.0 reported valid signatures
04B54C3CDCA79751B16BC6B5225629DF75B188BD,
41587F7DB8C774BCCF131416762F67A0B2C39DE4, and
B8B80B5B623EAB6AD8775C45B7C5D7D6350947F8.
The exact signed trixie 13.8 InRelease (November 21, 2026) and its
authenticated main amd64 Packages.xz were checked. The compressed index
was 9,679,304 bytes, SHA-256
`be3d7d96a040eda0505c1808cccc67f183bbc05dff0842c50f88e6c396557412`.
The lock records the exact package names, versions, architectures,
sizes, SHA-256 and Debian paths for all 71 packages; 389,001,304 compressed
bytes in total. All packages were independently checked against the
authenticated index, and their dpkg metadata checked, before extraction
into a private workspace. Extracted tool size was about 1.7 GiB.
No package manager installation or system configuration was changed.

## Recreate and check

The list is tied to Debian 13.8's signed package index. A later Debian point release replaces that file and setup
stops; a list that should last needs Debian's snapshot archive instead.

Run from a Debian amd64 host with curl, Python 3, dpkg-deb, sqv, and the
existing Debian archive keyring. Choose a new scratch directory. No
automatic retry, mirror substitution or trust change is provided; the
fixed release or package may cease to be available, which is a blocker.

```sh
python3 -B tools/cloud/rootless-toolkit/setup.py /path/to/new-workspace --fetch --extract
# Retained downloaded cache can be reverified offline:
python3 -B tools/cloud/rootless-toolkit/setup.py /path/to/new-workspace
```

The exact offline verification entry point passed with all 71 packages.
The acquisition and extraction portions use the same ordinary signed
sources and checks as the successful manual batch; the combined new
script's fresh-network invocation was not repeated. No package or binary
is committed.

Process-local use, with the workspace's extracted root:

```sh
r=/path/to/new-workspace/root
export LD_LIBRARY_PATH="$r/usr/lib/x86_64-linux-gnu:$r/usr/lib/llvm-19/lib"
"$r/usr/bin/aarch64-linux-gnu-gcc-14" --sysroot="$r" -O2 probe.c -o probe-arm64
"$r/usr/bin/qemu-aarch64" -L "$r/usr/aarch64-linux-gnu" probe-arm64
"$r/usr/bin/arm-linux-gnueabihf-gcc-14" --sysroot="$r" -O2 probe.c -o probe-armhf
"$r/usr/bin/qemu-arm" -L "$r/usr/arm-linux-gnueabihf" probe-armhf
```

Use only this process-local library path, not host-wide configuration.
The rootless linker requires the explicit sysroot above. A trivial
original C or C++ arithmetic program summing integers 1 through 100
and printing 5050 was used for the actual smoke.

| Tool | Verified actual result |
| --- | --- |
| AArch64 GCC/G++ 14.2.0 (Debian 14.2.0-19cross1), glibc 2.41-11cross1 | C and C++ dynamically linked ELF64 AArch64 binaries, both print 5050 through QEMU user 10.0.13 |
| ARM hard-float GCC/G++ 14.2.0 (same cross version), glibc 2.41-11cross1 | C and C++ dynamically linked ELF32 ARM binaries, both print 5050 through QEMU user 10.0.13 |
| Clang/LLD 19.1.7 | Native original arithmetic compile/link and execution prints 5050 |
| CMake 3.31.6 | Native Unix Makefiles configure, build and execution prints 5050 |
| QEMU system AArch64 10.0.13 | Version and ordinary machine-list commands succeed. No guest boot or firmware/data image acquired |
| Chromium 156.0.8078.79 / Playwright 1.62.0 | Browser version succeeds. Sandboxed local offline page launch blocked by socket operation not permitted; Crashpad additionally reports ptrace operation not permitted. No retry, sandbox relaxation, or actual rendered page |

Six original arithmetic executions succeeded. Browser rendering remains
blocked on the required environment facilities; QEMU system guest boots
need a matched kernel and runtime, and were not attempted. No Saturn,
PCSX, PPSSPP, DSperate or other emulator core, game, or firmware was
acquired or built in this step. Availability of the compiler and QEMU
user runner is not an emulator compatibility or performance claim.

## Matched ARM64 user budget lane

The fixed official Debian snapshot at
`https://snapshot.debian.org/archive/debian/20261122T000000Z/` was checked
against the same InRelease and compressed Packages index digests. It is an
explicit archive choice, not a mirror fallback. The `--arm64-user` option
selects 17 existing lock entries (133,404,008 compressed bytes), without
changing their versions, hashes or signature requirements.

```sh
python3 -B tools/cloud/rootless-toolkit/setup.py /path/to/fresh --snapshot --arm64-user --fetch --extract
python3 -B tools/cloud/run-arm64-budgets.py /path/to/fresh/root --logs /path/to/logs
```

The direct launcher is independent of `run-host-tests.sh` (which strips
`BIRD_*` from its test children). It runs only its explicit ordinary
ARM64-user allowlist, sets a fixed process-local environment, verifies the
compiler/QEMU versions, and treats a skip or failure as a failure. There
is no measure/rebase switch in the lane. The ordinary Host tests workflow
and its existing partitions are unchanged. The separate CI workflow uses
a pinned Debian 13.8 slim amd64 manifest and the dated signed tool archive;
the workflow has not been executed in a GitHub runner by this experiment.

The Files prepared V3 gate uses the original fixed UTC-08:00 display
fixture. Notes prepared V3 uses UTC and a fixed guest environment.
Both retain their original ceilings and independent X4 syscall gates.
Fixtures requiring additional pinned SDK/source material (Terminal,
Achievements, Remote Access, SunVox) retain their existing separate
prerequisites.

## Independent ARM64 guest memory lane

The `--arm64-guest` selection additionally verifies the same signed Release's
ARM64 index (9,614,816 bytes, SHA-256
`5b9a010e6730e4019e90fcb81c92ad59f061955890d691b7d111637d3f8d3dab`).
The 15 additional locked packages are 43,648,836 compressed bytes; the two
ARM64 guest packages are extracted separately from host tools. The complete
32-package selection is 177,052,844 compressed bytes.

```sh
python3 -B tools/cloud/rootless-toolkit/setup.py /path/to/fresh --snapshot --arm64-guest --fetch --extract
python3 -B tools/cloud/run-arm64-budgets.py /path/to/fresh/root --guest --logs /path/to/logs
```

The guest lane is a separate matrix job, sharing the same signed archive
and container identity. It runs the existing isolated V4 gate with a pinned
Debian ARM64 kernel and static BusyBox in a disposable 512 MiB single-CPU
TCG guest, no NIC, no disk/card image. Each fixture compares a complete
original frame to three observed runs and checks the existing RSS ceiling
and fixture bytes. This is neither the birdOS boot path nor device memory
or timing. A missing tool, skip or exceeded ceiling fails the lane. No
budget is rebased. Vulkan text V4 stays separate after the unchanged
720x480 fixture exceeded its existing RSS ceiling by 128 KiB despite exact
pixels; its V3 gate remains enabled. SDK-dependent V4 fixtures also stay
separate. The first hosted run reached the guest fixtures but QEMU could
not load libkmod.so.2, a dependency of the extracted libndctl/libdaxctl
libraries. The CI container now installs libkmod2 from the same signed
November archive. The runner checks the exact full-system QEMU version
before starting the fixtures. A dry-run against the pinned image's package
state selected libkmod2 without upgrades, removals or downgrades. A hosted
replay reached the fixtures (run 53165482616: 24/26 passed, exact frames
for both RSS failures). A controlled replacement of the compiler-embedded
checkout prefix alone reproduced Picture square at 2628 KiB instead of
2580 KiB. V4 now maps diagnostic filenames to a fixed 45-byte virtual
prefix, matching the locally verified calibration layout without retaining
a real checkout path. This is not a runtime pathname and does not affect
production builds. The actual square Picture plain/observed executables
were byte-identical across two differently named checkout aliases. All 26
local V4 suites passed with the fixed prefix, including all three original
observations per fixture; the limits and reference rasters are unchanged.
RSS accounting can still vary; another hosted replay is needed. The
redraw lane is separate and is not changed by this V4 prefix mapping.


## Independent native and ARM64 redraw lane

```sh
python3 -B tools/cloud/run-arm64-budgets.py /path/to/fresh/root --redraw --logs /path/to/logs
```

Use the same verified user-mode toolkit and a native GCC with C library
development headers. The pinned Debian 13.8 image has libc6
`2.41-12+deb13u6`, whereas the November tool archive has the older
`u5` headers. Fetch the two matching native development packages from
the separately authenticated December 31 Debian security snapshot:

```sh
python3 -B tools/cloud/rootless-toolkit/setup.py /path/to/redraw-native --snapshot --native-redraw --fetch
```

Only the isolated CI container installs these verified local packages and
the native GCC 14.2.0-19 from the November archive. The package resolver was
simulated against the exact pinned image's package state: the previous
request fails at the libc6 dependency, and the replacement selects the
matching headers without changing libc6, removing packages or downgrading.
The ARM64 toolkit remains pinned to the original November archive. This
separate matrix job runs original in-memory or generated
UI reference comparisons and the matching Q9 ARM64 dispatch gates. It
rejects optional guest skips and requires all three guest screen sizes.
The ordinary Scraper status repaint gate uses the existing direct V3
style test, which independently requires all three screen limits. Neither
job changes the hourly host partitions, requires a service or physical
screen, or rebases a limit. Guide's Q9 drift and SDK-dependent redraw gates
remain separate. Run 53165482616 reached the actual redraw suites after
the native setup repair (11/18 passed). Hosted-prefix reproductions found
small dispatch changes confined to libc string operations despite exact
rasters. Clock's host-only argument decoding was moved outside the press
interval and checked across 16 ordinary environment lengths.

A fixed diagnostic path (the same 45-byte virtual prefix as V4) alone
passed 16/18 redraw suites after that Clock correction. The remaining
Picture and Screen routes still exceeded their original ceilings by 14
and 7 dispatches; the matched traces isolated path-dependent string
alignment. The actual shared list row now copies the existing bounded
63-byte value directly instead of formatting it through snprintf. This
preserves the reused callback buffer, truncation and rendered text. The
positive copy fixture covers seven lengths at all three resolutions and
fails on the old generic-format call. With the fixed prefix and direct
copy, both routes save 699 dispatches each under the matched guest
recipe. All 182 comparable pre/post redraw rows retain exact rasters;
64 count fewer dispatches and none increase. All 18 redraw, 26 guest
memory and 33 user-budget suites pass locally, plus the selected five
native host suites. No test was skipped or ceiling rebased. Hosted
verification on the repaired main and real hardware are separate.
