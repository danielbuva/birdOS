# Nintendo DS many-object 3D workload (analysis, held)

The earlier exact DSMA stress test is already an original
CC0-example/MIT-library animated-model workload candidate. Its
independent no-input native DeSmuME observations, however, were
white and silent throughout both 4,200-frame runs. See the
[exact prior source and runtime records](README.md). A
matching white picture is not evidence of active 3D rendering.
We did not retrieve or replay the same input again.

## Independent official compiler route

ARM's [official GNU Toolchain page](https://developer.arm.com/Tools%20and%20Software/GNU%20Toolchain)
describes vendor releases built from GCC, Binutils and Newlib
with Linux x86-64 host builds and separate bare-metal target
variants. Its [downloads page](https://developer.arm.com/additional-resources/downloads-gnu-toolchain)
redirects to the vendor's
[toolchain release project](https://gitlab.arm.com/tooling/gnu-toolchains-for-arm).
The destination returned a JavaScript-required robot verification
page in the ordinary metadata check. No artifact URL, exact
release archive identity, signed checksum or contents was independently
established. No compiler package or archive was acquired, and the
verification gate was not retried or bypassed.

No arm-none-eabi-gcc, ndstool, DeSmuME or DraStic was found on the
current cloud PATH, nor the usual devkitPro, Wonderful or
arm-none-eabi install directories. The retained shared tools are
CMake, NES diagnostic helpers and the existing original-input
cache, not a DS SDK. Main inspected was
1dda4cc0fa0044549f3075cb6f43f7b848eaaf13. The previous devkitPro
timeout, unsupported Wonderful relocation and the common Debian
package-index cancellation were not retried.

## Compiler versus SDK

The [official devkitARM DS build rules](https://github.com/devkitPro/devkitarm-rules/blob/master/ds_rules)
use more than a generic embedded ARM GCC. They reference
libnds, Calico, startup/linker specifications, a separate ARM7 ELF,
and ndstool for standard DS packaging. The
[Calico project](https://github.com/devkitPro/calico) describes
its low-level startup and platform support, and the
[libnds build](https://github.com/devkitPro/libnds/blob/master/Makefile)
builds ARM7 and ARM9 libraries separately. These primary source
descriptions explain the dependency boundary; they are not a
verified complete clean SDK build inventory. No SDK package
blob, embedded header data or optional media was retrieved.

A possible original GPL-2.0-or-later scene would reuse the
fixed-seed integer swarm logic (96 independently moving agents,
sixteen gates, collision checks and score updates), draw filled
depth-tested procedural geometry using the ordinary DS hardware
3D interface, synchronize presentation and draw generated status
on the second screen. No external assets, input or audio. This is
a design only, requiring a verified standard SDK and packaging
toolchain, not a speculative generic compiler port or new bootstrap.

| Required field | Result |
| --- | --- |
| Source | Proposed original design only; original DSMA source evidence retained separately |
| Exact compiler/SDK | Not established |
| Two independent matching builds | Not performed |
| Actual emulator/version checked | None this pass |
| Active no-input picture sequence | Not measured |
| 60-second interval / recurrence | Not measured |

The new workload remains unqualified. No firmware, BIOS, music,
game, SDK archive, binary or program payload was acquired or added.
No emulator optimization or core, loader, recipe, production or
observer change was made. DraStic remains the preferred product
implementation, and this attempt makes no hardware claim.
