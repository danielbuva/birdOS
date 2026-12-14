# RG34XX-SP source composition

Private build and comparison path on an arm64 Docker host. No card, release,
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
BIRD_SOURCE_VOLUME. Check verifies the top-level inputs. Base runs without
network access, checks the host package inventory, the requested Kconfig
settings and the aggregate SHA-256 of the sorted package download manifest,
then builds. Use a fresh volume after input changes and for repeatability
checks. A volume is a trusted local build tree, never a release input.

The pinned [Buildroot](https://buildroot.org/download.html) archive digest
matched the checksum signed by 18C7DF2819C1733D822D599EA500D6EE9CB0E540.
This identifies the key used in the check. The checked-in digest pins our
input. The same release supplies the source URLs, package hashes, patches
and build order. Recheck all three locks (source archives, host and package
inventory) on upgrades. Review security fixes, licenses, firmware rights
and any kernel ABI change separately. See the [manual](https://buildroot.org/downloads/manual/manual.html).

Inspect `/work/root` inside the volume. `packages.json` gives dependency,
version, license and patch details. `archives.sha256` lists individual
source digests. `legal-info/` covers Buildroot packages. Audit extra
application inputs separately. The ROCKNIX archive supplies H700 sources,
including the early init template. The template has to reproduce the
existing upstream script SHA-256 before the birdOS overlay transforms it.

The base targets Cortex-A53 with GCC 14.4, glibc 2.41 and 6.12 userspace
headers. The running 7.0.11 kernel remains a separate input. Panfrost and
KMSRO serve the render and display devices. wlroots 0.19.3 and protocols
1.41 keep the kiosk API and Xwayland option. XKB data is required even
without a keyboard plugged in. WirePlumber uses Lua 5.4. PipeWire handles
Pulse clients. Keep the ALSA fallback and Bluetooth and HDMI paths.

Treat `images/rootfs.squashfs` as an unprovisioned test artifact only.
Never boot or distribute the generic service defaults. USB-only SSH policy,
signed selection, hardware firmware, writable mounts, application providers,
failure handling and recovery all require integration before installation.

## Libretro providers

After base, use `tools/system/build.sh fetch-cores gambatte` then
`tools/system/build.sh cores gambatte`. Omit the ID for the complete
catalogue or pass several IDs. Each row of cores.lock pins a tarball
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

## Firmware, kernel and early userspace

After base, run each build step once on the same volume.

```sh
tools/system/build.sh fetch-boot
tools/system/build.sh firmware
tools/system/build.sh kernel
tools/system/build.sh early
tools/system/build.sh boot-test /absolute/path/to/reference-build
```

The first four steps use source archives and the SDK. Only the last test
needs a prior build with a deploy manifest and card directory, the existing
host launcher toolchain and qemu-system-aarch64. It uses the release's
selected files as disposable FAT test data. No disk is passed through.
The shared overlay generator has an explicit source test entry with its
own pinned BusyBox and built-in input checks. Default release invocations
retain the original module, init and BusyBox checks.

Inspect `/work/boot`. TF-A v2.12.0, U-Boot v2026.01 and the H700 patches
produce BL31, an SPL with live DRAM detection and a separate inline FIT.
Keep the combined compiler output out of installers. The recipe normalizes
the FIT timestamp using the reference builder's rule. Linux 7.0.11 uses
the tier-one config with the console in the built-in archive and the early
tools in a separate compressed archive. The input IRQ transform replaces
the polling region entirely. Its final source and the board DTB must
match the reviewed digests. Boot sources also pin the Realtek Wi-Fi,
Bluetooth and shared configuration blobs and their license.

The guest verifies FIT selection, LZ4 placement, the linked decoder and
Image, initial and configured storage, FAT, manifest binding and rejection
of same-size damage. It replaces the panel, pad and launcher and stubs
physical storage mounts. It cannot test SPL, EL3 startup, hardware, cold
latency, switch_root into the service graph or power safety. Its instruction
clock counts simulated instructions. Never install a guest artifact.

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
