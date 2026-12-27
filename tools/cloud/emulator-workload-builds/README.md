# Source-built emulator workload witnesses (host review)

These are the NN follow-ups to the
[original downloadable workload catalog](../emulator-workloads/README.md).
The source-built references use openly licensed author examples, a pinned
rootless toolchain and two independent source builds of the same bytes.
They are not substitutes for commercial game benchmarks and not part of
the birdOS product. No program, ROM, BIOS, toolchain binary, archive, or
upstream program source belongs in this repository. Each input lock records
only the exact needed source and toolchain identities. All build output
and caches must remain outside this checkout.

| Console | Result | Workload |
| --- | --- | --- |
| PlayStation | [Qualified host witness](ps1/README.md) | spicyjpeg's original silent rotating cube, GPU/GTE and DMA chains. |
| N64 | [Deterministic artifact; runtime held](n64/README.md) | Salsa64 original silent CPU/VI animation. The pinned host core refused to load. |
| Dreamcast | [Source identified, SDK held](dreamcast/README.md) | Megan Potter’s silent procedural KOS plasma; no verified sh-elf SDK or binary. |
| PSP | [Source identified, SDK held](psp/README.md) | Jesper Svennevid’s silent procedural GU morph; no verified clean toolchain or binary. |
| Nintendo DS | [Source identified, SDK held](ds/README.md) | DSMA stress test; package host timeout, previous original replay white and silent. |
| Saturn | [Source identified, SDK held](saturn/README.md) | Original silent Yaul VDP2 zooming; package host HTTP 503, no verified compiler/SDK. |

The first source build supplies an exact reproducible program, and two
cold no-input runs of that program must show meaningful changing graphics
or other actual workload behavior; matching blank output does not qualify.
Use the existing workload replay and core-accuracy frontend. Neither
those hashes nor host build success gives a handheld timing claim.

## Final NN disposition

All six requested source-construction candidates received a bounded host
or source review. One is a qualified moving host witness (PlayStation),
two consoles have byte-identical source-built artifacts (PlayStation and
N64, of which N64 remains runtime-held), and the remaining four have
verified candidate source but held construction (Dreamcast, PSP, DS
and Saturn). The four held source locks are incomplete SDK/build graphs,
not executable download locks. The prior DS original white/silent
replay is retained as a negative result, not a new NN run.

The six-console experiments use a reconstructed cloud host, not the
installed birdOS system or physical handhelds. Keep the
[original MM workload manifest](../emulator-workloads/workloads.json)
unchanged: NN documents independent source-built references and evidence,
not production content or an expansion of the qualified hardware
benchmark set. The owner can use the PlayStation result, and separately
test the exact N64 artifact with the product core. The remaining
consoles require a clean, trusted pinned standard toolchain and SDK,
two independent output checks, and actual matching no-input pictures
with meaningful motion before qualification. No proprietary BIOS,
uncleared mixed SDK/downloaded program assets, or protected music
were acquired. No release or core changes are implied.
