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

## Rescue guest

[check-rescue-guest.py](check-rescue-guest.py) runs the shipped `bird-rescue`
on an emulated SD card with real FAT32 and exFAT, including power cuts. It
needs no root. Its header lists the inputs. An Ubuntu arm64 kernel works with
its `nls_iso8859-1`, `nls_utf8`, `exfat`, `cqhci`, `sdhci` and `sdhci-pci`
modules, decompressed and passed in that order. It takes about two minutes on
four cores.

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

## Boot order guest

[h700-qemu.patch](h700-qemu.patch) adds an RG34XX-SP board to QEMU 8.2.2. It
has the registers the kernel touches before `/init`, a power chip on a bus
that takes as long as its clock says, and a TF1 card. The unchanged kernel
logs the same probe sequence there as [C does](../../kernel/boot-logs/dmesg-C.txt).
Build that QEMU, then compare a kernel with its replacement:

```sh
python3 tools/cloud/check-boot-order.py QEMU DTB OLD_IMAGE NEW_IMAGE
```

It fails when a built-in device gets another number than
[dev-table.txt](../system/dev-table.txt) records, at any of three bus speeds.
Run it for every change to driver order, probing or the device tree. Its times
rank two kernels. They are not device latency.

## Audio guest

[audio_guest.py](audio_guest.py) boots PipeWire on an emulated Cortex-A53 with
a dummy sound card, without root or Docker. It compares the
[birdOS audio session](../../docs/AUDIO_SESSION.md) with WirePlumber. It needs
`qemu-system-aarch64`, an AArch64 GCC and about 1.5 GB in
`kernel/work/audio-guest`. Remove that directory afterwards.

## Bluetooth guest

[bluetooth_guest.py](bluetooth_guest.py) pairs an emulated gamepad with
[bird-bluetooth](../../docs/BLUETOOTH.md) and BlueZ in the same kind of guest.
Allow a few minutes per guest boot. It writes to `kernel/work/bluetooth-guest`.
Remove that directory afterwards. Run `python3 -B tools/cloud/bluetooth_guest.py le`
for the HID-over-GATT report-map cases. Both guest scripts use the Ubuntu
archive keyring; on a rootless host set `BIRD_GUEST_UBUNTU_KEYRING` to a
trusted, readable copy if it is not installed in `/usr/share/keyrings`.
APT signature verification remains enabled. No guest network device is needed.

## Storage

Keep sources in one verified cache and builds in `kernel/work` or a
temporary directory. Remove extracted trees and build directories when a
result is recorded. Commit hashes and sizes, never binaries.
