# RG34XX-SP RetroArch source builds

For current builds use [the independent multilib recipes](../system/README.md).
The historical comparison below requires a separately supplied complete
stock tree. The retained test fixtures contain only a subset of its files.

Host experiment for the 64-bit frontend. No install step. The original
ROCKNIX recipe targeted several boards, compositors, media playback,
achievements and recording. Reproduce that surface before removing
dependencies. Keep the installed provider, 32-bit frontend, filters, cores,
assets, remaps, shaders, firmware and saves intact.

## Inputs and reproduction

Start at the birdOS root with Bash, Git, curl, shasum and Docker with
linux/amd64 and linux/arm64 support. Use the local ROCKNIX H700 GCC 15.2
toolchain directory (including target sysroot and wrappers), extracted
20260701 stock SYSTEM with symlinks intact, and ROCKNIX distribution Git
history containing `3e4ee5852e6ca5ea73a38369d2639fad2262648b`. The
compiler and stock frontend digests are checked in compile.sh. These
checks identify the reference pair. They do not certify the whole sysroot.

```sh
export TOOLCHAIN=/Volumes/bird-rocknix-toolchain-20260701/toolchain
export ROCKNIX="$HOME/rocknix-distribution-20260701"
export SYSTEM="$PWD/kernel/work/rocknix-system-exact-20260701"
export WORK="$PWD/kernel/work/retroarch"
tools/retroarch/build.sh fetch
tools/retroarch/build.sh check
tools/retroarch/build.sh control >"$WORK/control.log" 2>&1
tools/retroarch/build.sh game >"$WORK/game.log" 2>&1
diff -u "$WORK/control/needed" "$WORK/game/needed"
```

Only fetch requires network. It obtains the RetroArch tarball at
[bdba046f](https://github.com/libretro/RetroArch/tree/bdba046fa6766380bc2457532f38e589df769aaf)
(1.22.2 + fixes), signed Ubuntu release-index packages and the two
digest-pinned container images. Preserve the verified inputs for offline
rebuilds if a mirror changes. Use a fresh output directory for each build.
Outputs under control/ and game/ include package.tar from Git, COPYING,
config.mk, stripped retroarch and the direct shared library list. Require
a successful exit including the final comparison. The pinned make flags
replicate the frontend part of package.mk, excluding its separate filter
and install targets. Compilation uses Cortex-A53+CRC+FP+SIMD, -O2, the
ROCKNIX udev define and July 1 SOURCE_DATE_EPOCH. Upstream's separate
32-bit NEON path stays disabled for AArch64.

The local compiler sysroot lacks multimedia development files. Noble
ARM64 supplies headers and pkg-config metadata only. Jammy amd64 supplies
the build-time Wayland scanner. Discard SDK linker stubs, static archives
and private static dependencies. Link shared multimedia dependencies from
the extracted ROCKNIX root, using a private link directory so a foreign
libc linker script cannot override the toolchain. Probe libass directly
because this SYSTEM has no separate FriBidi link target. Header versions
can still differ from runtime layouts. Replace these inputs with a matching
source SDK before migration and compare exported symbols, structure layouts
and runtime paths. Never infer ABI equivalence solely from SONAMEs.

## ROCKNIX delta

The control and trial both take all twelve patches from the archived
package. Apply outside any parent Git checkout. Git can otherwise skip
paths silently. Only the context line above 0004 is refreshed for
upstream's calculated refresh rate. Preserve the GPLv3 license from the
package, upstream COPYING and notices. Include corresponding sources,
patches and build instructions in any future redistribution. Review each
core, firmware, asset and library license independently.

| Patches | Why retained or when to reconsider |
|---|---|
| 0001 ×3 | MaterialUI, Ozone and widget sizing. Preserve existing menus and OSD until each active UI is checked. |
| 0002, 0006 | Quit instead of restart and no frontend brightness control. Align with supervisor return and OS power ownership. Exercise actual menu quit and lid recovery. |
| 0003, 0009 | OGA and Vulkan code paths. Neither backend is selected here. Candidates to omit when maintaining a board-only patch set. |
| 0004 | Optional /var/run/drmMode selector for direct DRM. Preserve alternate modes until internal and external display policy is established. |
| 0008, 0010 | Search behavior and Unix path policy. Verify input conventions, persistent paths and assets before dropping. |
| 0011, 0012 | Achievement sound and command integration. Conditional on feature use. Inspect consumers and settings migration first. |

The game trial disables Wayland and FFmpeg with SSA. It still uses KMS,
GLES, udev, SDL2, audio backends, networking, overlay and dynamic core
support. It cannot replace media, subtitle, recording or Wayland use.
A direct dependency can still be loaded transitively. No product routing
change is implied. See the [device handoff](../../docs/BOOT_TO_GAME_HANDOFF.md)
for observations and remaining gates.

## Isolated GB root and smaller link SDK

The original build mounted all of SYSTEM so configure and the linker
could resolve indirect dependencies. The pilot exports only selected link
inputs and checks the complete archive before use. It also builds the core
and compression library without mounting SYSTEM. All operations below are
host-only. Use the variables above, Python 3, llvm-readelf on PATH and
the existing bird-hermetic-system image with unsquashfs. Start from a
fresh WORK or reuse only verified inputs. The **reference** step still
requires the pinned pruned image (974358b5), distinct from the running
split image on C. A sparse development extraction lacks XKB, client
settings and valid input profiles.

```sh
export SQUASHFS="$PWD/kernel/work/rocknix-pruned-system-1dcb5ce5c112/SYSTEM"
tools/retroarch/build.sh fetch
tools/retroarch/build.sh fetch-providers
tools/retroarch/build.sh providers
tools/retroarch/build.sh reference
tools/retroarch/build.sh pilot
tools/retroarch/build.sh root
```

Only the two fetch modes use the network. Preserve inputs for rebuilding.
The pinned ROCKNIX recipes are projects/ROCKNIX/packages/emulators/libretro/gambatte-lr
and packages/compress/zlib at the distribution commit above. Use the
unpatched [Gambatte source](https://github.com/libretro/gambatte-libretro/tree/6924c76ba03dadddc6e97fa3660f3d3bc08faa94)
with its own revision string, Unix networking and RGB565. Stock's
embedded suffix instead identifies the distribution commit. Build
[zlib 1.3.1](https://zlib.net/fossils/zlib-1.3.1.tar.gz) shared with
upstream configure. The frontend still has built-in zlib. The shared
copy serves transitive consumers. Keep both license files with the
sources and recheck upstream fixes, symbols, headers and saves when repinning.
These reference versions are for compatibility testing only.

| Artifact | Checked scope |
| --- | --- |
| providers/ | GCC 15.2, no SYSTEM, core 70a2b37a and libz 8653d336 |
| link.tar | 43 AArch64 files plus aliases, 38,956,592 payload bytes, 9f0eec6d. No stock frontend or libavfilter link input. |
| pilot/retroarch | Offline build against link.tar, exact 347f1400 control with all 27 direct dependencies |
| root.tar | f6ad018d, 512 files including 78 ELFs, 58 symlinks, 97,932,471 payload bytes. Excludes user data and device mounts. |

runtime.py emits adjacent JSON with physical targets, owners, byte lengths,
hashes, symlinks, NEEDED edges and search paths. The resolver is restricted
to this trusted tree and its known aliases. X11, FreeType and libgcrypt
retain upstream build-directory RPATHs that have no counterpart in the
root. Verify paths against [runtime mappings](../a53/README.md#isolated-application-dependencies)
and check actual bytes separately. Identical archive hashes after two
provider builds and extractions cover those inputs. They do not pin the
whole compiler sysroot or establish a source-built base.

### Session boundary

The isolated experiment used a private tmpfs root with no SYSTEM mount
inside it. The supervisor, token exit, hardware kernel, udev database,
PipeWire server and pack selection remained on the reference OS. The lab
exposed dev, sys, proc, run/udev and run/pipewire, linked var/run to
../run and supplied the existing XDG runtime path. This is dependency
isolation, not a security sandbox. Do not run untrusted content. Provide
disposable copies of the selected ROM, authorized BIOS if needed, saves,
states, playlists, settings and the generated append file at the same
absolute paths. Supply writable screenshot, cache and log directories.
Never include these files in an OS bundle.

For this preset only the direct runner replaced the tuple calculation
with [gb.cfg](gb.cfg), a user append layer and the existing checked
bird-saves-v1 paths. The base retroarch.cfg stays first. Use the existing
retroarch_save_profile with an empty source for the last layer. Require
all layers readable and the selected pack verified before the call. Inside
the disposable root the resulting interface is

```sh
/usr/bin/retroarch -L /tmp/cores/gambatte_libretro.so \
  --config /storage/.config/retroarch/retroarch.cfg \
  --appendconfig '/tmp/gb.cfg|/tmp/user.cfg|/tmp/.retroarch.cfg' "$ROM"
```

The preset covers the lab's internal controls and defaults only. It
does not translate arbitrary system.cfg, govern override save paths or
replace the existing generator, 32-bit path, user profiles, overlays,
accessories or media support. Keep all production routes intact.
[Hardware results and further gates](../../docs/BOOT_TO_GAME_HANDOFF.md).
