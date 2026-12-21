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
containers. Without root it installs only the pinned Python modules and
Chromium under the user. Put the other tools in `$HOME` and on `PATH`.

Doctor checks every host in the source locks, plus Buildroot's mirror, the
builder image's Ubuntu snapshot, Docker Hub and Playwright's browser CDN.

| Missing | What it blocks |
| --- | --- |
| Docker daemon and arm64/armhf containers | Every `tools/system/build.sh` stage: the Buildroot SDKs, applications, cores, SYSTEM and STORAGE. So `boot-test`, update guests and `trial.sh compose` too, which read those outputs |
| Source hosts | Fetching. Later stages run offline |
| qemu-system-aarch64 | Guest boots of a kernel and early archive |
| Test inputs, U-Boot source | 12 host tests that used to need the Mac's `kernel/work` |

On x86-64, arm64 builder containers run under qemu-user, several times
slower (not measured).

## Rootless lanes

These work without Docker, given a cross toolchain such as Debian's
`gcc-aarch64-linux-gnu` unpacked under `$HOME`:

- `./run-host-tests.sh` in full.
- Linux 7.0.11 from `tools/system/boot.sources` with the tier-one config,
  for kernel configuration and size experiments.
- The early archive (musl, BusyBox, `fsck.fat`), TF-A and U-Boot, from the
  same locks.
- QEMU guests of that kernel and early archive, including `bird-init`.
- Two-build byte comparisons of those outputs.

A rootless build uses another compiler than the pinned Buildroot SDK. Its
bytes and sizes are evidence about the recipe, not the canonical output.
Say so wherever a result is recorded.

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

## Storage

Keep sources in one verified cache and builds in `kernel/work` or a
temporary directory. Remove extracted trees and build directories when a
result is recorded. Commit hashes and sizes, never binaries.
