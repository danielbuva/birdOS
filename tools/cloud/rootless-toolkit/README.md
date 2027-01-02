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
budget is rebased. Vulkan text runs in both V3 and V4. Its read-only
checks inspect rows without allocating untouched background rows.
The GPU cube and SDK-dependent V4 fixtures stay separate.

The guest job installs libkmod2 from the same signed November archive.
The extracted libndctl and libdaxctl libraries need libkmod.so.2 before
QEMU can start. The runner checks the full-system QEMU version before
queuing guest fixtures, so a missing library fails once at startup.

Compiler diagnostics embedded in the guest can change the number of pages
touched. Moving an otherwise identical Picture fixture changed its peak
from 2580 to 2628 KiB on the square screen. V4 maps the checkout path
in those diagnostics to a fixed 45-byte prefix, the original calibration
length. The mapping affects only the test compiler.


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
remain separate. The first hosted run failed during native package installation;
the repaired setup still needs a hosted run.


Redraw keeps paths relative to the fixture directory and the compiler
maps the source root to a dot. The Clock fixture decodes the requested
implementation before measuring the press. It repeats the date edit with
16 environment lengths, comparing each dispatch count and every pixel.
The list fixture checks seven value lengths on all three screens, including
a callback that reuses the value buffer for the label.

### Consolidation replay (AG1, 2027-01-01)

**Verified, host/guest.** The owner's consolidated main `11c4929f`
completed the [hosted matched run](https://github.com/danielbuva/birdOS/actions/runs/53198982051):
33 user, 27 full-system guest (including Vulkan text), 18 redraw; all
78 passed with zero failures/skips. The independent merge of that main
also passed all 78 locally, plus the direct ordinary Guide and pinned
Terminal redraw suites. No new workflow or dispatch by this review.

Vulkan's original V4 memory ceilings and frame hashes did not change.
Independent post-merge measurements were 1,024 / 844 / 1,024 KiB
at 720×480 / 640×480 / 720×720, below the previous 1,740 / 1,668 /
2,508 KiB limits. Its owner-revised user dispatch/pixel limits decreased,
not increased.

The consolidation also changed thirty recorded redraw upper bounds upward
by 6–39 dispatches (Battery, Guide, Patches, Screen and Terminal).
They were not needed to pass: comparing all thirty new matched actual
traces to their earlier upper bounds confirms each still fits. Restore
those older tighter values only, retaining all owner reductions and
the new fixture/readiness semantics. No other budget or raster changes.
The captured matched counts satisfy each restored limit; no claim that
hosted CI already ran the tightened review branch. This is not physical
latency.


### Storage backing observation

**Experimental, guest.** Run separately from the V4 ceilings. Prepare
the matched guest toolkit above and a separate, fresh storage-tool
workspace; no host installation, mount or real disk is needed. The
additional [lock](storage-packages.tsv) is verified against the same
signed snapshot as the guest toolkit.

```sh
python3 -B tools/cloud/rootless-toolkit/setup.py /path/to/storage-tools --lock tools/cloud/rootless-toolkit/storage-packages.tsv --snapshot --fetch --extract
```

Extract the already verified (SHA256 in `guest-packages.tsv`)
`linux-image-6.12.117+deb13-cloud-arm64` package into
`/path/to/storage-tools/kernel-package` with `dpkg-deb -x`.
Only three matching decompressed modules are used, each checked by hash.
The tool executable hashes are checked too. Run:

```sh
python3 -B tools/cloud/run-arm64-budgets.py /path/to/fresh/root --capacity --storage-tools /path/to/storage-tools --only test-guest-storage-backing.py --logs /path/to/logs
```

This compares six fresh, NIC-free ARM64 guests with original data,
two readonly disposable virtual disks and one tested backing at a
time. It checks the existing baseline raster, logs first-picture PSS,
RSS, anonymous/file/shmem and process-private memory, system cache
and virtual block read counts. Cold and two warm runs remain separate.
See historical [results and limitations](https://github.com/danielbuva/birdOS/blob/42b42f231ccb94d2b82f309e07a94623f7bdd33a/docs/IDLE_MEMORY.md#aa6--ac4-distinguish-capacity-process-memory-and-storage).

### Ordinary host CI after consolidation

**Verified, hosted/host.** The separate main `11c4929f`
[ordinary host run](https://github.com/danielbuva/birdOS/actions/runs/53198985433)
reported 724 passes, 7 failures and 111 explicit facility skips across
its four partitions. Check, root, both compiler jobs and partition 4
passed. This is separate from the fully green 78-suite matched ARM64
run above.

After the owner's subsequent main `feaacd2b` was merged, all seven
previously failing entrypoints passed locally on the independent
review branch: default menu fit (actual native Clang, both widths;
1,910 dynamic frames per width, no new cuts), doc links, early-cuts
source gate, stickless hint capability inventory, launcher menu
generation, American English, and panel dimension literal inventory.
The owner had already updated the generated menu, kernel recipe and
device fixtures; no protected kernel fix, weakened gate or new CI
dispatch was needed from this review. The initial run remains red;
a full hosted replay on the newer revision is not claimed.
