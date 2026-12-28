# Dreamcast many-object 3D workload (analysis, held)

The owner asked for a moving 3D scene with many independent objects and
game-like logic. The earlier licensed KallistiOS plasma source is a 2D
texture workload and does not meet this new requirement. It was not
built or run. This pass investigated the newly suggested official
Debian SuperH compiler route without retrieving the previously held
mixed SDK release.

## A genuine bare-metal compiler exists

Debian trixie advertises two different toolchains:

* [gcc-14-sh4-linux-gnu](https://packages.debian.org/trixie/gcc-14-sh4-linux-gnu)
  version 14.2.0-19cross1, a Linux-target GNU C cross-compiler.
* [gcc-sh-elf](https://packages.debian.org/trixie/gcc-sh-elf)
  source package [gcc-sh-elf 8.2](https://packages.debian.org/source/trixie/gcc-sh-elf),
  compiler version 13.3.0-16+8.2 with architecture-specific rebuilds,
  targets embedded SH-1 through SH-4a. It depends on
  [binutils-sh-elf](https://packages.debian.org/trixie/binutils-sh-elf)
  (2.44+3 with architecture-specific rebuilds) and recommends
  libnewlib-sh-elf-dev.

The second is a better candidate than pretending the Linux-target
compiler is the complete KallistiOS development environment. These
versions are from the official Debian package pages, not verified
installed compiler identities.

An ordinary official Debian metadata fetch succeeded. On this Debian
13 cloud, gpgv was not installed; sqv was available and verified the
InRelease using the preinstalled Debian archive keyring. Exact records:

| Field | Value |
| --- | --- |
| Repository | deb.debian.org/debian, trixie main |
| Release version and date | 13.8; 2026-11-21 09:15:44 UTC |
| InRelease SHA-256 | bfacad4ca61899ce20d4a0d439f29339f66541561b67506364efb88e27dee870 |
| Authenticated Release SHA-256 | 85db0e6a65df5e63f8fc362ea469eac0f123df5b639a7eefdd08435cac082e83 |
| Verified signing fingerprints | 04B54C3CDCA79751B16BC6B5225629DF75B188BD; 41587F7DB8C774BCCF131416762F67A0B2C39DE4; B8B80B5B623EAB6AD8775C45B7C5D7D6350947F8 |
| Authenticated amd64 Packages.xz expected SHA-256 | be3d7d96a040eda0505c1808cccc67f183bbc05dff0842c50f88e6c396557412 |
| Expected size | 9,679,304 bytes |

Cloud reconnection interrupted the Packages.xz request before its
network approval decision. A single exact reattach preserved both
release files but no Packages.xz. No retry or other access route was
attempted. The authenticated index digest is therefore a published
expected value, not a measured index digest. No individual compiler
package was downloaded, checked, extracted or executed.

## A compiler is not a finished Dreamcast program

[KallistiOS's toolchain instructions](https://github.com/KallistiOS/KallistiOS/blob/master/utils/kos-chain/README.md)
specify the bare-metal sh-elf GCC, binutils and Newlib combination.
[Its SDK documentation](https://github.com/KallistiOS/KallistiOS/blob/master/doc/README.md)
describes the linked libkallisti.a library. Neither a rootless complete
SDK nor a matching native emulator was available in this attempt.
The former mixed KOS archive remains excluded because its example
assets were not cleared; the Debian compiler metadata does not clear
that archive.

There is valuable existing original infrastructure. On main
18e70c9e6fbc3efd14a9c472dcb1f5a8d8698891,
tools/cloud/check-flycast-state-load.py (blob
c0743ca7c65a6fb44fefe7b48876dc531fb8e5de) constructs a disposable
standard GDI layout and ISO9660 data volume with an original SH4
bootstrap and small assembly diagnostic, not copied BIOS code.
Its paired flycast-state-load-host.c (blob
e698ecc0190c1b8302ce627e3fea1b9d54837f05) supplies a software
EGL/GLES2 frontend and explicit diagnostic settings. This is an
earlier state replay fixture, not an independent 3D rendering SDK.
Its code, packaging and host context can inform later testing,
but cannot prove a new normal-settings many-object render.

A proposed workload would reuse the fixed-seed integer swarm logic
from the original N64 scene: 96 independently moving agents, sixteen
gates, collisions and score updates. Use ordinary KOS PVR primitive
submission for filled depth-tested geometry, independent rotation,
camera motion and frame presentation, with generated shapes and
colors only. Use a deterministic simulation tick, no input and no
audio. This is a design, not implemented source. Avoid writing a
new platform runtime merely to bypass the SDK prerequisites.

## Disposition

| Required field | Result |
| --- | --- |
| Source | Proposed original GPL-2.0-or-later scene design; no new program source |
| Compiler / SDK | Debian bare-metal compiler exists; exact signed release verified, individual packages and SDK unverified |
| Two independent program builds | Not performed |
| Actual emulator/version checked | None this pass |
| Visible moving 3D frames / no-input repeat | Not measured |
| Busy interval / scene recurrence | Not measured |

No new benchmark is qualified. No program, BIOS, ROM, music,
SDK payload or binary is included. No emulator, loader, core pin,
recipe or production behavior changed. Hardware performance is
not measured.
