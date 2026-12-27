# LL mGBA follow-up: nine newly enabled changes (host)

**Verified, source-only host build and diagnostics; report only.**
The [preceding LL report](LL_GBA.md) measured recipe 413cd12.
Main subsequently advanced to `23857735280fd439af4756dd6617975a81f9f4e6`
(tree `13dce8cd6eaacb75b6da029a573be8a4663ad68f`) and enabled
nine more mGBA changes. This follow-up measures that exact patch
sequence. It does not reproduce the complete repository archive,
target build, or installed handheld. No production edit is proposed.

## Code-only preparation

The source pin remains libretro/mgba
`0756cfb071bf1031b60777cfa02efa360a015c32`, tree
`8c5fb443d2857e60a3fd2f89fa111fcf06e64aac`.
The previous report explains the archive provenance concern. This
follow-up did not retrieve that archive. A filtered, depth-one
Git fetch first obtained one commit and 569 trees, zero blobs.
Using the same explicit source-only selection rule as LL_GBA.md
produced 864 tracked text source, header, build and license paths
(856 unique blobs). Every selected path was matched against its
Git blob ID. The entire cinema directory and bundled media were
excluded. No BIOS, commercial game, music or bundled diagnostic
payload was used. The pinned license and exact separate original
jsmolka inputs are unchanged from the preceding report.

A scratch copy of the actual recipe used the existing
`cores_vendor_inputs`, `cores_prepare_source` and
`cores_build_source_edits` functions. The acquisition loop only
was substituted in the scratch copy: verified selected source
was already in the build directory, and the root lock identifies
package mgba-lr and the exact revision above. No claim of the
locked archive SHA matching this partial tree was made. The
remaining patch order and functions were untouched. All 20
ordinary recipe patches, including the nine enabled in 2385773,
applied with zero allowed fuzz. The patched source then compiled
with the same native CMake flags as the preceding report.

The first link attempt identified an omitted text linker script,
`src/platform/libretro/link.T`. Its exact blob
`9e82b5dd3f8a038b36ff5391c738ca89160a08dd` was fetched
individually from the pinned tree and verified (the script
exports retro_* and hides other symbols). Incremental relinking
succeeded. The complete selected input is now 865 tracked paths,
857 unique blobs, with exact object-set equality and no other
blobs in the partial clone. Neither any patch nor the finished
native build required the omitted media.

| Identity | SHA-256 |
| --- | --- |
| Existing recipe cores.sh | 5df6f89beef4986551bbf300393176489406b52f9897bbf7411ff1e772c61f08 |
| Existing cores.lock | 433a325f8a418cc263338bd0ba9a247363272d25c5ef10d2d076929a0332f70b |
| Existing matched vendor patch archive | 2f91938caf7e431e0668d7d6f27d5a883e6cd42cb74cb9335cd09786014ca5e8 |
| Initial explicit path list (before adding link.T) | 3d01034c49b4105acff8a94a8413176a2fa5838bdd50b70b47534d88a998b946 |
| Final path manifest (sorted blob SHA-1, space, path, LF) | ccf29982bd43fba5361a29202efec8c0c829b8a50f692fb7ab5c7d70d9781f9a |
| Scratch recipe with acquisition loop substitution | 8527ac3c627c5a9dd6011b71f29372300fe73a03ee3703dc56dca949e34a4823 |
| Native linked library (3,549,072 bytes) | 515df84cdba9714a2c41ee606c1c3bebbc01f047e59ef8886f6202fbac8c7a4d |
| Same preceding unmodified canonical mGBA library (3,314,976 bytes) | fc9ac123806df9f8a92ae68063510864d6b378229c1bcc5fff4fc4019393804c |

For reproduction, use the LL_GBA.md source-only selection
against the immutable libretro pin instead of canonical, add
the precise link script, verify the selected Git blob set, and
use an isolated recipe copy from 2385773. Replace only its
core archive acquisition loop with assignment of the already
verified root package and revision; do not spoof archive checks.
Keep the existing vendor verification and patch calls. The
native build and comparison commands are otherwise exactly
those in LL_GBA.md. This procedure is experimental source-only
recipe-equivalent preparation, not a production build recipe.

## Actual original diagnostic comparison

Using the existing comparison tool, exact previous jsmolka
MIT diagnostics and their author oracles, fresh isolated
runs and BIOS disabled, two independent repetitions yielded:

| Author test | Recipe 2385773 | Canonical bb030d6 |
| --- | --- | --- |
| GBA/arm | FAIL 522, 20 frames | UNRESOLVED, 1200 frames |
| GBA/thumb | FAIL 230, 20 frames | FAIL 230, 20 frames |
| GBA/memory | PASS, 20 frames | PASS, 20 frames |
| GBA/sram | PASS, 20 frames | PASS, 20 frames |

16 total observations, 14 terminal results and two canonical
nonterminal results. Every one of the 34 files in each run
directory (68 across both repetitions), including all eight
pictures per repetition, case descriptors, stdout/stderr and
result JSON/TSV, is byte-identical to the corresponding file
from the 413cd12 comparison. Both repetitions match one
another. No save-state compatibility claim: this comparison
did not produce save-state files.

| Result artifact | SHA-256 |
| --- | --- |
| Both full result JSON files | 4e2c90ce5bef363877bb73e4f27c31c344bf3eb5048ba484aaeb3077be7b63a3 |
| Both result TSV files | bf69183b3951435466ef321c0cdc4d1ae972edd3d33be2968ea546730d7cf455 |
| Build identity manifest | a90f77d3cee93dbee8d65b72866186101ff2c2747fe1478e54d7e8f503fa604b |
| Summary (unresolved retained) | e18c468550607c3c1e06d4b15489b8278f2699e2d1b06cd7e666f4800df2998c |

The comparison tool returned exit 2 because the canonical
ARM author test did not terminate within its bound. The
remaining failures and current upstream fix assessment in
LL_GBA.md therefore stand. The nine enabled changes have
not altered these four specific host diagnostic outcomes.
This is not a general gameplay equivalence or speed claim,
does not prove the reason for canonical ARM noncompletion,
and does not authorize any provider or recipe change.
