# RG34XX-SP RetroArch source builds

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
