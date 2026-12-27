# MM: PSP many-object workload, SDK hold (analysis)

**No new PSP executable or replay.** Owner [MM continuation](https://github.com/danielbuva/birdOS/issues/5#issuecomment-8119886986)
asks for a freely licensed, autonomous moving 3D workload
with many objects and game-like logic. The earlier
[PSP source-only experiment](README.md) did not establish a
rootless compiler/SDK. This is an independent check of a
more narrowly scoped standard toolchain path, not a repeat
download of that held full SDK archive.

## New toolchain check

The official [PSP package index](https://pspdev.github.io/psp-packages/)
contains third-party target libraries. The observed index
listed 110 packages; no psp-gcc entry. The separate official
[psptoolchain-allegrex repository](https://github.com/pspdev/psptoolchain-allegrex/blob/main/README.md)
builds binutils/GDB, GCC, newlib and pthread support from
source, and is not the complete PSP development environment.
Its [release listing](https://github.com/pspdev/psptoolchain-allegrex/releases)
did not offer a standalone host compiler package during this
check. The [SDK documentation](https://pspdev.github.io/pspsdk/)
identifies the required SDK runtime, platform stub libraries,
GU/GUM and host packaging tools. A generic MIPS compiler
does not by itself establish these inputs.

Actual cloud PATH lacked psp-gcc, psp-as, psp-config,
psp-gcc-ar, pack-pbp, PPSSPP, Docker, Podman, Nix, pacman
and makepkg. PSPDEV was unset; none of the three standard
SDK directories was present. Native gcc/g++/make were
available and the previously verified rootless CMake remains
in the cloud scratch toolchain. The official source-only
compiler path lists additional build prerequisites.
This host did not have texinfo/makeinfo, flex, bison,
gettext or libtool on PATH, and pkg-config did not report
mpfr, mpc, gsl, readline, libarchive or gpgme. These checks
do not prove that all libraries are absent, only that a
complete supported clean compiler build environment was not
established. No broad toolchain, SDK or package archive was
downloaded, no unverified sample content was fetched, and
no prior unavailable path was retried.

There is still no exact approved standalone PSP compiler,
clean SDK, or ordinary emulator runner to test. An isolated
from-source SDK remains a future engineering task, with
source and asset inventories before acquisition. Do not
install a standard full release whose optional sample
assets have unresolved provenance solely for this benchmark.

## Proposed original scene (design only)

Use a small procedural GPL-2.0-or-later scene with a shared
simulation and a standard console renderer (PSP GU/GUM,
N64 libdragon where available). No textures, sprites,
fonts, firmware, prerecorded audio, or other external
assets. Keep it silent by default. Do not substitute the
previous single morphing object.

A fixed-step world contains 96 independently moving
low-polygon objects, 16 gate objects and a floor grid.
A deterministic autopilot navigates a rotating camera
through the gates while two groups of simulated agents
seek the next waypoint and avoid near neighbors. Each
tick performs bounded pairwise collision checks, boundary
reflection, goal selection, velocity updates, and score
accounting. Use a fixed unsigned integer PRNG seed and
bounded fixed-point position/velocity arithmetic; a frame
counter, not wall-clock time or button input, drives the
simulation. Recycle an agent on completing its route rather
than ending the run. Alternate gate positions every fixed
number of ticks while keeping all agents active. Generate
geometry and per-object colors in code. A renderer should
render real depth-tested triangles with perspective,
independent object transforms and a moving viewpoint.
No pre-rendered film or emulator-specific marker.

Proposed behavior is continuous 60 simulated steps/s with
no end screen, game-like decision and collision work every
frame, and a sufficiently busy 60-second interval after
startup. These are design targets, **not measured results**.
A future implementation must count visible objects, record
the actual rendered frame sequence from two independent
cold starts (at least 4200 frames each), compare frame and
PCM observations, report observed recurrence rather than
invent a period, and record the exact source/compiler/SDK
build identities and two independent matching executable
builds. It must use the normal platform loader and existing
workload observation helper, keep the state-review guard,
and avoid a special setup or proprietary firmware.

| Field | Result |
| --- | --- |
| Original scene design | Proposed many independently moving objects + logic, no external assets |
| Clean pinned compiler and SDK | Not established |
| Actual program built | No |
| Native emulator or hardware run | None |
| Repeated frames, busy period or audio | Unmeasured |
| Qualified catalog entry | No change |

This hold does not prevent implementing the scene on a
separate, independently available and lawful N64 path.
No emulator core or product setting changed.
