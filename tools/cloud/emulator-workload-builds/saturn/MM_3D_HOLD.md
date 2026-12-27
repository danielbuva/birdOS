# Saturn many-object 3D workload (analysis, held)

The earlier [Yaul VDP2 zooming example](README.md) has exact
MIT-licensed original source and license evidence. It is a
background-scrolling 2D example, not a many-object 3D and game-logic
workload; it has not been independently built or run.

The new Dreamcast compiler investigation identified the official
Debian bare-metal gcc-sh-elf toolchain, which targets SH-1 through
SH-4a. See the [Dreamcast compiler disposition](../dreamcast/MM_3D_HOLD.md)
for the verified Debian release and expected signed package-index
digest. The common package-index request was interrupted by cloud
reconnection before its network approval decision. No authenticated
index or compiler package was retained, and the request was not
repeated or routed through another mirror for Saturn.

On current main 1dda4cc0fa0044549f3075cb6f43f7b848eaaf13, the cloud
has no sh-elf-gcc, sh2-elf-gcc, sh2eb-elf-gcc, Yaul, Yabause or
Mednafen on PATH. The retained shared tool roots are only CMake,
NES diagnostic helpers and the original diagnostic cache; there is
no independently verified SuperH toolchain or Saturn SDK in them.
A compiler that targets SH-2 in principle still needs the correct
big-endian ABI, standard independent Yaul libraries and disc
packaging. The earlier Yaul package-server probe returned HTTP 503;
neither that request nor the previously declined insecure installation
method was retried. No distinct verified rootless SDK route was
established.

A future original GPL-2.0-or-later scene can reuse the fixed-seed
integer swarm simulation proposed for the larger platforms: 96
independent moving agents, sixteen gates, collisions and score
updates. Use Yaul's ordinary VDP1 filled-polygon commands, VDP2
background and frame synchronization; generate the visual geometry
and colors, with no external textures, audio, input or game assets.
This is only a design. It requires a clean verified SDK and standard
bootable packaging, not a speculative new runtime or a proprietary
Sega library.

| Required field | Result |
| --- | --- |
| Source | Proposed original 3D design only |
| Verified compiler/SDK | Unavailable in this cloud attempt |
| Two builds and matching bytes | Not performed |
| Actual emulator version checked | None this pass |
| Visible 3D no-input frames | Not measured |
| 60-second interval / recurrence | Not measured |

No payload or unclear asset was downloaded. No firmware, BIOS,
program binary, core change, or production change is included.
Saturn remains unqualified for the new benchmark. No hardware result
is claimed.
