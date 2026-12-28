# LL batch 2: mGBA pinned recipe versus canonical current source (host)

**Verified host comparison with one unresolved author row; report
only.** Owner board [LL](https://github.com/danielbuva/birdOS/issues/5#issuecomment-8118600472).
Measured main `413cd12b1ac636a7c42db2f7ba8539ede5dbcf32`,
tree `3d2e64654b1f0f435b699414c18888220b557fcc`.
The provider repository `libretro/mgba` HEAD observed December 27
is already the exact birdOS source pin
`0756cfb071bf1031b60777cfa02efa360a015c32`.
It is not an independently updated revision. As a separate
upstream comparison, canonical
[mGBA HEAD](https://github.com/mgba-emu/mgba/commit/bb030d631f60b0cfbc53e11573ae27916a7c6edf)
is `bb030d631f60b0cfbc53e11573ae27916a7c6edf`, tree
`ffb4ecb1d51846ede5811f6a8d3aeff322dc109d`. That is the unmodified
current upstream source, not a new libretro-fork pin recommendation.
The measured patched recipe is the before side; the identical-pin
provider relation is recorded separately, not treated as a third
measured core. No patch application, pin, recipe, or observer
change was made.

Main advanced to `23857735280fd439af4756dd6617975a81f9f4e6`
while this test ran. That commit enables nine additional mGBA recipe
changes timed on B; those inputs supersede the measured recipe. The
results below are historical and do not establish the behavior of the
new recipe. A new source-only build is needed for that comparison.

## Exact host source and toolchain provenance

Both native builds used GCC/G++ 14.2.0 (Debian 14.2.0-19),
CMake 3.31.6, native x86-64 Linux, and the existing helper's
`-DLIBMGBA_ONLY=ON -DBUILD_LIBRETRO=ON -DCMAKE_BUILD_TYPE=Release`
with the mgba_libretro target, six jobs, matching compiler
conventions. The first pinned attempt correctly stopped on missing
CMake. The one ordinary dependency resolution downloaded and
verified the exact [CMake 3.31.6 wheel](https://pypi.org/project/cmake/3.31.6/)
from [official PyPI metadata](https://pypi.org/pypi/cmake/3.31.6/json):
`cmake-3.31.6-py3-none-manylinux_2_17_x86_64.manylinux2014_x86_64.whl`,
SHA-256
`1c8b05df0602365da91ee6a3336fe57525b137706c4ab5675498f662ae1dbcec`.
Actual wheel bytes matched, installed in the task's disposable
rootless directory with no dependencies or global changes. Wheel
includes Apache-2.0 and BSD-3-Clause license texts. The test
observer used Pillow 13.0.0.

The pinned [build.py](build.py) helper consumed the repository's
locked source and recipe, not the held correctness proposals.
Source archive SHA-256
`c4364e8f998c265d6af75362185ffb55cd2903aa2b951d86e2bee8b0d21034f8`,
vendor archive
`2f91938caf7e431e0668d7d6f27d5a883e6cd42cb74cb9335cd09786014ca5e8`,
cores.lock
`433a325f8a418cc263338bd0ba9a247363272d25c5ef10d2d076929a0332f70b`,
cores.sh
`c72f2912c3648d70986fad0dae4f9773109033414add37453d743508f9bb6ec2`,
the actual pinned build report SHA-256
`94765c69c4298f9d7b5516c40be0e1353773a6591856ad23ac2853dabc960154`.
Metadata inspection after the standard pinned source preparation
identified bundled cinema diagnostic copies in that source
archive. They were not selected, read as program content, run
or used for this comparison. The named source archive was removed
once its build evidence was recorded; no fresh copy was retrieved.
Future mGBA source materialization should retain the exact locked
code without importing those bundled, independently uncleared
test/media files.

For canonical mGBA, the Git tree metadata was inspected before
acquisition; it too includes copies of unrelated diagnostic
programs in cinema, and platform media not needed for a libretro
build. The whole repository archive was **not** downloaded.
The standard Git blobless shallow fetch retrieved one commit,
568 tree objects, and zero blobs. A narrow non-cone sparse
checkout then selected 931 source/header/build/license paths.
After compilation, the local blob set still exactly equaled the
923 distinct selected blob identities, zero extra or missing
blobs, and every selected materialized source file independently
matched its Git blob hash. No cinema subtree or unrelated
platform media was fetched/materialized by this canonical build.
The selected sorted path manifest SHA-256 is
`64e201766d14517a626b9901cd2cba5281bd708f1de2ba38b7e22a9ef3d3ac66`.

Both source providers carry the
[MPL-2.0 license](https://github.com/mgba-emu/mgba/blob/bb030d631f60b0cfbc53e11573ae27916a7c6edf/LICENSE),
Git blob `14e2f777f6c395e7e04ab4aa306bbcc4b0c1120e`,
actual canonical SHA-256
`fab3dd6bdab226f1c08630b1dd917e11fcb4ec5e1e020e2c16f83a0a13863e85`.
The exact source inventory is determined by the pinned commit and
documented source selection below; neither source nor binaries are
committed here.

| Side | Native bytes | Binary SHA-256 |
| --- | ---: | --- |
| Pinned birdOS mGBA recipe | 3454880 | d64beb2f88836d6dbe3c5fdd0bd1ff86cc614ed46c74a4f165e5d70f33cb7ab5 |
| Canonical current mGBA | 3314976 | fc9ac123806df9f8a92ae68063510864d6b378229c1bcc5fff4fc4019393804c |

Native binary identities are not a size, speed, or hardware claim.
The canonical source uses upstream defaults and does not contain
the product's local patch stack.

## Actual author results

All four tests are unchanged, freely licensed
[Julian Smolka original diagnostics](https://github.com/jsmolka/gba-tests/tree/a7113b67e63f83a9b321696ddd7042ccfad6c881)
(MIT), with existing original font and exact full terminal
glyph oracle. Actual source archive SHA-256
`b9373ef18700c48ccab0940ec480517fba47accc86516df5fd43ed9ec6cdf082`;
the exact ROM member/source and glyph hashes remain in
[inputs.py](inputs.py) and [wide.py](wide.py). Only these
independently licensed originals were used for the runtime tests;
no bundled cinema ROM, BIOS, retail content, or music was used.
Both sides use `mgba_use_bios=OFF`, isolated fresh content and save
directories, and the same frame bounds.

| Case | Pinned recipe | Canonical current |
| --- | --- | --- |
| GBA/arm | FAIL, test 522 | **UNRESOLVED**, no full author terminal marker by 1200 frames. |
| GBA/thumb | FAIL, test 230 | FAIL, test 230, exact picture. |
| GBA/memory | PASS | PASS, exact picture. |
| GBA/sram | PASS | PASS, exact picture. |

Two isolated repetitions per side and row: **16 observations,
14 terminal, 2 unresolved** (canonical ARM both times).
Pinned 2 PASS/2 FAIL; canonical 2 PASS/1 FAIL/1 UNRESOLVED.
Both complete TSVs and full results JSONs are identical across
repetitions, as are all eight terminal/last PNGs. The three
other before/after objects and pictures are exact. The canonical
ARM last 240x160 image hash is
`9523d086a58fbaece83c933c4526752833c3e3f24667f904b367f90224fd4d8c`,
38,386 background RGB(255,250,255) pixels and 14 black pixels;
a partial glyph-sized mark, not a complete author verdict.
Both runs actually reached the existing 1200-frame bound.
The pinned ARM reaches the previously known failure 522 in
20 frames. No claim that the unresolved current run passed,
crashed, is permanently hung, or reproduced a specific later
failure. The existing compare entry point correctly exited 2
with `all_terminal=false` and repeat tables equal. No reader
threshold or frame bound was changed.

## Player impact and upstream verification (analysis)

1. The **new unresolved ARM completion** is the most concerning
   difference in this bounded comparison: the current canonical
   source has no readable diagnostic end marker, where the
   pinned recipe reports an exact failure. A nonprogressing or
   malformed display would matter to a player if reproduced
   in normal gameplay. The exact root cause is not established;
   this does not prove a retail regression or an upstream bug
   rather than a difference in build/recipe/frontend behavior.
   It is a reason not to recommend replacing the pinned core.
2. The **ordinary later-listed-base store** behavior is a
   genuine ARM7TDMI correctness discrepancy demonstrated by the
   original ARM522 and Thumb230 cases on the pinned core, and
   the same Thumb230 on current canonical. A wrong stored
   register value can change program logic. The
   [upstream issue 3062](https://github.com/mgba-emu/mgba/issues/3062)
   is still open; its author reports hardware-tested behavior
   but suspects this corner case is not used by games. There
   is no demonstrated normal-game prevalence or save-loss
   result here. Source inspection confirms the canonical
   [ARM transfer handler](https://github.com/mgba-emu/mgba/blob/bb030d631f60b0cfbc53e11573ae27916a7c6edf/src/arm/isa-arm.c#L439-L467)
   still writes back after the memory operation, as at the pin.
   The [Thumb handler](https://github.com/mgba-emu/mgba/blob/bb030d631f60b0cfbc53e11573ae27916a7c6edf/src/arm/isa-thumb.c#L293-L322)
   and [GBA store loop](https://github.com/mgba-emu/mgba/blob/bb030d631f60b0cfbc53e11573ae27916a7c6edf/src/gba/memory.c#L1568-L1605)
   have exact same Git blobs in both source repositories
   (`30fcfde9d614dc631c7fd9945bbda3ba99d4f55c` and
   `aa01fdcc7d6ae5ecdf8753efc63b3a60a1e8d3dc`).
   No ordinary writeback fix proven at this exact current
   canonical source. The entire ARM source differs at four
   CMN/CMP/TEQ/TST flag-call sites, not the STM handler;
   that observation does not establish why the ARM program
   stopped producing a complete terminal marker.
3. Memory-mirror/video-store and fresh SRAM author checks
   both pass. That is a useful narrow guard, not proof of
   data preservation, interrupted writes, or restart
   compatibility.

The [prior G result](patches/README.md) and
[empty-list source analysis](NEW_FAILURE_ANALYSIS.md) remain
separate. The existing description of a more extensive owner
review commit for ARM64 is not enabled here and not retested
as part of this source comparison. Do not modify the core,
raise the limit, or pick a new oracle to turn UNRESOLVED into PASS.

## Exact replay and results

To reproduce the canonical source selection, use standard Git
blobless shallow fetch of the exact commit, inspect metadata before
checkout, and materialize only this text-source set:

```sh
git ls-tree -r --name-only FETCH_HEAD src include opt tools res/licenses doc |
awk -F/ '
  {n=$NF}
  $1=="src" && $2=="platform" && $3!~/^(libretro|cmake|posix|test)$/ && NF>3 {next}
  $1=="tools" {next}
  $1=="doc" {next}
  $1=="res" && $2!="licenses" {next}
  n ~ /(\.c|\.cpp|\.cc|\.h|\.hpp|\.s|\.S|\.asm|\.inc|\.cmake|\.in|\.txt|\.md|\.lua|\.py|\.inl)$/ ||
  n ~ /^(CMakeLists\.txt|Makefile|LICENSE.*|COPYING.*|README.*|AUTHORS|CHANGES|CHANGELOG.*|NOTICE.*)$/ {print "/" $0}
' > /tmp/mgba-source-selection
printf '%s\n' /CMakeLists.txt /LICENSE /CHANGES /README.md /version.cmake >> /tmp/mgba-source-selection
git sparse-checkout init --no-cone
git sparse-checkout set --no-cone --stdin < /tmp/mgba-source-selection
git checkout --detach FETCH_HEAD
# Verify the materialized blob set equals the selected IDs and
# that excluded paths remain absent. Use the same native CMake flags.
```

Run the existing comparison with independently prepared before
and canonical native library directories:

```sh
python3 -B tools/cloud/core-accuracy/compare.py /tmp/ll-gba \
    --cache /tmp/ll-inputs --before-dir /tmp/pinned \
    --after-dir /tmp/canonical --jobs 6 \
    --case GBA/arm --case GBA/thumb --case GBA/memory --case GBA/sram
```

| Host artifact | SHA-256 |
| --- | --- |
| Full result JSON, both repetitions | 4e2c90ce5bef363877bb73e4f27c31c344bf3eb5048ba484aaeb3077be7b63a3 |
| TSV, both repetitions | bf69183b3951435466ef321c0cdc4d1ae972edd3d33be2968ea546730d7cf455 |
| Actual original assets manifest | 4243b889a0e653a939fe3583e37c2d442487c1b27c44b280e8a3836721177325 |
| Actual widened assets manifest | 20361dcc85f4b9225c1f61d664071dff95c7f53cf730f9be8ba9d4d78f4ee1fe |
| Actual matched build identity manifest | 6c3921b9ee1dc901759516cff7c5b7b4daacb4db9595026bec38ff5695affa16 |
| Actual summary JSON (unresolved retained) | e18c468550607c3c1e06d4b15489b8278f2699e2d1b06cd7e666f4800df2998c |

No target timing, device performance, core accuracy certification,
or production release claim. The alternate arqGBA remains a
separate core destination, not tested by this mGBA result.
