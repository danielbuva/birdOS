# MM: PlayStation many-object 3D workload (analysis, held)

**No new large-scene executable or emulator replay.** Owner
[MM](https://github.com/danielbuva/birdOS/issues/5#issuecomment-8119886986).
Latest verified main `faf4b3172d6caf6587b825aa6f96ddf5e55fd805`.
The earlier independent [spinning-cube workload](README.md)
qualified as a simple GTE/ordering-table scene; it is not
a many-object game-logic workload. That previous result remains
unchanged.

The planned standard build reuses exact source and license
from [spicyjpeg/ps1-bare-metal 8acb8d09](https://github.com/spicyjpeg/ps1-bare-metal/tree/8acb8d09e98b216e9a2e8d78d390f5c2da16b9a9),
tree `1e0db84e8a13b2b9375d07573789397db4c9c331`.
The existing source.sha256 and toolchain.tsv in this folder
already identify the 35 primary MIT author/support source files
(and explicitly licensed vendor components) and six signed
Debian MIPS little-endian compiler package hashes. The intended
source-only selection does not include any other example or
assets, proprietary BIOS, downloaded game, music, or firmware.

A new shallow, source-metadata-only fetch of the exact SDK
ref yielded one commit, 32 trees, zero blobs. Selection was
restricted to the exact 35 locked paths, with no possible
firmware or asset path flagged. During sparse checkout the
cloud disconnected; the separate compiler package command
failed before starting. One exact reattach preserved the
metadata-only tree, but no selected source files or content
blobs; the prior checkout process reported network approval
canceled before a decision. It was not repeated and no
alternate route was used. No compiler package was acquired
in this attempt. The named partial source workspace was
deleted.

## Planned original workload

Reuse the original GPL-2.0-or-later integer swarm simulation
from the separate MM N64 artifact review: 96 independent
moving agents, 16 gates with changing positions, a tiled
floor, bounded pairwise collision checks, goal selection and
score counters. The intended PlayStation version uses
fixed-point GTE perspective transformation of independently
rotating procedural 3D objects, backface culling and GPU
ordering-table/double-buffer submission, retaining applicable
MIT notices for adapted author SDK code. This is a design,
not an implemented PlayStation renderer. It remains silent,
uses no input, and has no bitmap, font, sound or other
external assets.

A future authorized build needs the exact previously reviewed
compiler/source inputs, two independent standard executable
builds, and two normal PCSX ReARMed HLE executions with
at least 4,200 picture/PCM observations each. Require actual
many-object visible recurring motion, no input, and a
sustained observed 60-second busy stretch; host logic or
the earlier single cube cannot substitute. No SDK/loader
special marker, core option or source change is needed or
approved.

| Runtime criterion | Status |
| --- | --- |
| New original PS1 many-object renderer | Design only |
| Standard source-built executable, exact repeats | Not built |
| Many-object visible video traces | Unmeasured |
| 60-second busy interval and cold-start equality | Unmeasured |
| Qualified workload catalog | Unchanged |

No product, emulator or game source was modified. No claim
about handheld performance or new replay qualification.
