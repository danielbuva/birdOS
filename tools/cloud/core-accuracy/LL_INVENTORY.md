# LL emulator accuracy: inventory and work order (analysis)

Owner board [#5, LL](https://github.com/danielbuva/birdOS/issues/5#issuecomment-8118600472).
Inventory at main `413cd12b1ac636a7c42db2f7ba8539ede5dbcf32`,
2026-12-27. This is a build/composition inventory, not evidence
of the contents of any particular installed card.

## Coverage

[LL_CORES.tsv](LL_CORES.tsv) records every root `.` row of
[cores.lock](../../system/cores.lock), its exact provider repository and
pinned commit, and that same repository's current default HEAD queried
through GitHub's commit service on this date. There are 111 source rows,
69 core destinations, and 65 unique upstream repositories (five VICE
destinations share one source). The 42 non-root rows are dependency
inputs, not additional cores. Of the 69 roots, 17 source pins equal HEAD,
50 differ, and two provider HEADs could not be resolved. The last two
are unknown, not claimed current. HEAD equality does not say that local
patches or dependency revisions are identical. HEAD difference does
not imply a safe upgrade or the latest stable release.

[alpha-parts.py](../../system/alpha-parts.py) defines current
`LAYOUT = "in-system"`. The 14 later additions are offered optional
parts; the two arcade cores share the removable arcade part and
ScummVM has its own removable part. All other root rows are SYSTEM
cores; arq_gba is present as an alternate GBA core with no separate
part. This accounts for the locked build destinations across selectable
configurations, not just the default configuration. The current
native-standalone choices need separate harnesses:

| Provider | Pinned source | Provider HEAD 2026-12-27 | Scope |
| --- | --- | --- | --- |
| PPSSPP | v2.0.2, facf1f401c5fe1cf56c66463352c80ec1f2f7419 | 29f0a23d470b160606fe0c25f0f663baa3b8d226 | Removable PSP; own program, not a libretro core. |
| DSperate | 6e87946d10732cd6d56b6399bdf4d53029086b42 | Same | Offered optional DS program; own recipe and diagnostics. |
| DraStic | Owner-supplied binary | Not applicable | Existing preferred standalone DS provider; do not acquire or inspect proprietary executable in cloud. |
| OpenBOR | b8303cce992a0db93c3a465df3c943942fe322f8 | 541e59c5525b22f706c2d0260831fe07b7ab8b2e | Game engine (in SYSTEM), discrete game content required. |

Pins are in [providers.sources](../../system/providers.sources) and
[DSperate source.lock](../../dsperate/source.lock). HEADs for original
repositories [PPSSPP](https://github.com/hrydgard/ppsspp/commit/29f0a23d470b160606fe0c25f0f663baa3b8d226),
[DSperate](https://github.com/beebono/DSperate/commit/6e87946d10732cd6d56b6399bdf4d53029086b42)
and [OpenBOR](https://github.com/DCurrent/openbor/commit/541e59c5525b22f706c2d0260831fe07b7ab8b2e)
were independently checked. No standalone run is claimed here.
PortMaster and compatibility translators are not additional libretro
core destinations.

The existing [19-case author suite](WIDE.md) already covers six
distinct cores: Gambatte (7), mGBA (4), Nestopia (2), Snes9x (3),
Genesis Plus GX (2), PCE Fast (1). These are narrow, explicit oracles,
not a six-core accuracy certification. The [timer suite](timer-compare.py)
adds 13 DMG cases, including the overlapping TIMA reload case.
Earlier [correctness proposals](patches/README.md),
[failure classifications](FAILURE_ANALYSIS.md),
[later failures](NEW_FAILURE_ANALYSIS.md) and
[state compatibility evidence](TIMER_STATE_COMPATIBILITY.md)
remain separate review and are not enabled for LL.

The prior [original functional diagnostics](../core-tests/README.md)
for VICE, QUASI88, X1, NP2kai, J2ME and ONS are useful further evidence;
partial/held setup or teardown remains partial. Prior emulator
workload observations in [MM](../emulator-workloads/README.md) and
[NN](../emulator-workload-builds/README.md) are not accuracy oracles.
Product-specific checks (for example, NGP flash ownership, Flycast
state and CPU paths, Saturn raster work) are not author-suite
certificates. The TSV marks the six author-suite rows/counts and
a few known separate evidence routes; "not-inventoried" does not
assert there has never been a host or device trial.

## Work order and reporting threshold

1. Compare the six existing author-covered cores to exact current
   provider HEAD where it differs, using the core's current birdOS
   recipe preparation, the same native host compiler and unchanged
   original author inputs/oracles. For a same-pin provider, reconcile
   current recipe edits and prior exact tests; report a same-pin
   control rather than invent a second revision.
2. Prioritize actual player risk: persistent save loss/restore faults,
   inability to launch or progress, wrong logic or visible graphics,
   audio/input timing, then obscure hardware-edge differences and
   cosmetic setup. A diagnostic discrepancy is not proof of a
   particular commercial game's failure. Existing GBA stored-base
   and SNES 16-bit bank-wrap cases are potential wrong-program-state
   bugs; DMG timer differences are potential timing/IRQ behavior;
   the disabled-colorization acid2 is a reference palette/setup
   comparison, not proven PPU layout failure. No fix has been
   enabled from those reports.
3. Extend to previously uncovered families using licensed original
   author diagnostics and exact source/asset grants. Prioritize GB
   alternatives where applicable, GBA alternative, NES/SNES/MD,
   PS1, N64, Dreamcast, Saturn, DS and handheld cartridge families.
   Preserve exact per-core frontends and normal load requirements.
   Repeat independently; use known author terminal markers rather
   than an opaque frame or matching blank output. Record no BIOS,
   unsupported native GPU/ABI or missing author test as held,
   not "pass". Review proprietary-, retail-ROM-, music- or
   firmware-dependent tests only as unavailable, never fetch them.
4. Finish by accounting for every locked row, including optional
   parts, game engines, shared-source targets, same-pin controls
   and separate native providers. A core with no applicable freely
   licensed workload is held. Do not modify cores.sh, recipe pins
   or enabled core policy. Upstream fixes must be exact primary
   source evidence or demonstrated matched test results. Keep
   proposed compatibility-sensitive fixes disabled in review.

Host and analysis evidence do not change the product build or the
installed system. Record exact artifact identities and no hardware
performance claim. Use a fresh scratch path and remove only owned
work directories after review synchronization.
